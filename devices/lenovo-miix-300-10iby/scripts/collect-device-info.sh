#!/usr/bin/env bash
# Read-only; review output before sharing. Run on Miix Linux, not Android.
set -u
out=${1:-device-info-local/miix.txt}
mkdir -p "$(dirname -- "$out")"
{
  uname -a
  for path in /sys/class/dmi/id/product_name /sys/class/dmi/id/board_name /sys/firmware/efi/fw_platform_size; do
    if [[ -r "$path" ]]; then printf '%s: ' "$path"; cat "$path"; fi
  done
  command -v lspci >/dev/null && lspci -nnk
  command -v lsusb >/dev/null && lsusb
  ls /sys/bus/acpi/devices/ 2>/dev/null
  ls -l /dev/video* /dev/media* 2>/dev/null
  command -v v4l2-ctl >/dev/null && v4l2-ctl --list-devices
  command -v glxinfo >/dev/null && glxinfo -B
  command -v vainfo >/dev/null && vainfo
  dmesg 2>/dev/null | grep -Ei 'atomisp|camera|ov5648|hm2056|shisp|i915|silead|goodix' || true
} > "$out" 2>&1
printf 'Saved %s locally; inspect before sharing.\n' "$out"
