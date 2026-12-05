#!/usr/bin/env python3
"""Modify ONLY the disposable experimental CI checkout, never tracked repo history."""
import pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected exactly one source anchor: ' + old)
    return text.replace(old, new, 1)

def modern_launcher(source):
    # Keep every existing action/diagnostic and the classic launcher. The
    # resulting single Python file is owned by the original tabletos-shell DEB.
    source = replace_once(source, 'def create_window():', 'def create_classic_window():')
    marker = "if __name__ == '__main__':"
    source = replace_once(source, marker, (HERE/'modern-ui.py').read_text() + "\n\n" + marker)
    source = replace_once(source, "    if '--smoke-test' in sys.argv:\n        GLib.timeout_add(200, lambda: (Gtk.main_quit(), False)[1])\n    Gtk.main()",
        "    if '--smoke-test' in sys.argv:\n        if '--classic' in sys.argv: GLib.timeout_add(200, lambda: (Gtk.main_quit(), False)[1])\n        else: GLib.timeout_add(500, modern_smoke, window)\n    Gtk.main()\n    if '--smoke-test' in sys.argv and '--classic' not in sys.argv: sys.exit(_MODERN_SMOKE_STATUS)")
    compile(source, 'tabletos-launcher', 'exec')
    return source


def prepare(root):
    boot = root/'devices/lenovo-miix-300-10iby/boot'
    installer = boot/'Install-TabletOS-Miix.sh'
    image = boot/'build-sd-image.sh'
    source = installer.read_text()
    # Marker explicitly chooses the custom kernel rather than comparing package version names.
    source = replace_once(source, 'v=${ks[-1]#vmlinuz-}; valid_kernel "$v" || fail', '''v=${ks[-1]#vmlinuz-}
  if [[ -f $r/usr/share/tabletos/miix-performance-kernel ]]; then
    v=$(cat "$r/usr/share/tabletos/miix-performance-kernel")
    [[ $v =~ ^6\\.12\\.[0-9]+-tabletos-miix-p[0-9]+$ ]] || fail 'Invalid performance kernel marker'
  fi
  valid_kernel "$v" || fail''')
    # Default to normal kernel parameters; existing C-state/ASPM workaround remains opt-in.
    source = replace_once(source, 'set default=0\nset timeout=3\nmenuentry', 'set default=1\nset timeout=3\nmenuentry')
    img = replace_once(image.read_text(), 'k=${kernels[-1]}; v=${k#vmlinuz-}; [[ -f $root/boot/initrd.img-$v ]]', '''k=${kernels[-1]}
if [[ -f $root/usr/share/tabletos/miix-performance-kernel ]]; then
  v=$(cat "$root/usr/share/tabletos/miix-performance-kernel")
  [[ $v =~ ^6\\.12\\.[0-9]+-tabletos-miix-p[0-9]+$ ]]
  k=vmlinuz-$v
fi
v=${k#vmlinuz-}; [[ -f $root/boot/$k && -f $root/boot/initrd.img-$v ]]''')
    rootfs = root/'common/system/build-rootfs.sh'
    fs = rootfs.read_text()
    fs = replace_once(fs, 'phosh phoc greetd squeekboard',
                      'phosh-core phosh phoc greetd squeekboard libglib2.0-bin gsettings-desktop-schemas gnome-session-common libpam-systemd kbd wayland-utils dconf-gsettings-backend dconf-service wlopm wlr-randr grim librsvg2-common python3-pyudev mesa-utils vainfo ffmpeg iio-sensor-proxy')
    # Install after base service assertions and before cleaning the rootfs.
    fs = replace_once(fs, '# Assert the session entrypoints exist before publishing the rootfs.',
                      'bash "$repo/devices/lenovo-miix-300-10iby/performance/install-graphics.sh" "$root"\n# Assert the session entrypoints exist before publishing the rootfs.')
    version = root/'TABLETOS_VERSION'
    if version.read_text().strip() != '0.5.3':
        raise ValueError('Review experimental integration for changed base image version')
    launcher = root/'common/tablet-shell/tabletos-launcher'
    tile = None
    if launcher.is_file():
        tile = replace_once(launcher.read_text(), "    ('Diagnostyka', 'utilities-system-monitor', None),", "    ('Wydajnosc', 'utilities-system-monitor', ('tabletos-performance-center',)),\n    ('Diagnostyka', 'utilities-system-monitor', None),")
        tile = modern_launcher(tile)
        shell_version = launcher.parent/'VERSION'
        if shell_version.read_text().strip() != '0.5.3':
            raise ValueError('Review experimental shell overlay for changed base shell version')
    rootfs.write_text(fs)
    installer.write_text(source)
    image.write_text(img)
    if tile is not None:
        launcher.write_text(tile)
        shell_version.write_text('0.6.6\n')
    version.write_text('0.6.6\n')

if __name__ == '__main__':
    prepare(pathlib.Path(sys.argv[1]).resolve())
