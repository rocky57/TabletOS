#!/bin/sh
# Runs only as desktop user. No keys, names, IPs, pairing or firewall changes.
set -eu
[ "$(id -u)" != 0 ] || exit 1
/usr/bin/systemctl --user is-active --quiet graphical-session.target || exit 0
for attempt in 1 2 3; do
  state=$(LC_ALL=C /usr/bin/nmcli -t -f STATE general 2>/dev/null || true)
  owner=$(/usr/bin/busctl --user --timeout=2s call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus NameHasOwner s org.kde.kdeconnect 2>/dev/null || true)
  if [ "$owner" = 'b true' ] && { [ "$state" = connected ] || [ "$state" = 'connected (local only)' ] || [ "$state" = 'connected (site only)' ]; }; then
    if /usr/bin/timeout 8s /usr/bin/kdeconnect-cli --refresh >/dev/null 2>&1; then
      echo TABLETOS_KDE_REFRESH_OK; exit 0
    fi
  fi
  [ "$attempt" = 3 ] || sleep 5
done
echo TABLETOS_KDE_REFRESH_UNAVAILABLE
exit 1
