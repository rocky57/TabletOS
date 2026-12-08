#!/bin/sh
# Root-owned state recovery and no forced VT takeover while repairing the system.
set -eu
state=/var/lib/tabletos
exec 9>"$state/firstboot.lock"
flock -x 9
if [ -e "$state/firstboot-pending" ]; then
    hash=$(awk -F: '$1=="tablet" {print $2}' /etc/shadow)
    case "$hash" in ''|'!'|'!!'|'*') rm -f "$state/firstboot-writing" ;; *)
        install -m 600 /dev/null "$state/admin-configured"
        rm -f "$state/firstboot-pending" "$state/firstboot-writing" /etc/sudoers.d/94-tabletos-firstboot
        ;;
    esac
fi
if [ -e "$state/admin-configured" ]; then
    rm -f "$state/firstboot-pending" "$state/firstboot-writing" /etc/sudoers.d/94-tabletos-firstboot
    systemctl unmask getty@tty2.service >/dev/null 2>&1 || true
    systemctl --no-block start getty@tty2.service >/dev/null 2>&1 || true
fi
case "$(cat /sys/class/tty/tty0/active 2>/dev/null || true)" in
    tty1|tty7) exec /usr/bin/chvt 7 ;;
    *) exit 0 ;;
esac
