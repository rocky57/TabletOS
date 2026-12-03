# TabletOS v0.4: Miix split boot via existing rEFInd IA32

Development preview. Based on Debian 13 stable with packaged amd64 kernel, Phosh,
Squeekboard, Chromium/Firefox web shortcuts, MPV, ZRAM and the v0.3 Miix Wi-Fi
settings. The existing v0.2 reference kernels and ARM64 rootfs-only build remain.
No device-specific camera patch, camera/VPU validation or X505F boot image yet.

## Observed Miix 300-10IBY topology

- 32-bit UEFI, 64-bit CPU, 2 GB RAM; Windows and a 260 MiB ESP on internal eMMC.
- Existing rEFInd: `/boot/efi/EFI/refind/refind_ia32.efi`, configuration `refind.conf`.
- Ubuntu boots from a kernel and initramfs on that ESP; root filesystem is ext4
  on microSD. About 139 MiB ESP free at the time of diagnostics.
- Actual device names can change. Never hard-code `/dev/mmcblk1` or `mmcblk2`.
- No new NVRAM entry, no replacement of rEFInd, no repartitioning eMMC.

## Installation (first successful v0.4 CI build only)

Download `TabletOS-Miix300-v0.4-SD-QEMU-TESTED` from the exact successful Actions run.
Extract its archive, verify `sha256sum -c SHA256SUMS`, decompress the image with
`unzstd TabletOS-Miix300-v0.4-SD.img.zst` (or use an image writer with zstd support).
Write the image to a SPARE microSD using a trusted image writer. Verify target disk
size and identity before writing: this erases the selected card. Do not write to the
internal eMMC or the current Ubuntu card. 16 GB or larger recommended.

Boot the existing Ubuntu with its original microSD. Connect the new, written card
through a USB reader. `lsblk -e 7` lists devices; identify the new ext4 partition
(typically `/dev/sda2`, but verify). Unmount the new card's partitions if automounted.
The script does not write the new card, format devices, or change Windows/Ubuntu.
It mounts the selected ext4 partition read-only (`ro,noload`), checks its v0.4 marker,
UUID, matching kernel/initramfs/modules, module contents and boot kit hashes. The
first invocation is only a preview:

```bash
sudo bash Install-TabletOS-Miix.sh /dev/sdX2
sudo bash Install-TabletOS-Miix.sh /dev/sdX2 --apply
```

Replace `/dev/sdX2` with the actual new card's ext4 partition. Only the second
command, after entering `INSTALL`, writes to the internal ESP. It copies into a new
versioned `/EFI/TabletOS/` subdirectory and appends a manual rEFInd stanza. It uses
an independent IA32 GRUB with an embedded configuration, which loads both kernel
and initramfs from the internal ESP. Linux discovers the SD root by UUID. This avoids
requiring the UEFI firmware or GRUB to access the SD before Linux starts. The copy
of GRUB is not a replacement bootloader. The default GRUB menu uses the known
Bay Trail compatibility arguments; a second entry uses standard kernel parameters.
The compatibility options can reduce power efficiency, so compare on hardware.
Secure Boot signing is not provided. If enabled, the script refuses to install.

If space is insufficient, it refuses rather than delete an existing boot entry.
It keeps a timestamped backup of `refind.conf` in the same directory; keep a copy
of the entire ESP on external storage before installing. The previous working
Ubuntu and Windows files are untouched. For recovery, select the previous entry
and insert the original card, or restore the saved `refind.conf` on the ESP; do not
remove any Microsoft/Ubuntu/refind files. A published but unreferenced TabletOS
slot may be left after a failed copy/config change; it is not automatically deleted.

Shut down, replace the original microSD with the new one, select TabletOS in rEFInd.
The original Ubuntu entry will still require the original card. If the loader does
not show the entry, inspect `scanfor`/include settings and press Esc to rescan.
First boot local account setup is unchanged from v0.3: Ctrl+Alt+F2 on the keyboard,
set the password, then Ctrl+Alt+F7. No default password or SSH server.

## Kernel updates on installed TabletOS

The initial versioned boot slot is immutable. After a kernel package update, keep the
old kernel and its matching modules on the card until the new one has booted:

```bash
sudo apt update
sudo apt upgrade
sudo tabletos-sync-boot --running
sudo tabletos-sync-boot --running --apply
```

The sync command builds the matching standalone IA32 GRUB locally using packaged
GRUB tools and creates a new slot; the old entry remains. It tries to find a single
internal eMMC EFI partition if `/boot/efi` is unmounted. If ambiguous, use
`--esp-device /dev/<verified-internal-ESP-partition>`. Never assume partition names.
If space runs out, stop and inspect the old TabletOS slots; the tool does not delete
anything automatically. Full transactional OTA/update-center and automated cleanup
are not implemented. Do not run autoremove until the new boot has been tested.

## CI and limitations

The workflow requires both original IA32/x64 standalone SD boots and a third IA32
split-boot test using a separate emulated internal ESP and ext4 root disk. The split
boot test launches the same standalone GRUB binary used by the installer, not rEFInd
itself. QEMU validates EFI and root discovery, not Miix SD/ACPI, GPU, camera, Wi-Fi,
suspend or the actual rEFInd configuration. Real device testing is still needed.
QEMU results are not available until the workflow has run. The separate ARM64
userspace tarball remains NOT bootable/flashable. Never use ARM64 reference kernels
as Lenovo boot images. Camera patches are not yet integrated; see v0.3 notes and
`sudo tabletos-miix-hardware-report` for diagnosis. See Debian package manifests
for binary provenance; comply with corresponding-source obligations if distributing.
