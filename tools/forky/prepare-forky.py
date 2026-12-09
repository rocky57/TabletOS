#!/usr/bin/env python3
"""Prepare ONLY a disposable Miix CI checkout for a fresh Debian Forky image."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

VERSION = '0.7.1'
PERF = Path('devices/lenovo-miix-300-10iby/performance')
FAMILY = ('phosh','phoc','phosh-mobile-settings','phosh-osk-stevia','xdg-desktop-portal-phosh')


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected exactly one anchor: ' + repr(old[:180]))
    return text.replace(old, new, 1)


def rootfs_overlay(text):
    text = once(text, 'debootstrap "${base[@]}" trixie "$root" https://deb.debian.org/debian',
                'debootstrap "${base[@]}" forky "$root" https://deb.debian.org/debian')
    text = once(text, '''deb https://deb.debian.org/debian trixie main non-free-firmware
deb https://deb.debian.org/debian trixie-updates main non-free-firmware
deb https://security.debian.org/debian-security trixie-security main non-free-firmware''',
                'deb https://deb.debian.org/debian forky main non-free-firmware')
    text = once(text, 'cat > "$root/usr/sbin/policy-rc.d"', '''# Fresh rootfs: debootstrap may create its own default deb822 source.
# Retain a single canonical signed Forky suite, and refuse unexpected sources.
rm -f -- "$root/etc/apt/sources.list.d/debian.sources"
if [[ -d $root/etc/apt/sources.list.d ]] && find "$root/etc/apt/sources.list.d" -maxdepth 1 \
    \\( -name '*.list' -o -name '*.sources' \\) -print -quit | grep -q .; then
  echo 'Unexpected extra APT source in fresh Forky image' >&2; exit 1
fi
cat > "$root/usr/sbin/policy-rc.d"''')
    text = once(text, 'run apt-get update\n', '''run apt-get -o APT::Update::Error-Mode=any update
run /bin/sh -ec '. /etc/os-release; test "$VERSION_CODENAME" = forky'
''')
    text = once(text, 'phosh-core phosh phoc greetd squeekboard ',
                'phosh-core phosh phoc greetd phosh-osk-stevia xdg-desktop-portal-phosh ')
    text = once(text, '/usr/bin/squeekboard /usr/sbin/greetd',
                '/usr/bin/phosh-osk-stevia /usr/sbin/greetd')
    # The cache overlay changes the actual install into two guarded branches.
    text = once(text, '# Reuse download files only, never cached apt indexes or a preinstalled rootfs.', '''# AURORA_FORKY_NATIVE_PACKAGES: read fresh authenticated indexes; do not
# import Trixie/Testing mixed binaries or fabricate package versions.
for p in phosh phoc phosh-mobile-settings phosh-osk-stevia xdg-desktop-portal-phosh; do
  candidate=$(run apt-cache policy "$p" | awk '$1 == "Candidate:" {print $2; exit}')
  printf 'FORKY_CANDIDATE %s %s\\n' "$p" "$candidate"
  [[ -n $candidate && $candidate != '(none)' ]]
  run dpkg --compare-versions "$candidate" ge 0.59.0
done
run apt-get -s --no-remove --no-install-recommends install "${packages[@]}"
# Reuse download files only, never cached apt indexes or a preinstalled rootfs.''')
    text = once(text, 'run apt-get -o APT::Keep-Downloaded-Packages=true -y --no-install-recommends --download-only install',
                'run apt-get -o APT::Keep-Downloaded-Packages=true -y --no-remove --no-install-recommends --download-only install')
    text = once(text, 'run apt-get -o APT::Keep-Downloaded-Packages=true install -y --no-install-recommends',
                'run apt-get -o APT::Keep-Downloaded-Packages=true install -y --no-remove --no-install-recommends')
    text = once(text, 'run apt-get install -y --no-install-recommends "${packages[@]}"',
                'run apt-get install -y --no-remove --no-install-recommends "${packages[@]}"')
    text = once(text, 'run test -x /usr/bin/systemctl', '''# Validate installed versions, not only APT candidates.
for p in phosh phoc phosh-mobile-settings phosh-osk-stevia xdg-desktop-portal-phosh; do
  [[ $(run dpkg-query -W -f='${db:Status-Status}' "$p") == installed ]]
  got=$(run dpkg-query -W -f='${Version}' "$p")
  run dpkg --compare-versions "$got" ge 0.59.0
  printf 'FORKY_INSTALLED %s %s\\n' "$p" "$got"
done
run apt-get check
run test -x /usr/bin/systemctl''')
    # Keep dpkg ownership of the Mode Manager in the new shell package.
    text = once(text, 'bash "$repo/common/tablet-shell/build.sh" "$root/var/tmp/tabletos-build"',
                'bash "$repo/common/tablet-shell/build.sh" "$root/var/tmp/tabletos-build" performance')
    text = once(text, 'install -D -m644 "$repo/TABLETOS_VERSION" "$root/usr/share/tabletos/image-version"', '''install -D -m644 "$repo/TABLETOS_VERSION" "$root/usr/share/tabletos/image-version"
printf 'forky\\n' > "$root/usr/share/tabletos/distribution-suite"''')
    return text


def gui_overlay(text):
    text = once(text, '$modern_ver == 0.6.6', '$modern_ver == 0.7.1')
    old = "        printf '\\nTABLETOS_GUI_OK\\n'"
    new = '''        # Forky gate: real native packages and live compositor required.
        if [[ $(cat /usr/share/tabletos/distribution-suite) != forky ]] || ! pgrep -u tablet -x phoc >/dev/null; then
          echo TABLETOS_FORKY_SESSION_MISMATCH; exit 1
        fi
        for pkg in phosh phoc phosh-mobile-settings phosh-osk-stevia xdg-desktop-portal-phosh; do
          installed_version=$(dpkg-query -W -f='${Version}' "$pkg") || exit 1
          dpkg --compare-versions "$installed_version" ge 0.59.0 || exit 1
          printf 'FORKY_GUI_PACKAGE %s %s\\n' "$pkg" "$installed_version"
        done
        echo TABLETOS_FORKY_NATIVE_GUI_READY
'''+old
    return once(text, old, new)


# AURORA_FORKY_FIX2_RUNTIME_GUARDS
# The image identity changed, but the performance state wire protocol did not.
def performance_engine_overlay(text):
    text = once(text, "def run():\n", '''def require_forky_image():
    if (read('/usr/share/tabletos/image-version') != '0.7.1' or
            read('/usr/share/tabletos/distribution-suite') != 'forky'):
        raise RuntimeError('Performance Engine requires the TabletOS Forky 0.7.1 image')


def run():
''')
    return once(text, "    if read('/usr/share/tabletos/image-version') != '0.6.6':\n"
                      "        raise RuntimeError('This service is restricted to the v0.6.6 performance image')\n",
                "    require_forky_image()\n")


def updater_runtime_overlay(text):
    # Keep the original base-version, kernel marker and mode-manager checks.
    old = '''    if info.get('ID', '').strip('"') != 'debian' or info.get('VERSION_CODENAME', '').strip('"') != 'trixie':
        raise RuntimeError('Wymagany TabletOS na Debianie 13 (trixie).')'''
    new = '''    if (info.get('ID', '').strip('"') != 'debian' or
            info.get('VERSION_CODENAME', '').strip('"') != 'forky' or
            Path('/usr/share/tabletos/distribution-suite').read_text().strip() != 'forky' or
            not performance_image()):
        raise RuntimeError('Wymagany TabletOS Forky 0.7.1 (Miix Performance).')'''
    text = once(text, old, new)
    # Now that check_os permits Forky, never let the old Trixie-only AuroraTube
    # action add a Trixie APT source. Use native packages with the same strict
    # feature allowlist, confirmation and second simulation instead.
    start = 'def tube_install():\n'
    end = '\n\n# AURORA_0615_MAINTENANCE:'
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError('Unexpected AuroraTube source anchors')
    a = text.index(start); b = text.index(end, a)
    original = text[a:b]
    if "'yt-dlp/trixie-backports','quickjs/trixie','mpv'" not in original or 'brave_new_file(TUBE_BACKPORT_SOURCE' not in original:
        raise ValueError('Review changed AuroraTube implementation')
    # Keep the original transaction and protection logic; replace only source
    # selection and the old backport-specific version requirement.
    native = '''def tube_install():
    if not performance_image():raise RuntimeError('Wymagany Miix Performance')
    dpkg_ready()
    command(['/usr/bin/apt-get','-o','APT::Update::Error-Mode=any','update'])
    args=['--no-install-recommends','install','yt-dlp/forky','quickjs/forky','mpv/forky']
    plan=apt_simulate(args);actual=tube_install_plan(plan)
    if not actual:
        print('Silnik AuroraTube jest juz zainstalowany.');return
    print(plan,flush=True)
    confirm('Zainstalowac tylko powyzsze pakiety z Debiana Forky?')
    if tube_install_plan(apt_simulate(args))!=actual:raise RuntimeError('AuroraTube: plan APT zmienil sie; przerwano.')
    command(['/usr/bin/apt-get','--no-remove','-y',*args])
    clean_apt_cache()
    print('OK. Otworz ponownie AuroraTube. Restart nie jest potrzebny.')
'''
    text = text[:a] + native.rstrip('\n') + text[b:]
    return once(text, "        if base=='yt-dlp' and '~bpo13+' not in target:\n"
                      "            raise RuntimeError('AuroraTube: oczekiwano wersji Debian 13 backports.')\n", '')


def prepare(root):
    root = Path(root).resolve()
    if root == Path('/') or (root/'TABLETOS_VERSION').read_text().strip() != '0.5.3':
        raise ValueError('Expected untouched classic source checkout (0.5.3)')
    # First reuse the tested Stable integration, including IA32 boot kit and
    # current native Aurora launcher. Only this disposable tree is modified.
    load('stable_prepare',root/PERF/'prepare-ci.py').prepare(root)
    load('download_cache',root/PERF/'prepare-package-cache.py').prepare(root)
    changes = {}
    def edit(rel, func):
        p = root/rel
        if p.is_symlink() or not p.is_file(): raise ValueError('Not a regular source: '+str(p))
        changes[p] = func(p.read_text())
    reliability=load('forky_reliability',Path(__file__).with_name('reliability.py'))
    edit('common/system/build-rootfs.sh', lambda t: reliability.rootfs_overlay(rootfs_overlay(t)))
    edit('common/system/tabletos-web',reliability.web_overlay)
    edit('common/system/build-rootfs-ci.sh', lambda t: once(once(t,'debian:13-slim','debian:forky-slim'),
        'apt-get update &&', 'apt-get -o APT::Update::Error-Mode=any update &&'))
    for name in ('install-graphics.sh','install-rootfs.sh','install-userspace.sh','install-tablet-experience.sh'):
        def guard(text, name=name):
            text = once(text, '$(cat "$root/usr/share/tabletos/image-version") == 0.6.6',
                        '$(cat "$root/usr/share/tabletos/image-version") == 0.7.1 && $(cat "$root/usr/share/tabletos/distribution-suite") == forky')
            if name == 'install-graphics.sh':
                text=once(text,'$(cat "$root/usr/share/tabletos/shell-version") == 0.6.6','$(cat "$root/usr/share/tabletos/shell-version") == 0.7.1')
                text=once(text,"MODERN_VERSION = '0.6.6'", "MODERN_VERSION = '0.7.1'")
            return text
        edit(PERF/name, guard)
    edit(PERF/'gui-probe.sh', gui_overlay)
    edit(PERF/'perf_engine.py', performance_engine_overlay)
    edit('common/tablet-shell/tabletos-launcher', lambda t: once(once(t,"MODERN_VERSION = '0.6.6'", "MODERN_VERSION = '0.7.1'"),
        "    except OSError: return '0.6.16'", "    except OSError: return '0.7.1'"))
    launcher=root/'common/tablet-shell/tabletos-launcher'
    changes[launcher]=reliability.launcher_overlay(changes[launcher])
    # The existing performance feature checks remain valid, but no legacy
    # stable OTA package must replace this distinct Forky shell.
    edit('common/tablet-shell/tabletos-update', lambda t: once(once(t,
        "PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.6.6'", "PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.7.1'"),
        'def latest(installed):\n', '''def latest(installed):
    # Forky has its own image channel. Stable shell OTA is intentionally disabled.
    if Path('/usr/share/tabletos/distribution-suite').read_text().strip() == 'forky':
        raise RuntimeError('Forky Edition: aktualizacje obrazu sa oddzielne od OTA Stable. Uzyj wydania miix-forky.')
'''))
    updater=root/'common/tablet-shell/tabletos-update'
    changes[updater]=updater_runtime_overlay(changes[updater])
    ota=load('forky_ota_overlay',Path(__file__).resolve().parent.parent/'forky-ota'/'overlay.py')
    changes[updater]=ota.updater_overlay(changes[updater])
    menu=reliability.aurora_menu_module()
    changes[updater]=menu.updater_overlay(changes[updater])
    edit('common/tablet-shell/tabletos-update-terminal',menu.terminal_overlay)
    edit('common/tablet-shell/tabletos-update-ui',ota.ui_overlay)
    edit('common/tablet-shell/build.sh',ota.build_channel)
    for p in (root/'TABLETOS_VERSION',root/'common/tablet-shell/VERSION'):
        if p.read_text().strip() != '0.6.6': raise ValueError('Unexpected stable overlay version')
        changes[p]=VERSION+'\n'
    for p,t in changes.items():
        if p.suffix=='.py' or p.name in ('tabletos-launcher','tabletos-update'): compile(t,str(p),'exec')
    for p,t in changes.items(): p.write_text(t)
    for p in changes:
        if p.suffix=='.sh': subprocess.run(['bash','-n',str(p)],check=True)
    print('PASS: isolated Forky overlay; kernel, boot kit and performance state protocol retained; runtime guards updated')


if __name__ == '__main__':
    if len(sys.argv)!=2 or os.environ.get('GITHUB_ACTIONS')!='true':
        raise SystemExit('Only run this overlay in the disposable GitHub Actions image checkout.')
    prepare(sys.argv[1])
