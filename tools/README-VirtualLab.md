# TabletOS Virtual Test Lab

Host-side developer tool for the Miix SD image. It runs on Windows and Linux with
Python 3.9+, `qemu-system-x86_64`, `qemu-img`, a matching **IA32** OVMF firmware,
and `zstd` for compressed images. On a non-x86 host, QEMU must support x86-64
TCG emulation. No administrator/root privileges, physical disk writes, EFI
changes, or network access from the guest. The raw image is the read-only
backing file of a disposable QCOW2 overlay. The original VARS file is copied.
Temporary files are removed on normal termination or Ctrl+C; a forced kill can
leave temporary files. Ensure free disk space for the raw image plus the overlay,
compressed image, and any joined ZIP. TCG needs no hardware virtualization but
is slower; this is a boot/smoke test, not a physical performance benchmark.

## Quick start (Windows CMD or PowerShell, from repository root)

Install Python 3.9+ and QEMU from https://www.qemu.org/download/ if missing.
Then simply run:

```powershell
python tools/TabletOS-VirtualLab.py --seconds 600
```

Without an image argument, the lab enumerates the public `rocky57/TabletOS`
GitHub releases (including prereleases), selects the newest published Miix image
by version/run/attempt (Performance by default), downloads the index and all named ZIP parts, and verifies
SHA-256 before use. Installer-only releases and drafts are excluded. It will
fail rather than silently fall back to an older release if the selected release
is incomplete or invalid. No token is required under normal API limits. Optional
`GH_TOKEN` or `GITHUB_TOKEN` is used only for GitHub API metadata, never asset
requests or redirects. A local package with installed dependencies needs no
GitHub requests. The default is Performance; use `--channel latest` for all compatible channels. `--channel standard` selects the non-performance build
track (which may also be a prerelease). `--release TAG` pins one exact release.

QEMU is detected in PATH and common Windows installation directories; use
`--qemu-dir "C:\Program Files\qemu"` for a custom location. QEMU itself must be
installed separately. The lab finds installed IA32 OVMF (including the QEMU
`edk2-i386-code.fd` / `edk2-i386-vars.fd` pair), or downloads the matching IA32
pair from the official QEMU v10.1.0 source, verifies its Git blob identifiers and
expands it in the disposable work directory. On Windows x64 it can also fetch
portable zstd from the official Meta zstd release if not already available,
requiring an API SHA-256 digest. If unavailable, install zstd manually. It does
not install software system-wide or elevate privileges.

```powershell
python tools/TabletOS-VirtualLab.py --channel performance --work-dir D:\TabletOS-VM --seconds 600
```

The lab checks writable fixed disks on Windows plus the home/current/temp
locations (also used on Linux). It chooses the candidate with most free space
that meets an initial estimate and rechecks space before extraction using the
actual raw image manifest. Use `--work-dir PATH` to override. Verified download
parts stay under `downloads/<release-id>/` in the selected storage, so complete
parts can be reused and corrupt parts are downloaded again. The cache is not
automatically pruned; remove old cache directories manually when not running the
lab. The assembled verified ZIP is cached for automatic downloads; temporary merged ZIPs, extracted raw images and overlays are removed normally.
A forced kill can leave temporary/partial files. Large images may need more
space than the initial estimate, and guest writes can grow the overlay.

Local images remain supported:

```powershell
python tools/TabletOS-VirtualLab.py "D:\Pobrane\TabletOS-Miix-download.json" --seconds 600
```

All parts must be alongside the local index. Use `--offline` to disable network
access with a local image, installed firmware and installed zstd. The local
input can also be the joined ZIP, raw `.img` or `.img.zst`. The release ZIP
contains the SD disk image and a separate `internal-efi-kit/.../initrd.img`
boot file. Virtual Lab ignores the boot kit, selects the one SD payload
listed in `WINDOWS-INSTALLER.json`, and verifies its compressed and raw
SHA-256 hashes when the manifest supplies them. The selected filename and
ignored boot files appear in `report.json`. Multiple real disk images are
rejected instead of guessed. Explicit firmware
paths remain supported. A split CODE and VARS pair must match and be IA32.

## Linux (Debian/Ubuntu)

```bash
sudo apt-get update
sudo apt-get install python3 qemu-system-x86 qemu-utils ovmf-ia32 zstd
python3 tools/TabletOS-VirtualLab.py --channel performance --seconds 600
```

Package names and firmware paths depend on the distribution. Host Linux KVM is
optional (`--accel kvm` on x86-64 with KVM permissions); TCG is the cross-platform
default. Use `--headless` on a server. Linux zstd must already be installed.

## Results

The VM has 2 GiB RAM, 4 vCPUs, a standard VGA display and a USB tablet pointer.
Default maximum runtime is 540 seconds (excluding image extraction). Set
`--seconds 900` for more manual interaction, or `--after-boot 45 --headless`
for an automated capture that stops within the total time limit. By default,
results go to a fresh `tabletos-vm-results/run-*` directory. `--output PATH`
selects a new or empty directory. Existing results are never reused.

