#!/usr/bin/env bash
set -Eeuo pipefail
input=$(realpath "${1:?split test input}"); kit=$(realpath "${2:?internal-efi-kit}"); out=$(realpath -m "${3:?log directory}")
mkdir -p "$out"
work=$(mktemp -d); pid=''
cleanup(){ if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi; rm -rf -- "$work"; }
trap cleanup EXIT
# The native amd64 package may only contain refind_x64.efi. Extract the
# Debian i386 package in a disposable 32-bit container, using signed APT metadata.
# No package installation, maintainer scripts, EFI writes or privileged container.
docker run --rm --platform linux/386 debian:bookworm bash -ec '
  apt-get update >&2
  cd /tmp
  apt-get download refind >&2
  dpkg-deb -x refind_*.deb /tmp/refind-package
  cat /tmp/refind-package/usr/share/refind/refind/refind_ia32.efi
' > "$work/refind_ia32.efi"
[[ -s $work/refind_ia32.efi ]]
python3 - "$work/refind_ia32.efi" <<'PYARCH'
import struct,sys
b=open(sys.argv[1],'rb').read(4096)
assert len(b)==4096 and b[:2]==b'MZ'
off=struct.unpack_from('<I',b,60)[0]
assert b[off:off+6]==b'PE\x00\x00\x4c\x01', 'Expected IA32 rEFInd'
PYARCH
slot=$(cat "$kit/slot.txt")
[[ $slot =~ ^[0-9a-f-]{36}-[A-Za-z0-9.+~_-]{1,100}$ ]]
loader="$kit/EFI/TabletOS/$slot/grubia32.efi"
[[ -s $loader && -s $input/internal.img && -s $input/root-only.ext4 ]]
cp --sparse=always "$input/internal.img" "$work/refind.img"
# This copies only a regular image file; never operates on a block device.
read -r start guid < <(sfdisk --json "$work/refind.img" | python3 -c 'import json,sys; p=json.load(sys.stdin)["partitiontable"]; assert p.get("sectorsize",512)==512; x=p["partitions"][0]; print(x["start"],x["uuid"].lower())')
[[ $start == 2048 && $guid =~ ^[0-9a-f-]{36}$ ]]
alias=R$(printf '%s' "$slot" | sha256sum | cut -c1-7 | tr '[:lower:]' '[:upper:]').EFI
image="$work/refind.img@@$((start*512))"
# rEFInd is the only fallback boot path; GRUB is the explicit menu target.
mcopy -o -i "$image" "$work/refind_ia32.efi" ::/EFI/BOOT/BOOTIA32.EFI
mmd -i "$image" ::/EFI/TOSBOOT
mcopy -o -i "$image" "$loader" "::/EFI/TOSBOOT/$alias"
python3 - "$work/refind.conf" "$slot" "$guid" "$alias" <<'PYCONF'
import pathlib,sys
path,slot,guid,alias=sys.argv[1:]
lines=['timeout 2','scanfor manual','default_selection TabletOS','textonly',
       '# BEGIN TABLETOS-REPAIR '+slot,'menuentry "TabletOS Miix (repair '+alias[:8]+')" {',
       '    volume '+guid,'    loader '+r'\EFI\TOSBOOT'+'\\'+alias,
       '    ostype Linux','}','# END TABLETOS-REPAIR '+slot]
pathlib.Path(path).write_text('\n'.join(lines)+'\n')
PYCONF
cp "$work/refind.conf" "$out/refind-test.conf"
mcopy -o -i "$image" "$work/refind.conf" ::/EFI/BOOT/refind.conf
mcopy -i "$image" "::/EFI/TOSBOOT/$alias" "$work/roundtrip.efi"
cmp "$loader" "$work/roundtrip.efi"
code=/usr/share/OVMF/OVMF32_CODE_4M.fd; vars=/usr/share/OVMF/OVMF32_VARS_4M.fd
[[ -s $code && -s $vars ]]; cp "$vars" "$out/refind-vars.fd"
log="$out/refind-serial.log"; : > "$log"
qemu-system-x86_64 -machine q35,accel=tcg -cpu max -smp 2 -m 2048 -display none -monitor none -net none -no-reboot \
  -drive "if=pflash,format=raw,readonly=on,file=$code" \
  -drive "if=pflash,format=raw,file=$out/refind-vars.fd" \
  -drive "if=none,id=internal,format=raw,file=$work/refind.img,snapshot=on" \
  -device virtio-blk-pci,drive=internal,bootindex=1 \
  -drive "if=none,id=sdroot,format=raw,file=$input/root-only.ext4,snapshot=on" \
  -device virtio-blk-pci,drive=sdroot \
  -serial "file:$log" > "$out/refind-qemu.log" 2>&1 &
pid=$!
for ((i=0;i<180;i++)); do
  if grep -q TABLETOS_BOOT_OK "$log"; then echo 'IA32 rEFInd -> short GRUB alias -> Linux PASS' | tee -a "$out/results.txt"; exit 0; fi
  kill -0 "$pid" 2>/dev/null || break; sleep 3
done
tail -100 "$log"; cat "$out/refind-qemu.log"; echo 'IA32 rEFInd boot FAILED'; exit 1
