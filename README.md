# TabletOS v0.2 - multi-device monorepo

Experimental project for Lenovo tablets. Builds run on GitHub Actions, not on the tablet.

| Target | Output | Status |
|---|---|---|
| Tab M10 TB-X505F (ARM64) | Two reference kernels (7.1.3, 7.2.8), DTBs and audit | Not flashable; no Lenovo port yet |
| Miix 300-10IBY (x86-64) | Linux 6.12.120 LTS reference kernel, modules and hardware config audit | Not a bootable installer; hardware unverified |
| Shared launcher | Architecture-independent GTK .deb | Prototype for existing Debian/Ubuntu desktop |

## Build

Actions -> **Build TabletOS** -> Run workflow -> all / x505f / miix / shell. Pushes to the default branch touching device or common code trigger the matching jobs. Workflow and test changes trigger all jobs. The old ARM64 workflow remains manually runnable and is reused by the new workflow. Modules are optional for ARM64; Miix always builds modules.

## Tree

- `devices/lenovo-x505f/`: original reference sources, diagnostics and roadmap, preserved from v0.1.
- `devices/lenovo-miix-300-10iby/`: x86 reference profile, build and diagnostics.
- `common/tablet-shell/`: GTK launcher package for both architectures.
- `common/optimization/`: shared performance roadmap.
- `.github/workflows/`: main dispatcher and reusable original ARM build.

## Safety and next steps

No flashing, partition modification, EFI installation or complete system image. Reference binaries do not establish that the camera, VPU, graphics, touch or suspend work on either tablet. See the device documentation for hardware diagnostics. Do not commit proprietary firmware, dumps, keys or private diagnostic output. Kernel source provenance and configuration are included in build artifacts; when distributing Linux binaries, comply with GPLv2 corresponding-source requirements.

Next: test launcher on existing Miix Linux, confirm exact hardware and EFI mode, produce a bootable live image, port Lenovo X505F device tree and boot chain, and test performance/video/cameras on hardware.