- `screen.png` / `screen.ppm`: last actual QEMU framebuffer capture.
- `boot-marker.png` / `boot-marker.ppm`: capture when boot marker is detected,
  if QMP capture succeeds.
- `serial.log`, `qemu.log`: real boot and emulator logs, when available.
- `report.json`: expected and observed kernel/boot-marker status, screenshot
  status, result, QEMU command and any error.

For a downloaded image, the expected exact kernel version is read from the
verified boot-slot manifest. Local raw or legacy images without this manifest
retain the 0.6.1 default `6.12.120-tabletos-miix-p1`, or use `--expect`.
`PASS` requires the exact kernel, the existing `TABLETOS_BOOT_OK` marker and a
successful post-marker framebuffer capture. The guest marker also checks
performance-engine metrics via the existing image service. `INCONCLUSIVE`
(exit 2) or `ERROR` (exit 2) are not passes. To test a different version use
`--expect EXACT_KERNEL_VERSION`; the marker must still be present. The script
never claims a desktop or app has been verified: `desktop_verified` stays false
until a person inspects the screenshot/window. A black screen is still a valid
framebuffer capture, not proof of GUI success. The QEMU topology is a **single
SD image** booting directly via IA32 OVMF/GRUB; it does not emulate internal
rEFInd, physical SD throughput, i915 acceleration, touch or real Miix ACPI.

In the experimental build, GitHub Actions runs the lab after the four existing
mandatory boot checks, then publishes `miix-virtual-lab-*` as a separate
artifact even if the lab fails. For v0.6.2+ the strict GUI step is mandatory and does not relax the existing boot gates. Download the artifact
and inspect `screen.png` and `report.json`. For the Performance Center, open
**Wydajnosc / Performance Center** in the VM manually and leave its window open
until the final capture. No screenshot is simulated or generated in advance.

Run portable tests without QEMU: `python3 tests/test-virtual-lab.py`.

For v0.6.2 and newer: `python tools/TabletOS-VirtualLab.py --channel performance --require-gui --seconds 840`. The strict mode uses a standard VGA (Bochs) adapter and waits for TABLETOS_GUI_OK before taking a post-GUI screenshot. Older images without the probe should be tested without --require-gui. A successful result is a guest readiness test plus a real screenshot, not a visual-layout assertion.

For v0.6.3, the portable TCG CPU defaults to Westmere (no AVX); use
`--cpu-model max` only to reproduce the previous emulator configuration.
Use `--vga std` or `--vga virtio` to compare display adapters. The strict
GUI gate rejects a reported GUI failure, llvmpipe segfaults and an entirely
uniform final screenshot; human visual inspection is still required.

### GUI capture regression (build 47421104465)

The strict gate now accepts an exact guest marker following the serial getty's
`tabletos login:` prompt. It requires two consecutive content-bearing captures,
rejects sparse/inactive output placeholders, and starts the short observation
window only when there is actual frame content. The report contains
`frame_signal`, `frame_usable` and `consecutive_gui_frames`. This is a conservative
heuristic, not a visual verification of the full UI. The VM-only guest probe
attempts to disable idle blanking and records display state; physical power settings are
unchanged. Kernel cache keys and compilation are unchanged.

### Display output regression (run 47439607480)

The guest marker passed but the QEMU framebuffer was inactive. The default
adapter is now std/Bochs, with virtio available via `--vga virtio`. The VM-only
probe explicitly uses dconf, logs output state, requests output power on, and
tries a second capture via Wayland/`grim`. If the serial transfer succeeds,
`guest-screen.png` is an additional diagnostic; it does not bypass the QMP
framebuffer gate. Both captures require visual inspection. Physical power
policy and kernel cache inputs remain unchanged.

### Lab home/lock repair (0.6.3)
The fresh rootfs corrects ownership of `/home/tablet` and tests writes to DConf as `tablet`. Virtual Lab sets an explicit SMBIOS product `TabletOS Virtual Lab` on its disposable overlay. Only this marked VM starts Phosh unlocked and disables idle locking. Physical devices and other VMs retain their normal screen lock policy. The guest verifies 1280x800 scale 1, connected/enabled DRM output, DConf values and the running launcher before the GUI marker; the host still requires repeated usable QMP frames. Inspect both PNGs manually; no image-content classifier proves the exact layout.

### Display readiness regression (run 47493067289)
Both actual screenshots showed the same 1280x800 launcher, with identical
pixels. The guest probe failed solely at the power-control check (`wlopm`
reported `Virtual-1 off` and rejected the power-mode request). Treat wlopm
as read-only diagnostics in the VM, not a blocking test. Require a single
matching enabled compositor output with its active mode, normal transform,
scale 1, and its connected/enabled DRM connector. Retain all live shell,
D-Bus, idle settings, VT and launcher checks, and the host's two subsequent
usable QMP framebuffer captures. Do not turn old failed reports into PASS.
The physical system, kernel and kernel cache inputs are unchanged.

## Unified package and local display diagnostics (Aurora 2)

