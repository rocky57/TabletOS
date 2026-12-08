#!/usr/bin/env bash
# CI: only a fresh Forky 0.7.1 image. Never operate on a running host.
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(realpath "$1")
[[ $EUID == 0 && $root != / && $(cat "$root/usr/share/tabletos/image-version") == 0.7.1 && $(cat "$root/usr/share/tabletos/distribution-suite") == forky ]]
run(){ chroot "$root" "$@"; }
for item in firstboot.py support-root.py support-ui.py firstboot-ui.py trace.py; do
  python3 -c 'import sys; p=sys.argv[1]; compile(open(p).read(),p,"exec")' "$here/$item"
done
install -D -m755 "$here/firstboot.py" "$root/usr/local/sbin/tabletos-firstboot"
install -D -m755 "$here/firstboot-ui.py" "$root/usr/local/bin/tabletos-firstboot-ui"
install -D -m755 "$here/support-root.py" "$root/usr/local/sbin/tabletos-support-root"
install -D -m755 "$here/support-ui.py" "$root/usr/local/bin/tabletos-support"
install -D -m755 "$here/vt-start.sh" "$root/usr/local/sbin/tabletos-vt-start"
# Native Phosh tablet lockscreen policy; do not force transforms while locked.
if [[ -f $root/etc/machine-info ]]; then sed -i '/^CHASSIS=/d' "$root/etc/machine-info"; fi
printf 'CHASSIS=tablet\n' >> "$root/etc/machine-info"
install -d -m755 "$root/etc/NetworkManager/conf.d"
cat > "$root/etc/NetworkManager/conf.d/95-tabletos-forky-wifi.conf" <<'NM'
# Only this old Realtek driver; no changes to WPA, PMF or passwords.
[device-tabletos-rtl8723bs]
match-device=driver:r8723bs,driver:rtl8723bs
wifi.backend=wpa_supplicant
wifi.scan-rand-mac-address=no
NM
# Keep all kernel logs in the journal, not printed over the password prompt.
install -d -m755 "$root/etc/sysctl.d"
printf 'kernel.printk = 4 4 1 4\n' > "$root/etc/sysctl.d/95-tabletos-console.conf"
install -d -m755 "$root/var/lib/tabletos"
[[ ! -e $root/var/lib/tabletos/admin-configured ]]
install -m644 /dev/null "$root/var/lib/tabletos/firstboot-pending"
install -d -m755 "$root/etc/sudoers.d"
printf 'tablet ALL=(root) NOPASSWD:NOLOG_INPUT:NOLOG_OUTPUT: /usr/local/sbin/tabletos-firstboot ""\n' > "$root/etc/sudoers.d/94-tabletos-firstboot"
printf 'tablet ALL=(root) NOPASSWD: /usr/local/sbin/tabletos-support-root ""\n' > "$root/etc/sudoers.d/95-tabletos-support"
chmod 440 "$root/etc/sudoers.d/94-tabletos-firstboot" "$root/etc/sudoers.d/95-tabletos-support"
run /usr/sbin/visudo -c
cat > "$root/usr/local/sbin/tabletos-admin-setup" <<'TTY'
#!/bin/sh
exec /usr/local/sbin/tabletos-firstboot --console
TTY
chmod 755 "$root/usr/local/sbin/tabletos-admin-setup"
install -d -m755 "$root/etc/systemd/system/tabletos-admin-setup.service.d"
printf '[Service]\nTTYVHangup=no\n' > "$root/etc/systemd/system/tabletos-admin-setup.service.d/90-forky-console.conf"
python3 - "$root" <<'PY'
from pathlib import Path
import sys
root=Path(sys.argv[1])
def replace(path,old,new):
    p=root/path;t=p.read_text()
    if t.count(old)!=1:raise SystemExit('Unexpected install anchor '+str(p))
    p.write_text(t.replace(old,new,1))
replace('etc/systemd/system/phosh.service.d/90-tabletos.conf',
        'ExecStartPre=+/usr/bin/chvt 7','ExecStartPre=+/usr/local/sbin/tabletos-vt-start')
replace('usr/local/bin/tabletos-phosh-shell','fi\nexec /usr/libexec/phosh "$@"',
        'fi\n# Fresh account only: permit its local first-boot setup, not subsequent unlocks.\nif [[ -f /var/lib/tabletos/firstboot-pending && ! -e /var/lib/tabletos/admin-configured && ! -e /var/lib/tabletos/firstboot-writing ]]; then\n  exec /usr/libexec/phosh "$@" --unlocked\nfi\nexec /usr/libexec/phosh "$@"')
PY
install -d -m755 "$root/etc/xdg/autostart" "$root/usr/share/applications"
cat > "$root/etc/xdg/autostart/tabletos-firstboot.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=TabletOS - Pierwsze uruchomienie
Exec=/usr/local/bin/tabletos-firstboot-ui
Icon=changes-prevent-symbolic
Terminal=false
NoDisplay=true
DESKTOP
cat > "$root/usr/share/applications/tabletos-support.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Zbierz logi
Comment=Przygotuj lokalny ZIP diagnostyczny TabletOS
Exec=/usr/local/bin/tabletos-support
Icon=utilities-system-monitor
Terminal=false
Categories=System;
DESKTOP
# Forky fresh image only: enabled by default, can be switched off in Aurora.
run install -d -m700 -o tablet -g "$(run id -gn tablet)" /home/tablet/.config/tabletos
printf 'on\n' > "$root/home/tablet/.config/tabletos/system-gestures"
run chown tablet:"$(run id -gn tablet)" /home/tablet/.config/tabletos/system-gestures
chmod 600 "$root/home/tablet/.config/tabletos/system-gestures"
run /usr/bin/python3 -c 'import gi,cairo; gi.require_version("GtkLayerShell","0.1"); from gi.repository import GtkLayerShell'
for bin in wlrctl wtype; do run test -x "/usr/bin/$bin"; done
# Validate configuration without activating host networking.
run /usr/sbin/NetworkManager --print-config | grep '^\[device-tabletos-rtl8723bs\]$' >/dev/null
bash -n "$root/usr/local/bin/tabletos-phosh-shell"
bash -n "$root/usr/local/sbin/tabletos-vt-start"
printf 'PASS: Forky 0.7.1 setup, support, chassis and gestures installed\n'
