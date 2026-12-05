#!/usr/bin/env bash
# This library is sourced by the session and probe. No changes on import.
is_tabletos_lab() {
  systemd-detect-virt --vm --quiet &&
    [[ -r /sys/class/dmi/id/product_name ]] &&
    [[ $(cat /sys/class/dmi/id/product_name) == 'TabletOS Virtual Lab' ]]
}
configure_lab_idle() {
  gsettings set org.gnome.desktop.session idle-delay 0 || return 1
  gsettings set org.gnome.desktop.screensaver lock-enabled false || return 1
  for attempt in 1 2 3; do
    if [[ $(gsettings get org.gnome.desktop.session idle-delay) == 'uint32 0' &&
          $(gsettings get org.gnome.desktop.screensaver lock-enabled) == false ]]; then
      return 0
    fi
    sleep 1
  done
  return 1
}

# wlopm can report off or failed even while the VM has a valid scanout
# (observed in run 47493067289). The power protocol is diagnostic only.
# Require the actual configured output and the matching DRM connector instead.
lab_output_ready() {
  local output=$1
  [[ $output =~ ^Virtual-[0-9]+$ ]] || return 1
  awk -v output="$output" '
    /^[^[:space:]]/ { selected = ($1 == output); if (selected) count++ }
    selected && /^[[:space:]]+Enabled:[[:space:]]+yes[[:space:]]*$/ { enabled=1 }
    selected && /^[[:space:]]+1280x800[[:space:]]+px,.*\([^)]*current[^)]*\)/ { mode=1 }
    selected && /^[[:space:]]+Scale:[[:space:]]+1(\.0+)?[[:space:]]*$/ { scale=1 }
    selected && /^[[:space:]]+Transform:[[:space:]]+normal[[:space:]]*$/ { transform=1 }
    END { exit !(count == 1 && enabled && mode && scale && transform) }
  '
}
lab_drm_enabled() {
  local output=$1 sys=${2:-/sys/class/drm} status found=0
  [[ $output =~ ^Virtual-[0-9]+$ ]] || return 1
  for status in "$sys"/card*-"$output"/status; do
    [[ -r $status && -r ${status%/status}/enabled ]] || continue
    [[ $(cat "$status") == connected && $(cat "${status%/status}/enabled") == enabled ]] || continue
    found=$((found+1))
  done
  [[ $found == 1 ]]
}
