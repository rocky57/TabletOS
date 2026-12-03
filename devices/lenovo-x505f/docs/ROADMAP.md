# Roadmap

- v0.1: reference ARM64 build, source provenance, binary format checks and static VPU/GPU audit. No device boot.
- v0.2: collect local Lenovo board data and stock boot backup, inspect boot header, derive and review Lenovo-specific Device Tree and boot chain. Verify partition layout and recovery path before any device test.
- v0.3: minimal native Linux initramfs with USB diagnostics; temporary boot only if supported by the actual Lenovo bootloader. No automatic flash scripts.
- v0.4: native root filesystem (postmarketOS/Alpine or Debian), preferably on microSD if supported. Validate display, touch, GPU, Wi-Fi, thermals, charging and suspend.
- v0.5: investigate VPU probe, firmware loading, /dev/video* and V4L2; test H.264 playback through FFmpeg/GStreamer and actual browser decode, measure frame drops and power. Config symbols alone do not prove this works.
- Separate Android track: assess current Android 13 vendor HAL, binder, graphics/audio/codec stack and kernel ABI. Mainline is not a drop-in replacement. A full LineageOS port may need separate system/vendor images and larger build infrastructure.

Do not use the installed Android /data partition as a test filesystem or format anything in this initial stage.
