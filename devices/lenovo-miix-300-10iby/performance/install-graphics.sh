#!/usr/bin/env bash
# CI-only, fresh Miix preview rootfs. Use Debian's complete mobile session.
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(realpath "${1:?CI rootfs}")
[[ $EUID == 0 && $root != / && -f $root/usr/share/tabletos/image-version && $(cat "$root/usr/share/tabletos/image-version") == 0.6.6 ]]
run(){ chroot "$root" "$@"; }
offline(){ run /usr/bin/systemctl --root=/ --no-reload "$@"; }
for file in /usr/bin/gsettings /usr/bin/phosh-session /usr/bin/phoc /usr/libexec/phosh /usr/bin/gnome-session /usr/bin/chvt /usr/bin/wayland-info /usr/bin/busctl /usr/bin/wlopm /usr/bin/wlr-randr /usr/bin/grim; do
  [[ -x $root$file ]] || { echo "Missing graphical dependency: $file" >&2; exit 1; }
done
for pkg in phosh-core libglib2.0-bin gsettings-desktop-schemas gnome-session-common libpam-systemd dconf-gsettings-backend dconf-service librsvg2-common; do
  [[ $(run dpkg-query -W -f='${db:Status-Status}' "$pkg") == installed ]]
done
run /usr/bin/env GSETTINGS_BACKEND=memory /usr/bin/gsettings get org.gnome.system.locale region
[[ -f $root/usr/lib/systemd/user/mobi.phosh.Shell.service && -f $root/usr/lib/systemd/user/mobi.phosh.Shell.target ]]
[[ -f $root/usr/lib/systemd/user/gnome-session@phosh.target.d/session.conf ]]
[[ -f $root/usr/share/gnome-session/sessions/phosh.session && -f $root/usr/lib/systemd/system/phosh.service ]]
# The base rootfs creates /home/tablet/.config as root after useradd.
# Repair the FRESH image only, without following symlinks or touching host users.
# Verify as tablet: root's test -w would hide the real permission defect.
[[ $(run getent passwd tablet | cut -d: -f6) == /home/tablet ]]
[[ -d $root/home/tablet && ! -L $root/home/tablet ]]
for dir in .config .config/dconf .cache .local .local/share; do
  [[ ! -L $root/home/tablet/$dir ]]
  run install -d -m700 -o tablet -g "$(run id -gn tablet)" "/home/tablet/$dir"
done
run chown -hR -- tablet:"$(run id -gn tablet)" /home/tablet
for dir in /home/tablet /home/tablet/.config /home/tablet/.config/dconf /home/tablet/.cache /home/tablet/.local/share; do
  run runuser -u tablet -- test -w "$dir"
done
run runuser -u tablet -- sh -c 'umask 077; f=$(mktemp /home/tablet/.config/dconf/.write-test.XXXXXX) && rm -- "$f"'
printf 'PASS: tablet home and DConf directories writable by tablet\n'
# Assert the DEB installed the expected modern shell, not a stale base launcher.
[[ $(cat "$root/usr/share/tabletos/shell-version") == 0.6.6 ]]
grep -qF "MODERN_VERSION = '0.6.6'" "$root/usr/bin/tabletos-launcher"
# Preserve both the original launcher desktop ID and the GTK Wayland app ID.
if [[ -f $root/usr/share/applications/tabletos.desktop && ! -e $root/usr/share/applications/tabletos-launcher.desktop ]]; then
  cat > "$root/usr/share/applications/tabletos-launcher.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=TabletOS
Exec=tabletos-launcher
Icon=applications-system
Terminal=false
NoDisplay=true
DESKTOP
fi
# One owner of the graphical seat. The vendor unit opens PAM with the
# Wayland session type, rather than starting a tty session through agreety.
offline disable greetd.service
offline mask greetd.service
install -D -m755 "$here/phosh-start.sh" "$root/usr/local/bin/tabletos-phosh-start"
install -D -m644 "$here/vm-lab-env.sh" "$root/usr/local/lib/tabletos/vm-lab-env.sh"
install -D -m755 "$here/phosh-shell.sh" "$root/usr/local/bin/tabletos-phosh-shell"
# Retain the vendor unit and all its dependencies; change only ExecStart.
# Preserve vendor arguments on real devices, fail closed for an unknown unit.
vendor="$root/usr/lib/systemd/user/mobi.phosh.Shell.service"
command=$(sed -n 's|^ExecStart=/usr/libexec/phosh\([[:space:]].*\)\?$|ExecStart=/usr/local/bin/tabletos-phosh-shell\1|p' "$vendor")
[[ -n $command && $command != *$'\n'* ]] || { echo 'Unexpected vendor Phosh ExecStart; review before changing session' >&2; exit 1; }
mkdir -p "$root/etc/systemd/user/mobi.phosh.Shell.service.d"
printf '[Service]\nExecStart=\n%s\n' "$command" > "$root/etc/systemd/user/mobi.phosh.Shell.service.d/90-tabletos-lab.conf"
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
# TABLETOS_VT7_HUP_FIX: retain vendor PAM and pre-start VT selection.
install -D -m644 "$here/phosh-vt-start.conf" "$root/etc/systemd/system/phosh.service.d/91-tabletos-vt-start.conf"
offline enable phosh.service
offline is-enabled phosh.service
[[ $(offline is-enabled greetd.service || true) == masked ]]
[[ $(offline get-default) == graphical.target ]]
# The probe runs ONLY in a VM. It never screenshots a physical user's session.
install -D -m755 "$here/gui-probe.sh" "$root/usr/local/lib/tabletos/gui-probe"
install -D -m644 "$here/tabletos-gui-check.service" "$root/etc/systemd/system/tabletos-gui-check.service"
offline enable tabletos-gui-check.service
bash "$here/install-tablet-experience.sh" "$root"
printf 'PASS: complete Phosh runtime and exclusive Wayland service configured\n'
