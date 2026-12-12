#!/bin/sh
# NetworkManager invokes this as root. Never execute user code as root.
set -eu
case "${2:-}" in up|dhcp4-change|dhcp6-change) ;; *) exit 0;; esac
uid=$(/usr/bin/id -u tablet 2>/dev/null) || exit 0
[ "$uid" -ge 1000 ] || exit 0
runtime=/run/user/$uid
[ -S "$runtime/bus" ] || exit 0
# Nonblocking: do not delay NetworkManager or freeze system-sleep hooks.
/usr/sbin/runuser -u tablet -- /usr/bin/env "XDG_RUNTIME_DIR=$runtime" "DBUS_SESSION_BUS_ADDRESS=unix:path=$runtime/bus" /usr/bin/systemctl --user --no-block start tabletos-kde-refresh.service >/dev/null 2>&1 || true
