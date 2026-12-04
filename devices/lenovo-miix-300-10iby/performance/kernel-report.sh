#!/usr/bin/env bash
# Read-only diagnostic on the tablet. No root required for basic metrics.
set -u
printf 'Kernel: '; uname -r
for f in /sys/class/dmi/id/product_name /sys/class/dmi/id/product_version /sys/firmware/efi/fw_platform_size /proc/pressure/memory /proc/pressure/io /sys/kernel/mm/lru_gen/enabled /sys/block/zram0/comp_algorithm /sys/block/zram0/mm_stat /sys/block/mmcblk*/queue/scheduler /sys/devices/system/cpu/cpufreq/policy*/scaling_governor /sys/class/thermal/thermal_zone*/temp; do
  if [[ -r $f ]]; then printf '\n%s\n' "$f"; cat "$f"; fi
done
free -m; cat /proc/swaps
command -v lspci >/dev/null && lspci -nnk || true
command -v lsmod >/dev/null && lsmod || true
