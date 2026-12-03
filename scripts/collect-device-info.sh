#!/usr/bin/env bash
# Read-only ADB diagnostics. No root, reboot, writes to tablet or flashing.
set -euo pipefail
command -v adb >/dev/null || { echo 'Install Android platform-tools (adb) first.' >&2; exit 1; }
adb get-state >/dev/null
OUT=${1:-device-info-local}
mkdir -p "$OUT"
{
  adb shell uname -a
  for prop in ro.product.model ro.product.device ro.board.platform ro.boot.hardware ro.product.cpu.abilist ro.build.version.release ro.build.version.sdk ro.boot.slot_suffix ro.boot.verifiedbootstate; do
    printf '%s=' "$prop"
    adb shell getprop "$prop" | tr -d '\r'
  done
  adb shell cat /proc/meminfo
  adb shell cat /proc/swaps
} > "$OUT/summary.txt"
adb shell 'ls -l /dev/block/by-name' > "$OUT/partitions.txt" 2>&1 || true
adb shell 'for x in /proc/device-tree/model /proc/device-tree/compatible; do if test -r "$x"; then echo "$x"; tr "\000" "\n" < "$x"; fi; done' > "$OUT/dt-identification.txt" 2>&1 || true
if adb exec-out 'cat /proc/config.gz 2>/dev/null' > "$OUT/kernel.config.gz" && gzip -t "$OUT/kernel.config.gz" 2>/dev/null; then
  echo 'Read running kernel config.'
else
  rm -f "$OUT/kernel.config.gz"
  echo 'Running kernel config unavailable; not required for reference CI.'
fi
printf 'Saved locally to %s. Review before sharing. Do not upload raw firmware or partition images to a public repo.\n' "$OUT"
