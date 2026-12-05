#!/usr/bin/env bash
# CI-only, fresh Miix preview rootfs. Use Debian's complete mobile session.
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(realpath "${1:?CI rootfs}")
[[ $EUID == 0 && $root != / && -f $root/usr/share/tabletos/image-version && $(cat "$root/usr/share/tabletos/image-version") == 0.6.3 ]]
run(){ chroot "$root" "$@"; }
offline(){ run /usr/bin/systemctl --root=/ --no-reload "$@"; }
for file in /usr/bin/gsettings /usr/bin/phosh-session /usr/bin/phoc /usr/libexec/phosh /usr/bin/gnome-session /usr/bin/chvt /usr/bin/wayland-info /usr/bin/busctl /usr/bin/wlopm /usr/bin/wlr-randr /usr/bin/grim; do
  [[ -x $root$file ]] || { echo "Missing graphical dependency: $file" >&2; exit 1; }
done
for pkg in phosh-core libglib2.0-bin gsettings-desktop-schemas gnome-session-common libpam-systemd dconf-gsettings-backend dconf-service; do
  [[ $(run dpkg-query -W -f='${db:Status-Status}' "$pkg") == installed ]]
done
run /usr/bin/env GSETTINGS_BACKEND=memory /usr/bin/gsettings get org.gnome.system.locale region
[[ -f $root/usr/lib/systemd/user/mobi.phosh.Shell.service && -f $root/usr/lib/systemd/user/mobi.phosh.Shell.target ]]
[[ -f $root/usr/lib/systemd/user/gnome-session@phosh.target.d/session.conf ]]
[[ -f $root/usr/share/gnome-session/sessions/phosh.session && -f $root/usr/lib/systemd/system/phosh.service ]]
# One owner of the graphical seat. The vendor unit opens PAM with the
# Wayland session type, rather than starting a tty session through agreety.
offline disable greetd.service
offline mask greetd.service
install -D -m755 "$here/phosh-start.sh" "$root/usr/local/bin/tabletos-phosh-start"
mkdir -p "$root/etc/systemd/system/phosh.service.d"
cat > "$root/etc/systemd/system/phosh.service.d/90-tabletos.conf" <<'UNIT'
[Unit]
StartLimitIntervalSec=120
StartLimitBurst=3
[Service]
User=tablet
PAMName=login
WorkingDirectory=/home/tablet
Environment=XDG_SESSION_TYPE=wayland
Environment=XDG_SESSION_CLASS=user
Environment=XDG_SESSION_DESKTOP=phosh
Environment=XDG_CURRENT_DESKTOP=Phosh:GNOME
TTYPath=/dev/tty7
ExecStartPre=+/usr/bin/chvt 7
ExecStart=
ExecStart=/usr/local/bin/tabletos-phosh-start
Restart=on-failure
RestartSec=5s
UNIT
offline enable phosh.service
offline is-enabled phosh.service
[[ $(offline is-enabled greetd.service || true) == masked ]]
[[ $(offline get-default) == graphical.target ]]
# The probe runs ONLY in a VM. It never screenshots a physical user's session.
install -D -m755 "$here/gui-probe.sh" "$root/usr/local/lib/tabletos/gui-probe"
install -D -m644 "$here/tabletos-gui-check.service" "$root/etc/systemd/system/tabletos-gui-check.service"
offline enable tabletos-gui-check.service
printf 'PASS: complete Phosh runtime and exclusive Wayland service configured\n'
