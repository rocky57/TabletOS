#!/usr/bin/env bash
# VM-only graphical smoke test. Never start shell services manually.
set -Eeuo pipefail
systemd-detect-virt --vm --quiet || exit 0
[[ -c /dev/ttyS0 ]] || exit 0
uid=$(id -u tablet)
runtime=/run/user/$uid
as_tablet(){ timeout 10s runuser -u tablet -- env "XDG_RUNTIME_DIR=$runtime" "DBUS_SESSION_BUS_ADDRESS=unix:path=$runtime/bus" "$@"; }
probe(){
  local pid display info
  [[ -S $runtime/bus ]] || return 1
  as_tablet systemctl --user is-active --quiet mobi.phosh.Shell.service || return 1
  pid=$(as_tablet systemctl --user show -p MainPID --value mobi.phosh.Shell.service) || return 1
  [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/exe") == /usr/libexec/phosh ]] || return 1
  [[ $(stat -c %u "/proc/$pid") == "$uid" ]] || return 1
  [[ $(cat /sys/class/tty/tty0/active) == tty7 ]] || return 1
  display=$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^WAYLAND_DISPLAY=//p') || return 1
  [[ $display =~ ^wayland-[0-9]+$ && -S $runtime/$display ]] || return 1
  info=$(as_tablet env "WAYLAND_DISPLAY=$display" wayland-info) || return 1
  [[ $info == *wl_output* ]] || return 1
  # Ping a name owned by the running shell; never D-Bus auto-activate it.
  as_tablet busctl --user --auto-start=no --timeout=5s call org.gnome.Shell.Screenshot /org/gnome/Shell/Screenshot org.freedesktop.DBus.Peer Ping >/dev/null || return 1
  printf '%s\n' "$pid"
}
# Require the same live shell in two consecutive checks. This is not a visual
# assertion about the exact screen; Virtual Lab captures the real framebuffer.
end=$((SECONDS+210)); last=''; stable=0
while ((SECONDS < end)); do
  if pid=$(probe 2>/dev/null); then
    if [[ $pid == "$last" ]]; then stable=$((stable+1)); else stable=1; last=$pid; fi
    if ((stable >= 2)); then
      printf 'TABLETOS_GUI_OK\n' > /dev/ttyS0
      echo 'TabletOS GUI probe passed: Phosh, Wayland output, live D-Bus and active VT7'
      exit 0
    fi
  else last=''; stable=0; fi
  sleep 5
done
{
  echo TABLETOS_GUI_FAILED
  journalctl -b -u phosh.service -n 50 --no-pager || true
  journalctl -b _UID="$uid" -n 65 --no-pager || true
  systemctl status phosh.service --no-pager || true
} > /dev/ttyS0 2>&1
exit 1
