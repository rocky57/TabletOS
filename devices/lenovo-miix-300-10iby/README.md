# Lenovo Miix 300-10IBY (x86-64 / Bay Trail)

Experimental Linux 6.12.120 LTS build with reference hardware profile. Configuration requests EFI mixed-mode, i915, common touchscreen/audio/Wi-Fi options, Intel AtomISP, camera sensor support and ZRAM/MGLRU. Kconfig audit reports the actual values; some symbols may be unavailable or have unmet dependencies. Exact camera/touch chips and firmware need hardware diagnostics. No custom camera driver is implemented yet.

Output: bzImage, modules archive, config, audit and checksums. No installer, initramfs, signed EFI or boot test. For a bootable future image, retain a 32-bit EFI loader if firmware requires it, even with a 64-bit OS. Do not overwrite the current Linux/Windows bootloader. Run `bash devices/lenovo-miix-300-10iby/scripts/collect-device-info.sh` on Miix Linux and review the local report.
