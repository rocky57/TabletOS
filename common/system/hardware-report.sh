#!/bin/sh
# Read-only diagnostic. Run as user; run as root only if full kernel logs are needed.
set -u
section() { printf '\n--- %s ---\n' "$1"; }
section kernel; uname -a; cat /proc/cmdline
section memory; free -m; cat /proc/swaps
section display; ls -l /dev/dri/ 2>/dev/null || true; glxinfo -B 2>&1 || true
section video; vainfo 2>&1 || true
section camera; v4l2-ctl --list-devices 2>&1 || true; ls /dev/video* /dev/media* 2>/dev/null || true
section touch; libinput list-devices 2>&1 || true
section power; ls /sys/class/power_supply 2>/dev/null || true
section storage; lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINTS
# AURORA_0615_WIFI_READBACK
section rtl8723bs
for k in rtw_ips_mode rtw_power_mgnt; do
  p="/sys/module/r8723bs/parameters/$k"
  printf '%s: ' "$k"
  if [ -r "$p" ]; then cat "$p"; else printf 'unavailable\n'; fi
done
section efi; cat /sys/firmware/efi/fw_platform_size 2>/dev/null || true
section camera-sensors; ls /sys/bus/acpi/devices/ 2>/dev/null | grep -Ei '2056|5648|2680|ISP' || true
section firmware; dmesg 2>&1 | grep -Ei 'atomisp|ov5648|hm2056|shisp|firmware|venus|freedreno' | tail -100 || true
