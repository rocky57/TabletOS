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
# Prevent idle blanking in disposable VMs only. The physical tablet keeps
# its normal screen-lock and power policies. A failed setting is logged,
# not interpreted as successful GUI readiness.
idle_configured=0
configure_vm_display(){
  [[ -S $runtime/bus ]] || return 1
  as_tablet gsettings set org.gnome.desktop.session idle-delay 0 || return 1
  [[ $(as_tablet gsettings get org.gnome.desktop.session idle-delay) == 'uint32 0' ]] || return 1
  as_tablet gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type nothing || true
  as_tablet gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type nothing || true
}
output_report(){
  echo '=== VM display state ==='
  for connector in /sys/class/drm/card*-*/status; do
    [[ -r $connector ]] || continue
    printf '%s: ' "${connector%/status}"
    cat "$connector"
    cat "${connector%/status}/enabled" 2>/dev/null || true
  done
  as_tablet gsettings get org.gnome.desktop.session idle-delay || true
  as_tablet busctl --user --auto-start=no --timeout=5s call org.gnome.ScreenSaver /org/gnome/ScreenSaver org.gnome.ScreenSaver GetActive || true
}
# Require the same live shell in two consecutive checks. This is not a visual
# assertion about the exact screen; Virtual Lab captures the real framebuffer.
end=$((SECONDS+210)); last=''; stable=0
while ((SECONDS < end)); do
  if ((idle_configured == 0)) && configure_vm_display >/dev/null 2>&1; then
    idle_configured=1
  fi
  if pid=$(probe 2>/dev/null); then
    if [[ $pid == "$last" ]]; then stable=$((stable+1)); else stable=1; last=$pid; fi
    if ((stable >= 2)); then
      # Separate the marker from an unterminated serial-getty login prompt.
      { printf '\n'; output_report; printf '\nTABLETOS_GUI_OK\n'; } > /dev/ttyS0 2>&1
      echo 'TabletOS GUI probe passed: Phosh, Wayland output, live D-Bus and active VT7'
      exit 0
    fi
  else last=''; stable=0; fi
  # No need to wait out the entire timeout after systemd exhausts its retries.
  if [[ $(systemctl show -p ActiveState --value phosh.service) == failed && $(systemctl show -p SubState --value phosh.service) == failed ]]; then
    break
  fi
  sleep 5
done
{
  printf '\nTABLETOS_GUI_FAILED\n'
  output_report
  echo '=== kernel and renderer ==='
  uname -a
  grep -m1 '^flags' /proc/cpuinfo || true
  dpkg-query -W phosh phoc libgl1-mesa-dri libegl-mesa0 || true
  free -m || true
  echo '=== kernel errors ==='
  journalctl -b -k --no-pager -n 200 | grep -Ei 'segfault|trap|drm|oom|gpu|hang|lockup' || true
  echo '=== display service ==='
  journalctl -b -u phosh.service -n 150 --no-pager -l || true
  echo '=== session and compositor ==='
  journalctl -b _UID="$uid" -n 200 --no-pager -l || true
  systemctl status phosh.service --no-pager -l || true
  echo TABLETOS_GUI_DIAGNOSTICS_END
} > /dev/ttyS0 2>&1
exit 1
