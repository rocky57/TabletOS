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
  # TABLETOS_VT7_HUP_FIX: do not invoke dconf in a nonexistent user session.
  if [[ -S $runtime/bus && $(stat -c %u "$runtime" 2>/dev/null) == "$uid" ]]; then
    as_tablet gsettings get org.gnome.desktop.session idle-delay || true
    as_tablet busctl --user --auto-start=no --timeout=5s call org.gnome.ScreenSaver /org/gnome/ScreenSaver org.gnome.ScreenSaver GetActive || true
  else
    echo 'User runtime directory or session bus unavailable; skipping DConf queries'
  fi
}
# Inspect the actual compositor output independently of the QEMU scanout.
# All of this is behind the VM-only guard above. Never capture physical devices.
shell_display(){
  tr '\0' '\n' < "/proc/$1/environ" | sed -n 's/^WAYLAND_DISPLAY=//p'
}
ensure_display_on(){
  local pid=$1 display info output modern_ver modern_pid modern_theme
  display=$(shell_display "$pid") || return 1
  [[ $display =~ ^wayland-[0-9]+$ && -S $runtime/$display ]] || return 1
  info=$(as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr) || return 1
  output=$(printf '%s\n' "$info" | awk '/^[^[:space:]]/ && /^Virtual-[0-9]+([[:space:]]|$)/ {print $1}')
  [[ $output =~ ^Virtual-[0-9]+$ ]] || { echo "Expected a single Virtual output; got: $output"; return 1; }
  if ! lab_output_ready "$output" <<< "$info"; then
    as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr --output "$output" --on --mode 1280x800 --scale 1 --transform normal || return 1
  fi
  info=$(as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr) || return 1
  lab_output_ready "$output" <<< "$info" || { printf "Mode/scale/output mismatch:\n%s\n" "$info"; return 1; }
  lab_drm_enabled "$output" || { echo "DRM connector not connected and enabled: $output"; return 1; }
  # Do not gate on or manipulate DPMS via wlopm: a compositor may reject its
  # power-control object even though DRM is enabled and real pixels are drawn.
  # The host must STILL capture two usable frames after the readiness marker.
  [[ $(as_tablet gsettings get org.gnome.desktop.session idle-delay) == 'uint32 0' ]] || return 1
  [[ $(as_tablet gsettings get org.gnome.desktop.screensaver lock-enabled) == false ]] || return 1
  [[ $(as_tablet busctl --user --auto-start=no --timeout=5s call org.gnome.ScreenSaver /org/gnome/ScreenSaver org.gnome.ScreenSaver GetActive) == 'b false' ]] || return 1
  # Native home: test live Phosh and the absence of the extra home process.
  # The framebuffer gate in the host still applies. Legacy images retain their checks.
  if grep -Fq '# TABLETOS_NATIVE_HOME_V2' /usr/bin/tabletos-launcher; then
    if pgrep -u "$uid" -f '(^|[[:space:]])/usr/bin/tabletos-launcher[[:space:]]+--home([[:space:]]|$)' >/dev/null; then
      echo 'Unexpected Aurora autostart in native Phosh baseline'; return 1
    fi
    printf 'Native Phosh home verified: %s DRM connected/enabled; 1280x800; scale 1; QMP frame check required\n' "$output"
  else
    # The existing desktop autostarts its native launcher. Its process alone is
    # not visual proof; the host still requires two usable framebuffer captures.
    pgrep -u "$uid" -f '(^|[[:space:]])/usr/bin/tabletos-launcher([[:space:]]|$)' >/dev/null || { echo "Launcher not running"; return 1; }
    # New 0.6.6 image also requires a successfully mapped modern GTK window.
    [[ -f $runtime/tabletos-modern-ready && $(stat -c %u "$runtime/tabletos-modern-ready") == "$uid" ]] || { echo 'Modern launcher not mapped'; return 1; }
    read -r modern_ver modern_pid modern_theme modern_w modern_h monitor_w monitor_h modern_cols < "$runtime/tabletos-modern-ready" || return 1
    [[ $modern_ver == 0.6.6 && $modern_pid =~ ^[1-9][0-9]*$ && $modern_theme =~ ^(aurora|midnight|light|lite)$ ]] || return 1
    pgrep -u "$uid" -f '(^|[[:space:]])/usr/bin/tabletos-launcher([[:space:]]|$)' | grep -qx "$modern_pid" || return 1
    for n in "$modern_w" "$modern_h" "$monitor_w" "$monitor_h" "$modern_cols"; do [[ $n =~ ^[0-9]{1,5}$ ]] || return 1; done
    [[ $monitor_w == 1280 && $monitor_h == 800 && $modern_cols == 6 ]] || return 1
    (( modern_w >= 1216 && modern_h >= 720 )) || return 1
    printf 'Modern UI %s mapped; theme %s; pid %s; geometry %sx%s on %sx%s; columns %s\n' "$modern_ver" "$modern_theme" "$modern_pid" "$modern_w" "$modern_h" "$monitor_w" "$monitor_h" "$modern_cols"
    printf 'VM output verified: %s DRM connected/enabled; 1280x800; scale 1; launcher running; QMP frame check required\n' "$output"
  fi
}
capture_guest(){
  local pid=$1 display png bytes sum
  display=$(shell_display "$pid") || return 1
  [[ $display =~ ^wayland-[0-9]+$ && -S $runtime/$display ]] || return 1
  echo '=== compositor outputs ==='
  as_tablet env "WAYLAND_DISPLAY=$display" wlr-randr || true
  echo '=== output power protocol (diagnostic only) ==='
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
        echo '=== Tablet Experience diagnostics (VM, physical tests are N/A) ==='
        if command -v tabletos-mode >/dev/null; then
          as_tablet env "WAYLAND_DISPLAY=$(shell_display "$pid")" tabletos-mode || true
        fi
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
  echo '=== VT7 and PAM session diagnostics ==='
  cat /sys/class/tty/tty0/active || true
  stat -c '%U:%G %a %n' "$runtime" "$runtime/bus" "$runtime/dconf" || true
  loginctl list-sessions --no-pager || true
  systemctl show phosh.service -p ActiveState -p SubState -p Result -p ExecMainCode -p ExecMainStatus -p NRestarts -p ExecStartPre -p ExecStartPost -p RestartForceExitStatus || true
  systemctl status "user@$uid.service" "user-runtime-dir@$uid.service" --no-pager -l || true
  journalctl -b -u systemd-logind.service -u "user@$uid.service" -u "user-runtime-dir@$uid.service" -n 100 --no-pager -l || true
  echo '=== display service ==='
  journalctl -b -u phosh.service -n 150 --no-pager -l || true
  echo '=== session and compositor ==='
  journalctl -b _UID="$uid" -n 200 --no-pager -l || true
  systemctl status phosh.service --no-pager -l || true
  echo TABLETOS_GUI_DIAGNOSTICS_END
} > /dev/ttyS0 2>&1
exit 1
