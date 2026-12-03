# TabletOS v0.3: microSD-first development preview

The existing Miix boots Linux from SD through a graphical EFI manager installed on a small internal partition. Its exact identity (probably rEFInd) is not confirmed. Preserve the existing loader and Windows. Do not overwrite the current Linux card: use a spare card (8 GB or larger) and verify its device/size before writing. The CI image uses GPT with a FAT32 ESP and ext4 root, with both IA32 and x64 standalone GRUB EFI binaries. It uses Debian's packaged kernel/initramfs, not the experimental kernel built by v0.2. Secure Boot compatibility is not provided. The image is a local development preview, local autologin tablet account with password locked initially, root locked, no SSH server. On a physical keyboard press Ctrl+Alt+F2, choose your own password in the first-boot setup, then Ctrl+Alt+F7 to return to Phosh. The tablet user can then use sudo with that password. No default password or passwordless sudo. If this console setup fails, configure the password offline using the working Linux before testing. Don't use it as a production device or store confidential data yet.

QEMU tests real EFI boot with both firmware bitnesses, but its virtio disk is not the physical Miix SD controller. Success does not verify graphics, Wi-Fi, sound, touch, cameras or card visibility in the existing loader. If rEFInd cannot see the card, we need to inspect the existing boot path and potentially keep the kernel/initramfs on the already working EFI-accessible partition. Don't install or modify EFI automatically. Collect the following from the currently working Ubuntu (read-only):

```sh
cat /sys/firmware/efi/fw_platform_size
lsblk -o NAME,SIZE,FSTYPE,LABEL,PARTLABEL,MOUNTPOINTS
findmnt /boot/efi
findmnt /
sudo efibootmgr -v
sudo find /boot/efi/EFI -maxdepth 3 -type f -iname '*.efi'
cat /proc/cmdline
```

If the EFI mount is elsewhere, inspect the actual mount. An example rEFInd entry ships with the build; do not blindly copy it. Firmware must expose the SD disk to GRUB; if it does not, preserve the current loading method and adapt only after diagnostics.

The common rootfs uses Debian 13, Phosh/Phoc, Squeekboard, Chromium app shortcuts, Firefox ESR for Netflix (DRM availability and playback not guaranteed), MPV, ZRAM and a simple GTK launcher. No Widevine binary is redistributed. GPU/VPU/AtomISP support remains device-test work. The ARM64 artifact is just a userspace tarball; never flash it or the reference kernels. No complete X505F boot image exists yet. The workflow retains v0.2 kernel builds. This SD-oriented release deliberately does not produce an installer ISO.

## Miix reliability: camera and Wi-Fi
The SD preview installs Debian's stock kernel, not the v0.2 reference kernel. The RTL8723BS disconnect deadlock fix was tested on the Miix 300-10IBY and backported in 2021 (https://lkml.iu.edu/hypermail/linux/kernel/2111.1/02551.html); do not blindly reapply an old patch to 6.12. Confirm the SDIO ID on the actual device. The Miix-only NetworkManager configuration defaults to disabled Wi-Fi power saving (`wifi.powersave=2`); existing profiles can override it. This is a conservative experiment, not a proven fix, and may increase battery drain. Do not weaken WPA or delete credentials. Firmware Realtek and Broadcom packages are installed.
The service manual lists HM2056 and OV5648 cameras (https://manualzz.com/doc/53747656/lenovo-ideapad-miix-300-10iby-maintenance-manual). The 2017 OV5648 AtomISP patch targeted Miix 310 and the author could not validate the camera (https://lkml.iu.edu/1710.0/01132.html). Modern OV5648 sensor code is not proof of a functioning ACPI/AtomISP pipeline. No camera-specific patch applied, no proprietary camera firmware bundled beyond packaged Debian firmware. Use `sudo tabletos-miix-hardware-report` to identify firmware, sensor IDs, module aliases, media graph and Wi-Fi logs. Inspect report locally before sharing; it can contain network names and MACs. Test repeated reconnect, router restart, suspend/resume and both cameras on real hardware.

The ARM64 rootfs is built on a native GitHub ARM64 runner. Both rootfs builds use the Debian 13 container archive keyring, with signature checks left enabled. The x86 preview uses a fixed-size SD image, not an installer; do not write it to the internal eMMC.
