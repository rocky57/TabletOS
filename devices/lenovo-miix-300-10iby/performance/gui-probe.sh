#!/usr/bin/env bash
# VM-only graphical smoke test. Never start shell services manually.
set -Eeuo pipefail
systemd-detect-virt --vm --quiet || exit 0
source /usr/local/lib/tabletos/vm-lab-env.sh
is_tabletos_lab || exit 0
[[ -c /dev/ttyS0 ]] || exit 0
uid=$(id -u tablet)
runtime=/run/user/$uid
as_tablet(){ timeout 10s runuser -u tablet -- env HOME=/home/tablet XDG_CONFIG_HOME=/home/tablet/.config GSETTINGS_BACKEND=dconf "XDG_RUNTIME_DIR=$runtime" "DBUS_SESSION_BUS_ADDRESS=unix:path=$runtime/bus" "$@"; }
probe(){
  local pid display info
  [[ -S $runtime/bus ]] || return 1
  as_tablet systemctl --user is-active --quiet graphical-session.target || return 1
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
  as_tablet bash -c 'source /usr/local/lib/tabletos/vm-lab-env.sh; configure_lab_idle' || return 1
  as_tablet gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type nothing || true
  as_tablet gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type nothing || true
  return 0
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
# Inspect the actual compositor output independently of the QEMU scanout.
# All of this is behind the VM-only guard above. Never capture physical devices.
shell_display(){
  tr '\0' '\n' < "/proc/$1/environ" | sed -n 's/^WAYLAND_DISPLAY=//p'
}
ensure_display_on(){
  local pid=$1 display info output
  display=$(shell_display "$pid") || return 1
  [[ $display =~ ^wayland-[0-9]+$ && -S $runtime/$display ]] || return 1
  info=$(as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr) || return 1
  output=$(printf '%s\n' "$info" | awk '/^[^[:space:]]/ && /^Virtual-[0-9]+([[:space:]]|$)/ {print $1}')
  [[ $output =~ ^Virtual-[0-9]+$ ]] || { echo "Expected a single Virtual output; got: $output"; return 1; }
  if ! grep -Eq '1280x800.*\([^)]*current' <<< "$info" || ! grep -Eq 'Scale:[[:space:]]+1(\.0+)?[[:space:]]*$' <<< "$info"; then
    as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr --output "$output" --on --mode 1280x800 --scale 1 --transform normal || return 1
  fi
  local power
  power=$(as_tablet env "WAYLAND_DISPLAY=$display" wlopm) || return 1
  if ! grep -qxF "$output on" <<< "$power"; then
    as_tablet env "WAYLAND_DISPLAY=$display" wlopm --on "$output" || return 1
  fi
  info=$(as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr) || return 1
  grep -Eq '1280x800.*\([^)]*current' <<< "$info" || { printf "Mode mismatch:\n%s\n" "$info"; return 1; }
  grep -Eq 'Scale:[[:space:]]+1(\.0+)?[[:space:]]*$' <<< "$info" || { printf "Scale mismatch:\n%s\n" "$info"; return 1; }
  power=$(as_tablet env "WAYLAND_DISPLAY=$display" wlopm) || return 1
  grep -qxF "$output on" <<< "$power" || { printf "Output still not powered on:\n%s\n" "$power"; return 1; }
  [[ $(as_tablet gsettings get org.gnome.desktop.session idle-delay) == 'uint32 0' ]] || return 1
  [[ $(as_tablet gsettings get org.gnome.desktop.screensaver lock-enabled) == false ]] || return 1
  [[ $(as_tablet busctl --user --auto-start=no --timeout=5s call org.gnome.ScreenSaver /org/gnome/ScreenSaver org.gnome.ScreenSaver GetActive) == 'b false' ]] || return 1
  # The existing desktop autostarts its native launcher. Its process alone is
  # not visual proof; the host still requires two usable framebuffer captures.
  pgrep -u "$uid" -f '(^|[[:space:]])/usr/bin/tabletos-launcher([[:space:]]|$)' >/dev/null || { echo "Launcher not running"; return 1; }
  printf 'VM output verified: %s on; 1280x800; scale 1; launcher running\n' "$output"
}
capture_guest(){
  local pid=$1 display png bytes sum
  display=$(shell_display "$pid") || return 1
  [[ $display =~ ^wayland-[0-9]+$ && -S $runtime/$display ]] || return 1
  echo '=== compositor outputs ==='
  as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr || true
  as_tablet env "WAYLAND_DISPLAY=$display" wlopm || true
  # Diagnostics must not toggle the output after readiness has been checked.
  png=$(mktemp /tmp/tabletos-vm-screen.XXXXXX)
  if as_tablet env "WAYLAND_DISPLAY=$display" grim - > "$png"; then
    bytes=$(stat -c %s "$png")
    if ((bytes > 8 && bytes <= 524288)); then
      sum=$(sha256sum "$png"); sum=${sum%% *}
      printf '\nTABLETOS_GUEST_PNG %s ' "$sum"
      base64 -w0 "$png"
      printf '\n'
    else
      echo "Guest PNG outside diagnostic size limit: $bytes"
    fi
  else
    echo 'Guest Wayland capture failed (diagnostic only)'
  fi
  rm -f -- "$png"
}
# Require the same live shell in two consecutive checks. This is not a visual
# assertion about the exact screen; Virtual Lab captures the real framebuffer.
end=$((SECONDS+210)); last=''; stable=0
while ((SECONDS < end)); do
  if ((idle_configured == 0)) && [[ -S $runtime/bus ]]; then
    if configure_vm_display > /run/tabletos-vm-display-settings.log 2>&1; then
      idle_configured=1
    fi
  fi
  if ((idle_configured == 1)) && pid=$(probe 2>/dev/null) && ensure_display_on "$pid" > /run/tabletos-vm-output.log 2>&1; then
    if [[ $pid == "$last" ]]; then stable=$((stable+1)); else stable=1; last=$pid; fi
    if ((stable >= 2)); then
      # Separate the marker from an unterminated serial-getty login prompt.
      {
        printf '\n'; output_report
        echo "VM idle configuration verified: $idle_configured"
        if [[ -r /run/tabletos-vm-display-settings.log ]]; then
          cat /run/tabletos-vm-display-settings.log
        fi
        cat /run/tabletos-vm-output.log
        # Keep the optional independent guest capture; it is not a substitute
        # for the host framebuffer gate. Emit readiness AFTER output checks.
        capture_guest "$pid" || true
        printf '\nTABLETOS_GUI_OK\n'
        echo '=== graphical service log ==='
        journalctl -b -u phosh.service -n 50 --no-pager -l || true
        echo '=== user session log ==='
        journalctl -b _UID="$uid" -n 80 --no-pager -l || true
        printf '\nTABLETOS_GUI_CAPTURE_DIAGNOSTICS_END\n'
      } > /dev/ttyS0 2>&1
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
  echo "VM idle configuration verified: $idle_configured"
  for f in /run/tabletos-vm-display-settings.log /run/tabletos-vm-output.log; do
    [[ ! -r $f ]] || cat "$f"
  done
  stat -c '%U:%G %a %n' /home/tablet /home/tablet/.config /home/tablet/.config/dconf || true
  if pid=$(probe 2>/dev/null); then capture_guest "$pid" || true; fi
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
