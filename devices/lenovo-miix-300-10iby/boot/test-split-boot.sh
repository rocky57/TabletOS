#!/usr/bin/env bash
# Real boot through the same IA32 standalone GRUB used in the installer.
# Uses an emulated internal ESP plus a distinct ext4 disk, not physical hardware.
set -Eeuo pipefail
input=$(realpath "${1:?test image directory}"); out=${2:?log dir}; mkdir -p "$out"
code=/usr/share/OVMF/OVMF32_CODE_4M.fd; vars=/usr/share/OVMF/OVMF32_VARS_4M.fd
[[ -s $code && -s $vars && -s $input/internal.img && -s $input/root-only.ext4 ]]
cp "$vars" "$out/split-vars.fd"
log="$out/split-serial.log"; : > "$log"
qemu-system-x86_64 -machine q35,accel=tcg -cpu max -smp 2 -m 2048 -display none -monitor none -net none -no-reboot \
  -drive "if=pflash,format=raw,readonly=on,file=$code" \
  -drive "if=pflash,format=raw,file=$out/split-vars.fd" \
  -drive "if=none,id=internal,format=raw,file=$input/internal.img,snapshot=on" \
  -device virtio-blk-pci,drive=internal,bootindex=1 \
  -drive "if=none,id=sdroot,format=raw,file=$input/root-only.ext4,snapshot=on" \
  -device virtio-blk-pci,drive=sdroot \
  -serial "file:$log" > "$out/split-qemu.log" 2>&1 &
pid=$!; trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
for ((i=0;i<180;i++)); do
  if grep -q TABLETOS_BOOT_OK "$log"; then echo 'IA32 split boot PASS' | tee -a "$out/results.txt"; exit 0; fi
  kill -0 "$pid" 2>/dev/null || break
  sleep 3
done
tail -100 "$log"; cat "$out/split-qemu.log"; echo 'IA32 split boot FAILED'; exit 1
