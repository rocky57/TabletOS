#!/usr/bin/env bash
# CI only: installs the matching kernel and initramfs into a NEW rootfs directory.
set -Eeuo pipefail
export LC_ALL=C
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(realpath "${1:?CI rootfs}"); payload=$(realpath "${2:?kernel artifact}")
[[ $EUID == 0 && $root != / && -f $root/usr/share/tabletos/image-version && $(cat "$root/usr/share/tabletos/image-version") == 0.6.6 ]]
[[ -d $root/boot && -d $root/lib/modules && -x $root/usr/sbin/update-initramfs ]]
for p in dev proc sys run; do ! mountpoint -q "$root/$p"; done
(cd "$payload"; sha256sum -c SHA256SUMS)
v=$(cat "$payload/kernel-release.txt")
[[ $v == 6.12.120-tabletos-miix-p1 && ! -e $root/boot/vmlinuz-$v && ! -e $root/lib/modules/$v ]]
work=$(mktemp -d)
cleanup(){
  for p in run sys proc dev; do if mountpoint -q "$root/$p"; then umount -R "$root/$p" || true; fi; done
  rm -rf -- "$work"
}
trap cleanup EXIT
# Archive produced in our preceding CI job. Never extract into / or onto a disk device.
zstd -dc "$payload/kernel.tar.zst" | tar -xf - -C "$work" --no-same-owner
[[ -s $work/boot/vmlinuz-$v && -s $work/boot/System.map-$v && -s $work/boot/config-$v && -d $work/lib/modules/$v ]]
python3 "$here/audit-config.py" "$here/kernel.config" "$work/boot/config-$v"
for f in vmlinuz System.map config; do install -m644 "$work/boot/$f-$v" "$root/boot/$f-$v"; done
cp -a "$work/lib/modules/$v" "$root/lib/modules/"
depmod -b "$root" "$v"
# Force early loading of root-disk and PWM drivers when modular. Preserve the stock initrd.
for m in mmc_core mmc_block sdhci sdhci_acpi sdhci_pci ext4 virtio_pci virtio_blk ahci sd_mod pwm_lpss_platform; do
  if find "$root/lib/modules/$v" -type f \( -name "$m.ko*" -o -name "${m//_/-}.ko*" \) -print -quit | grep -q .; then
    grep -qxF "$m" "$root/etc/initramfs-tools/modules" || echo "$m" >> "$root/etc/initramfs-tools/modules"
  fi
done
mount --rbind /dev "$root/dev"; mount --make-rslave "$root/dev"
mount -t proc proc "$root/proc"
mount --rbind /sys "$root/sys"; mount --make-rslave "$root/sys"
mount -t tmpfs tmpfs "$root/run"
chroot "$root" /usr/sbin/update-initramfs -c -k "$v"
[[ -s $root/boot/initrd.img-$v ]]
# Ensure actual initramfs and module ABI belong to the same kernel.
lsinitramfs "$root/boot/initrd.img-$v" > "$work/initrd-files.txt"
for m in mmc_core mmc_block sdhci sdhci_acpi sdhci_pci ext4 virtio_blk pwm_lpss_platform; do
  grep -Eq "(^|/)($m|${m//_/-})\\.ko(\\.(xz|zst|gz))?$" "$work/initrd-files.txt" || { echo "Missing initramfs module $m" >&2; exit 1; }
done
grep -Fq "lib/modules/$v/" "$work/initrd-files.txt"
printf '%s\n' "$v" > "$root/usr/share/tabletos/miix-performance-kernel"
# The four existing QEMU checks only succeed if the intended kernel actually booted.
mkdir -p "$root/etc/systemd/system/tabletos-boot-marker.service.d"
cat > "$root/etc/systemd/system/tabletos-boot-marker.service.d/10-miix-performance.conf" <<'UNIT'
[Service]
ExecStart=
ExecStart=/bin/sh -c 'test "$(uname -r)" = "$(cat /usr/share/tabletos/miix-performance-kernel)" && test -r /proc/pressure/memory && test -r /sys/kernel/mm/lru_gen/enabled && echo TABLETOS_BOOT_OK > /dev/ttyS0'
UNIT
install -D -m755 "$here/kernel-report.sh" "$root/usr/local/bin/tabletos-miix-kernel-report"
cleanup; trap - EXIT
for p in dev proc sys run; do ! mountpoint -q "$root/$p"; done
bash "$here/install-userspace.sh" "$root"
