# TabletOS v0.3 - multi-device monorepo

Development preview for Lenovo tablets. Builds run on GitHub Actions, not on the tablet.

| Target | Output | Status |
|---|---|---|
| Miix 300-10IBY (x86-64) | Debian 13/Phosh microSD image with IA32 and x64 EFI, EFI kit and logs | Published only after both QEMU boots pass; physical hardware unverified |
| Tab M10 TB-X505F (ARM64) | Debian 13/Phosh rootfs tarball | Userspace only, NOT bootable or flashable |
| Tab M10 reference kernels | Existing 7.1.3 and 7.2.8 builds | No Lenovo device tree/boot port yet |
| Miix reference kernel | Existing 6.12.120 LTS build | Separate from the SD preview's Debian kernel |
| Shared launcher | Existing GTK .deb and preinstalled launcher | Touch-oriented prototype |

## Build

- **Build TabletOS system v0.3**: select `all`, `miix` or `x505f` in workflow_dispatch. Default-branch changes to system files automatically trigger both images. Native x86-64 and ARM64 runners are used; private repository minute limits may apply.
- **Build TabletOS**: unchanged v0.2 reference kernels and GTK package pipeline.

## Tree

- `devices/lenovo-x505f/`: reference kernel, device port research, ARM64 rootfs limitations.
- `devices/lenovo-miix-300-10iby/`: reference kernel, hardware diagnostics, microSD/EFI generation, Wi-Fi settings.
- `common/tablet-shell/`: GTK launcher package for both architectures.
- `common/system/`: Debian rootfs, Phosh session, web app entries, hardware diagnostics and local first-boot setup.
- `.github/workflows/`: system images and existing reference builds.

## Safety and next steps

Read [the v0.3 preview notes](docs/TABLETOS-v0.3.md) before writing an image. Use a spare microSD, preserve your original card and graphical EFI loader, and never write to internal eMMC. The M10 artifact is not flashable. No physical device testing is implied by QEMU. Camera patches are not applied blindly; use the read-only Miix hardware report. Do not commit proprietary firmware, dumps, keys or private diagnostic output. Kernel source provenance and configuration are included in reference build artifacts; when distributing Linux binaries, comply with GPLv2 corresponding-source requirements.