The public release still consists of `TabletOS-Miix-download.json` and numbered
ZIP parts for transfer. They are **one installer ZIP**, not separate image
formats. Virtual Lab now defaults to Performance/Aurora, with the same
version/run/attempt ordering as the Windows installer. A local ZIP, download
JSON, any numbered part or a directory containing them is accepted. A complete
sibling `TabletOS-Miix.zip` with matching SHA-256 can be reused without its parts.

Windows CMD, repository root:

```cmd
python tools\TabletOS-VirtualLab.py --download-only "D:\Pobrane\TabletOS-Miix.zip"
python tools\TabletOS-VirtualLab.py "D:\Pobrane\TabletOS-Miix.zip" --require-gui --seconds 840 --after-boot 30
python tools\TabletOS-VirtualLab.py "D:\Pobrane\TabletOS-Miix-download.json" --merge-only "D:\Pobrane\TabletOS-Miix.zip"
```

The Windows installer 0.5.12 accepts the same ZIP/JSON/parts. It merges with
SHA-256 checks and never overwrites a conflicting ZIP. Only Virtual Lab uses an
internal disposable raw image/overlay; no manual decompression is necessary.
The original download parts are kept in the cache to permit recovery, and a
complete verified ZIP is cached for subsequent runs.

The fifth mandatory CI gate now tests the actual packaged JSON/parts after the
four raw/split boot tests, before uploading the release artifact. Local runs now prefer the installed IA32 pair. CI explicitly uses its installed
`ovmf-ia32` package and `--offline` for local package/diagnostic tests. Only if
automatic local discovery fails does an online local run fetch the verified
QEMU v10.1.0 pair; `--firmware-source qemu` explicitly requests it. Firmware
and QEMU versions may differ across hosts; the same package and VM profile
are used, and actual firmware hashes are recorded for comparison. QEMU itself
is not bundled. The report records both firmware
SHA-256 hashes, QEMU version, display backend, package SHA-256 and image build.

QEMU and qemu-img are preflighted from the same directory before extraction.
On Windows the default visible backend prefers SDL if available. If the host
window stays black, use the same local ZIP with `--headless --require-gui
--seconds 840 --after-boot 30`, then inspect `screen.png`, `guest-screen.png`
and `report.json`. If headless passes with usable frames but the window is
black, try `--display-backend gtk` or `--display-backend sdl` (if installed).
If headless fails, send the result directory ZIP including serial.log.
Modern build metadata automatically enables the GUI gate (0.6.2+); use
`--boot-only` explicitly for a legacy boot-only investigation. A PASS still
requires repeated nonblank QMP frames; the window frontend is not covered by CI.

### Manual VM session
Use `python tools/TabletOS-VirtualLab.py TabletOS-Miix.zip --seconds 0` to keep the VM running until closed. On Windows choose `--qemu-dir` for a custom installation. `--headless` tests the real QMP framebuffer without a host window; compare screen.png and guest-screen.png. Local JSON/parts input reuses a verified sibling ZIP or creates a verified canonical ZIP in the storage cache; the printed path can be opened by the installer.

### Firmware/API regression (run 47532667037)
The local packaged-image CI gate failed before VM startup because upstream
firmware metadata hit the unauthenticated GitHub rate limit. Use installed
IA32 firmware and zstd, with no external API request during the local test:

```bash
python3 tools/TabletOS-VirtualLab.py TabletOS-Miix-download.json --offline --firmware-source installed --headless --require-gui --seconds 840 --after-boot 30
```
The report now identifies the last execution stage as well as firmware source
and hashes. For a published-release retest, only release metadata/downloads
require network access; the runner uses its read-only GitHub token for metadata.
No boot or GUI gate is removed. Kernel cache keys are unchanged.


### Live diagnostics and Windows one-click launchers

From the repository, double-click `tools/Start-VirtualLab.cmd` for an unlimited
manual session, `tools/Start-VirtualLab-Safe.cmd` for a headless 14-minute
smoke test, or `tools/Start-VirtualLab-VirtIO.cmd` to compare VirtIO VGA.
You can also drag a local ZIP/index onto any launcher instead of downloading
the latest release. `tools/Start-VirtualLab-QXL.cmd` is an optional boot-only
comparison (guest QXL support is not guaranteed).

The normal Windows launcher opens a second read-only serial log window, not
an interactive Linux login console. The main window keeps its guest keyboard.
The host prints the results directory before VM startup. `live-report.json`
is updated during execution and `heartbeat.jsonl` samples QMP status, CPU and
block statistics every 15 seconds. A missing QMP response is recorded as a
communication error, not proof of a guest kernel crash. A static framebuffer
for 60 seconds is only a hint, not a freeze verdict. SDL/GTK explicitly use
`gl=off` to isolate the host graphics backend. Headless mode removes the host
window without changing the existing strict guest GUI checks. After the run,
`diagnostics.zip` collects the logs, reports and screenshots for troubleshooting.
No physical disk or real Miix configuration is changed. Logs can contain guest
system information; review them before sharing publicly.
