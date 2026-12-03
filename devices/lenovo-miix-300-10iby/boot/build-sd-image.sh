#!/usr/bin/env bash
# CI image generator: writes ONLY regular files in a new output directory.
set -Eeuo pipefail
[[ $EUID == 0 ]] || exit 2
root=$(realpath "${1:?rootfs}"); out=${2:?new output directory}
[[ -f $root/etc/os-release && $root != / && ! -e $out ]] || exit 2
mkdir -p "$out"; out=$(realpath "$out")
work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT
for p in dev proc sys run; do ! mountpoint -q "$root/$p" || exit 2; done
mapfile -t kernels < <(find "$root/boot" -maxdepth 1 -type f -name 'vmlinuz-*' -printf '%f\n' | sort -V)
[[ ${#kernels[@]} -gt 0 ]]
k=${kernels[-1]}; v=${k#vmlinuz-}; [[ -f $root/boot/initrd.img-$v ]]
grep -q '^CONFIG_EFI_MIXED=y$' "$root/boot/config-$v"
uuid=$(cat /proc/sys/kernel/random/uuid)
cat > "$root/etc/fstab" <<FSTAB
UUID=$uuid / ext4 defaults,noatime 0 1
FSTAB
# EFI executables are self-contained; rEFInd can chainload the matching bitness.
cat > "$work/grub.cfg" <<GRUB
set timeout=3
set default=0
serial --unit=0 --speed=115200
terminal_output console serial
menuentry 'TabletOS 0.3 (microSD)' {
  search --no-floppy --fs-uuid --set=root $uuid
  linux /boot/$k root=UUID=$uuid rw rootwait console=tty0 console=ttyS0,115200n8
  initrd /boot/initrd.img-$v
}
GRUB
mkdir -p "$out/efi-kit/EFI/BOOT" "$out/efi-kit/EFI/TabletOS"
for pair in 'i386-efi BOOTIA32.EFI' 'x86_64-efi BOOTX64.EFI'; do
  read -r platform filename <<< "$pair"
  grub-mkstandalone -O "$platform" -o "$out/efi-kit/EFI/BOOT/$filename" --modules='part_gpt part_msdos fat ext2 search search_fs_uuid normal linux serial terminal' "boot/grub/grub.cfg=$work/grub.cfg"
  cp "$out/efi-kit/EFI/BOOT/$filename" "$out/efi-kit/EFI/TabletOS/$filename"
done
# Separate root and ESP filesystem files. No loop devices or physical disks are opened.
root_bytes=$(du -sb "$root" | cut -f1)
root_mib=$(( (root_bytes + 1048575) / 1048576 + 1536 )); (( root_mib >= 4096 )) || root_mib=4096
esp_mib=128; root_start=$(( 2048 + esp_mib * 2048 )); total_mib=$(( 1 + esp_mib + root_mib + 1 ))
truncate -s "${esp_mib}M" "$work/esp.fat"
mkfs.vfat -F 32 -n TABLETBOOT "$work/esp.fat"
mcopy -i "$work/esp.fat" -s "$out/efi-kit/EFI" ::/
truncate -s "${root_mib}M" "$work/root.ext4"
mke2fs -q -t ext4 -F -L TABLETOS03 -U "$uuid" -d "$root" "$work/root.ext4"
img="$out/TabletOS-Miix300-v0.3-SD.img"
truncate -s "${total_mib}M" "$img"
sfdisk "$img" <<PARTITIONS
label: gpt
unit: sectors

start=2048, size=$((esp_mib * 2048)), type=U
start=$root_start, size=$((root_mib * 2048)), type=L
PARTITIONS
dd if="$work/esp.fat" of="$img" bs=1M seek=1 conv=notrunc,sparse status=none
dd if="$work/root.ext4" of="$img" bs=1M seek=$((1+esp_mib)) conv=notrunc,sparse status=none
sfdisk --verify "$img"
sfdisk --json "$img" > "$out/partition-layout.json"
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)
cp "$repo/docs/TABLETOS-v0.3.md" "$out/README.md"
cp "$repo/devices/lenovo-miix-300-10iby/system/miix-hardware-report.sh" "$out/miix-hardware-report.sh"
cp "$root/usr/share/tabletos-packages.tsv" "$out/packages.tsv"
cp "$root/boot/config-$v" "$out/kernel-config.txt"
printf '%s\n' "$uuid" > "$out/root-uuid.txt"
cp "$work/grub.cfg" "$out/efi-kit/grub.cfg"
cat > "$out/efi-kit/refind-entry-example.txt" <<REFIND
# Only an example; confirm loader name, firmware bitness and SD visibility first.
# For 32-bit UEFI (use BOOTX64.EFI instead for 64-bit):
menuentry "TabletOS microSD" {
    volume TABLETBOOT
    loader \\EFI\\TabletOS\\BOOTIA32.EFI
}
# Do not replace existing EFI files or edit the internal ESP automatically.
REFIND
