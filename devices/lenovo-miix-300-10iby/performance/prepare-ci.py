#!/usr/bin/env python3
"""Modify ONLY the disposable experimental CI checkout, never tracked repo history."""
import pathlib, sys

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected exactly one source anchor: ' + old)
    return text.replace(old, new, 1)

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
                      'phosh-core phosh phoc greetd squeekboard libglib2.0-bin gsettings-desktop-schemas gnome-session-common libpam-systemd kbd wayland-utils dconf-gsettings-backend dconf-service wlopm wlr-randr grim')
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
        compile(tile, str(launcher), 'exec')
    rootfs.write_text(fs)
    installer.write_text(source)
    image.write_text(img)
    if tile is not None:
        launcher.write_text(tile)
    version.write_text('0.6.3\n')

if __name__ == '__main__':
    prepare(pathlib.Path(sys.argv[1]).resolve())
