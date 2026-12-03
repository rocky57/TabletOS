#!/usr/bin/env bash
set -Eeuo pipefail
image=$(realpath "${1:?SD image}"); out=${2:?logs directory}; mkdir -p "$out"
[[ -f $image ]]
# Actual image boot, not direct -kernel. QEMU emulates a disk; physical SD/ACPI untested.
for prefix in OVMF32 OVMF; do
  code="/usr/share/OVMF/${prefix}_CODE_4M.fd"; vars="/usr/share/OVMF/${prefix}_VARS_4M.fd"
  [[ -s $code && -s $vars ]] || { echo "Missing $prefix firmware"; exit 1; }
  cp "$vars" "$out/$prefix-vars.fd"
  log="$out/$prefix-serial.log"; : > "$log"
  qemu-system-x86_64 -machine q35,accel=tcg -cpu max -smp 2 -m 2048 -display none -monitor none -net none -no-reboot \
    -drive "if=pflash,format=raw,readonly=on,file=$code" \
    -drive "if=pflash,format=raw,file=$out/$prefix-vars.fd" \
    -drive "if=virtio,format=raw,file=$image,snapshot=on" -serial "file:$log" > "$out/$prefix-qemu.log" 2>&1 &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
  ok=0
  for ((i=0;i<180;i++)); do
    if grep -q TABLETOS_BOOT_OK "$log"; then ok=1; break; fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 3
  done
  kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; trap - EXIT
  [[ $ok == 1 ]] || { tail -100 "$log"; cat "$out/$prefix-qemu.log"; echo "$prefix boot FAILED"; exit 1; }
  echo "$prefix boot PASS" | tee -a "$out/results.txt"
done
