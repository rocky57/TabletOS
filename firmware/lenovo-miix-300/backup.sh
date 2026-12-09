#!/usr/bin/env bash
# Read-only backup. No firmware writes, no unlock flags, no forced probing.
set -Eeuo pipefail
export LC_ALL=C
[[ $EUID == 0 ]] || { echo 'Run on the actual Miix using sudo bash.' >&2; exit 1; }
[[ $# == 1 || ( $# == 2 && $2 == --read-spi ) ]] || { echo 'Usage: backup.sh NEW_BACKUP_DIR [--read-spi]' >&2; exit 2; }
[[ $(cat /sys/class/dmi/id/bios_version) == DACN25WW ]] || { echo 'Wrong BIOS version.' >&2; exit 1; }
[[ $(cat /sys/class/dmi/id/product_name) == 80NR ]] || { echo 'Wrong model; expected 80NR.' >&2; exit 1; }
[[ $(cat /sys/firmware/efi/fw_platform_size) == 32 ]] || { echo 'Expected IA32 UEFI.' >&2; exit 1; }
[[ $(findmnt -nro FSTYPE --mountpoint /sys/firmware/efi/efivars) == efivarfs ]] || { echo 'efivarfs unavailable.' >&2; exit 1; }
out=$1
[[ ! -e $out ]] || { echo 'Backup dir must be new.' >&2; exit 1; }
umask 077; mkdir -m 700 -- "$out"
setup=/sys/firmware/efi/efivars/Setup-a04a27f4-df00-4d42-b552-39511302113d
dd if="$setup" of="$out/setup.bin" bs=4096 status=none
python3 - "$out/setup.bin" <<'PY'
import sys
from pathlib import Path
b=Path(sys.argv[1]).read_bytes()
assert len(b)==704 and b[:4]==b'\x07\0\0\0', 'Unexpected Setup format'
print('Setup read OK, 704 bytes. This is NOT a full SPI backup.')
PY
for name in bios_version bios_date sys_vendor product_name product_version; do cat "/sys/class/dmi/id/$name" >> "$out/device.txt"; done
if command -v efibootmgr >/dev/null; then efibootmgr -v > "$out/efibootmgr.txt" || true; fi
if command -v lspci >/dev/null; then lspci -nn > "$out/pci.txt" || true; fi
if command -v lsblk >/dev/null; then lsblk -o NAME,SIZE,TYPE,FSTYPE,PARTTYPE,PARTUUID > "$out/disks.txt" || true; fi
if [[ $# == 2 ]]; then
  command -v flashrom >/dev/null || { echo 'flashrom missing; Setup backup retained.' >&2; exit 1; }
  echo 'Explicit read-only SPI attempt. If flashrom refuses laptop access, STOP; do not force it.'
  for n in 1 2; do
    if ! flashrom -p internal -r "$out/spi-read-$n.bin" 2>&1 | tee "$out/flashrom-$n.log"; then
      echo 'STOP: SPI read failed. Do not use force options. External programmer may be required.' >&2; exit 1
    fi
  done
  [[ -s $out/spi-read-1.bin && -s $out/spi-read-2.bin ]] && cmp -s "$out/spi-read-1.bin" "$out/spi-read-2.bin" || { echo 'STOP: SPI reads differ or are empty.' >&2; exit 1; }
  echo 'Two SPI reads match. This alone does not establish a complete, recoverable SPI image.'
fi
(cd "$out"; sha256sum ./*.bin > SHA256SUMS; sha256sum -c SHA256SUMS)
if [[ ${SUDO_UID:-} =~ ^[0-9]+$ && ${SUDO_GID:-} =~ ^[0-9]+$ ]]; then chown -R "$SUDO_UID:$SUDO_GID" "$out"; fi
echo 'Backup saved. Keep a second copy off the tablet. Do not publish device-specific SPI/NVRAM dumps.'
