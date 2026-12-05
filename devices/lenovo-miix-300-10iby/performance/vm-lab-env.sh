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
