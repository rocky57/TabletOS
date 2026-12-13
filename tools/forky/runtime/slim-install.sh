#!/usr/bin/env bash
# Configure only a fresh disposable Forky image. Never touch the live host.
set -Eeuo pipefail
root=$(realpath "${1:?target rootfs}")
[[ $EUID == 0 && $root != / && $(cat "$root/usr/share/tabletos/image-version") == 0.7.1 && $(cat "$root/usr/share/tabletos/distribution-suite") == forky ]]
run(){ chroot "$root" "$@"; }
installed(){ [[ $(run dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null || true) == installed ]]; }
for p in brave-browser kdeconnect qt6-wayland tabletos-kids mpv yt-dlp quickjs phosh phoc pipewire wireplumber; do
 installed "$p" || { echo "Missing required package: $p"; exit 1; }
done
for p in chromium firefox-esr firefox google-chrome-stable localsend localsend-app; do
 if installed "$p"; then echo "Unexpected package in clean image: $p"; exit 1; fi
done
[[ $(run dpkg-query -W -f='${Version}' tabletos-kids) == 2.0.1 ]]
# Resolve absolute symlinks and alternatives within the target filesystem.
run test -x /usr/bin/brave-browser || { echo 'Missing Brave executable inside target'; exit 1; }
for executable in /usr/bin/kdeconnect-cli /usr/bin/kdeconnect-app; do
  run test -x "$executable" || { echo "Missing $executable inside target"; exit 1; }
done
run test -f /usr/share/applications/brave-browser.desktop || { echo 'Missing Brave desktop entry inside target'; exit 1; }
# D-Bus service and session start. Use the actual packaged executable location.
mapfile -t daemon_paths < <(run dpkg-query -L kdeconnect | grep -E '^/usr/(bin|lib|libexec)/.*kdeconnectd$|^/usr/bin/kdeconnectd$' | sort -u)
daemon=''
for p in "${daemon_paths[@]}"; do
  if run test -x "$p" && run test -f "$p"; then daemon=$p; break; fi
done
[[ -n $daemon ]] || { echo 'Missing KDE Connect daemon'; exit 1; }
# Override the vendor autostart by its existing desktop-file ID, so Phosh does
# not have to impersonate KDE, and no second independent daemon is launched.
mapfile -t autostarts < <(run dpkg-query -L kdeconnect | grep -E '^/(etc/xdg|usr/share)/autostart/[^/]+\.desktop$' || true)
found=0
for p in "${autostarts[@]}"; do
 if run grep -Eq '^Exec=.*kdeconnectd([[:space:]]|$)' "$p"; then
  name=${p##*/}; found=$((found+1))
  install -d -m755 "$root/home/tablet/.config/autostart"
  printf '[Desktop Entry]\nType=Application\nName=KDE Connect daemon\nExec=%s\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n' "$daemon" > "$root/home/tablet/.config/autostart/$name"
  run chown "tablet:$(run id -gn tablet)" "/home/tablet/.config/autostart/$name"
 fi
done
if [[ $found == 0 ]]; then
 install -d -m755 "$root/home/tablet/.config/autostart"
 printf '[Desktop Entry]\nType=Application\nName=KDE Connect daemon\nExec=%s\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n' "$daemon" > "$root/home/tablet/.config/autostart/org.kde.kdeconnect.daemon.desktop"
 run chown "tablet:$(run id -gn tablet)" /home/tablet/.config/autostart/org.kde.kdeconnect.daemon.desktop
fi
run chown "tablet:$(run id -gn tablet)" /home/tablet/.config/autostart
# Bounded persistent logging, including a previous boot when retained.
install -d -m755 "$root/etc/systemd/journald.conf.d" "$root/var/log/journal"
cat > "$root/etc/systemd/journald.conf.d/90-tabletos-support.conf" <<'CONF'
[Journal]
Storage=persistent
SystemMaxUse=64M
RuntimeMaxUse=16M
MaxRetentionSec=7day
MaxFileSec=1day
CONF
printf 'forky-slim-v1\n' > "$root/usr/share/tabletos/build-profile"
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python3 "$here/stability-config.py" --root "$root"
python3 "$here/app-catalog.py" --root "$root"
run apt-get check
# Do not alter the firewall, password, bootloader or kernel.
printf 'PASS: fresh Forky Slim package inventory, KDE Connect session autostart, bounded journal\n'
