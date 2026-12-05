# TabletOS Miix Performance v0.6.6 (experimental) — Tablet Experience

Target: Lenovo Miix 300-10IBY, Intel Atom Z3735F, x86-64 kernel / IA32 UEFI.
Includes the Silvermont kernel and the new GTK3 Performance Center. This is a separate preview, not a stable image or an OTA update. Use a spare
microSD; retain the old card and its matching ZIP/boot kit. Never flash eMMC.

## Build and configuration

`Build TabletOS Miix Performance (experimental)` compiles upstream Linux
6.12.120 at commit `fa3ff5a9ce6f5ada4510bda0d8b891018a0be4b7` against a
Debian 13 amd64 baseline configuration extracted via signed APT metadata.
The resulting release is `6.12.120-tabletos-miix-p1`. The CPU instruction set
remains generic x86-64; `-mtune=silvermont` tunes compiler scheduling without
requiring the host CPU's instruction set. Full preemption with dynamic mode,
250 Hz tick, idle tick suppression, PSI, MGLRU, LZ4 ZRAM, BFQ/mq-deadline,
EFI mixed-mode, MMC, i915, PWM, I2C HID, RTL8723BS, Intel SST/Realtek and
virtio support are required by the config audit. Some already exist in Debian;
no measured performance gain is asserted. No unofficial ACPI patches, no
forced overclock, no disabling mitigations or thermal protection. Debug info
is omitted to reduce build size; module signing remains enabled (new key).
Debian's distro key is not available; the custom kernel is not Secure Boot
signed. Existing Secure Boot requirements do not change automatically.

The experimental CI checkout alone selects image version 0.6.6 and adds an
explicit custom-kernel selector to the existing image/GRUB scripts. The
standard Debian kernel and its initramfs remain on the experimental card.
They are not automatically exposed as a second internal ESP menu entry;
the practical rollback is the original SD and its matching boot kit. Standard
kernel command line is the default in the split GRUB; the existing C-state/
ASPM compatibility entry is retained for troubleshooting.

Four existing QEMU paths must report boot success. Their marker now requires
the exact custom `uname -r`, PSI and MGLRU sysfs plus fresh metrics from the performance service. This does not emulate actual
Miix graphics, SD, Wi-Fi, touch or suspend behavior. No public image is
released unless every check passes. The full corresponding upstream source,
config, recipe, version and checksums are included in a separate source asset.
Rebuild the custom kernel for security updates; Debian APT will not patch it.
Do not use the raw kernel payload as an installer.

## Download the experimental ZIP (public release, no token)

Download **all** `TabletOS-Miix.zip.partNNN` and `TabletOS-Miix-download.json`
from the *same* `miix-performance-v0.6.6-...` GitHub prerelease. Do not mix
parts from different runs. The stable Windows installer's automatic download
intentionally does not select this preview. In Termux, go to the directory
containing only those files and run the following Python program. It checks
all part hashes, size and whole ZIP hash before publishing the local ZIP.

```bash
python3 - <<'PY'
import hashlib,json,pathlib,re,os
p=pathlib.Path('.'); j=json.loads((p/'TabletOS-Miix-download.json').read_text())
assert j['device']=='MIIX-300-10IBY' and j['build']['imageVersion']=='0.6.6'
assert 1<=len(j['parts'])<=64
out=p/'TabletOS-Miix.zip'; tmp=p/'TabletOS-Miix.zip.partial'
assert not out.exists() and not tmp.exists(), 'Move existing ZIP/partial first'
full=hashlib.sha256(); size=0
try:
    with tmp.open('xb') as f:
        for i,part in enumerate(j['parts'],1):
            name=f'TabletOS-Miix.zip.part{i:03}'
            assert part['name']==name and re.fullmatch('[a-f0-9]{64}',part['sha256'])
            h=hashlib.sha256(); n=0
            with (p/name).open('rb') as g:
                for block in iter(lambda:g.read(1024*1024),b''):
                    h.update(block); full.update(block); f.write(block); n+=len(block)
            assert n==part['size'] and h.hexdigest()==part['sha256'],name
            size+=n
    assert size==j['size'] and full.hexdigest()==j['sha256']
    os.replace(tmp,out)
except BaseException:
    tmp.unlink(missing_ok=True); raise
print('PASS: verified',out)
PY
```

Open the joined ZIP manually in Windows Installer 0.5.7 (or later compatible
version). Write a **spare** SD and use its matching Add/Repair TabletOS Boot
entry. This creates a new image; the original card is not updated in-place.
Keep existing Windows/Ubuntu entries and backup the internal EFI as usual.

After boot, run `uname -r` and `tabletos-miix-kernel-report`. Test graphics,
Wi-Fi, audio, touch, rotation, suspend and battery on actual hardware. For
comparison, run the same workload on the original card. Do not assume the
preview is faster before measurement.

References: https://www.kernel.org/releases.html ;
https://kernel.googlesource.com/pub/scm/linux/kernel/git/stable/linux-stable/+/refs/tags/v6.12.120 ;
https://docs.kernel.org/admin-guide/mm/multigen_lru.html .

## Performance Center (0.6.5)

Open **Performance Center / Centrum wydajności** from Phosh, or **Wydajnosc**
in TabletOS Home. It is a native GTK3 application, not a web server. The
low-priority `tabletos-performance.service` samples real metrics every five
seconds. The GUI reads the snapshot only while open. Missing hardware or
sensor data is marked N/A, not fabricated. The control socket is root-owned,
accessible only to the local `tablet` user and root, with four allowlisted
profile strings; it never executes caller-supplied commands.

- Balanced (default): schedutil/ondemand/powersave, adaptive performance
  governor on AC only during high CPU load and with known safe temperature.
- Eco: powersave if available. Turbo: performance governor if available, only
  with known CPU temperature below 75 C and adequate power. At 78 C or low
  battery the policy falls back to Eco with hysteresis. No changes to voltage,
  clock limits, thermal protection, security mitigations or C-states.
- With exclusively ZRAM swap: swappiness 110, rising to 145 under memory
  pressure, and page-cluster 0. Existing LZ4 ZRAM is kept, not resized or reset.
  MGLRU and PSI are checked in the kernel. No application is killed or given
  special foreground privileges. If disk swap appears, original values are
  restored. Numbers are conservative experimental defaults, not measured optima.
- Detects `/` via mountinfo and verifies physical MMC device type `SD` before
  choosing BFQ (mq-deadline fallback) and 128 KiB read-ahead. Does not tune
  eMMC or unrelated disks. Only when root is SD and PSI is low, applies system-wide
  dirty writeback limits (8/32 MiB); no disabling fsync or journaling. Journal
  size is capped at 32 MiB persistent / 16 MiB runtime, not disabled.
- A distribution default disables desktop animations if the GNOME settings
  schema exists. The GUI has a user-controlled animation toggle.
- The unprivileged GUI checks Wayland EGL and H.264 VA-API support on opening;
  repeat with the GPU button. Reports are saved under the user's XDG state
  directory. An i915 driver alone is not proof of compositor acceleration;
  unknown GPU utilization is not reported as zero. Existing MPV auto-safe
  hardware decoding remains; `mpv --profile=tabletos-stream URL` prefers 720p
  AVC/H.264 if a working yt-dlp is installed. No claim about browser/Netflix
  hardware decoding. No forced Mesa driver override or unofficial ACPI patches.
- Benchmark: CPU SHA256, memory copy, 8 MiB sequential file write + fsync,
  cached read; compares with the last GUI result. Repeat with the same power,
  temperature and workload, on the same SD. Cached read is not SD throughput.
  The GUI refuses to start under low available RAM or high temperature.
- Stock restores the service's original runtime knobs on clean operation;
  journal cap and preinstalled modules remain image defaults. `sudo systemctl
  disable --now tabletos-performance.service` stops the engine and restores
  settings on a clean stop. After a hard crash reboot to reset runtime knobs.
  Keep the original SD/boot kit for full rollback. The standard image and OTA
  release paths are untouched.

CLI: `tabletos-performance status`, `tabletos-performance profile eco`,
`tabletos-performance profile balanced`, `tabletos-performance profile turbo`,
`tabletos-performance profile stock`, `tabletos-performance benchmark`.

References for experimental runtime settings:
https://docs.kernel.org/admin-guide/sysctl/vm.html ;
https://docs.kernel.org/admin-guide/pm/cpufreq.html ;
https://docs.kernel.org/admin-guide/pm/intel_pstate.html ;
https://docs.kernel.org/accounting/psi.html .

## Virtual Test Lab (developer tool)

The repository also contains `tools/TabletOS-VirtualLab.py` for Windows/Linux.
See [Virtual Lab instructions](../../../tools/README-VirtualLab.md) for running
an isolated QEMU VM directly from the verified release index, joined ZIP or
raw image. The experimental build captures the actual QEMU framebuffer and
uploads logs, PNG/PPM and report JSON in `miix-virtual-lab-*`. The four boot
checks and strict GUI readiness/capture remain mandatory.
Inspect the captured desktop manually; this is not physical hardware validation.

## Graphical-session repair (from v0.6.2)

The disposable Miix build installs Debian phosh-core without optional recommends,
validates gsettings/schema and session files, and enables the packaged phosh.service
with a Wayland PAM session on VT7. greetd is masked in this preview to avoid two
seat owners. Initial local tablet account and console password setup are unchanged.
The dedicated kernel and Performance Center are retained. The VM-only GUI probe
requires a live shell service, active VT7, Wayland output and responsive shell D-Bus
service; Virtual Lab --require-gui must also capture the actual framebuffer after
that marker before publishing. A PASS does not prove a specific visual layout or
physical Intel GPU operation. Optional one-boot diagnostic: append
`tabletos.safegraphics=1` to the Linux line in GRUB (experimental software renderer).
Use Ctrl+Alt+F3 or boot with systemd.unit=multi-user.target if necessary.

## v0.6.3 VM graphics compatibility

The v0.6.2 CI log showed three llvmpipe SIGSEGVs at the same AVX2
VPGATHERDD instruction under QEMU TCG with -cpu max. A conservative
Westmere CPU profile (no AVX) and VM-only Mesa SSE4.1/128-bit restriction
are used to test that suspected interaction. This is a workaround, not a
proven upstream fix. Physical Miix i915/Crocus remains unrestricted.
The explicit one-boot tabletos.safegraphics=1 diagnostic additionally
requests Pixman and limits Mesa to SSE2. The GUI gate rejects a failed
guest probe, observed llvmpipe crashes and a uniform final framebuffer.
The guest writes detailed diagnostics to serial before an early failure.
No actual GUI boot is claimed until CI succeeds; inspect the screenshot.

## CI cache and test-only modes (v0.6.3, no kernel/image version bump)

The `kernel` job restores a compiled kernel + matching module and source bundle
only for an exact fingerprint of the pinned upstream commit, build recipes,
Debian baseline config, host architecture and compiler/build tool versions.
Every SHA256SUMS entry and matching source metadata is checked. An absent,
incompatible or damaged bundle triggers a normal compilation. The cache is saved
before the image job, including when a later GUI test fails. A cache entry is
immutable: if it is corrupt, delete that entry in Actions > Caches to allow a
new one to be saved. `force_kernel` bypasses reuse for a fresh build; it does not
overwrite an existing cache. The first run after this change still compiles.

The image job caches only Debian package downloads, not an installed rootfs.
Fresh signed repository indexes are fetched every build, and the normal build
process and identity checks remain in place. The download cache has a weekly
key with a 2 GiB save cap, and kernel reuse does not depend on this cache.
Intermediate artifacts and diagnostics in this workflow expire after 1 day;
published Releases are not deleted. Caches are separate from Artifacts.

Use Actions > Build TabletOS Miix Performance (experimental) > Run workflow:

- `mode=build` (default): build a fresh image, reusing verified cache where
  possible. All four boot tests and the strict GUI gate remain mandatory.
- `mode=test-release`: download the latest published performance release or
  specify `release_tag`. Run strict IA32 Virtual Lab only, no build or publication.
  A release older than v0.6.2 lacks the GUI readiness probe and may not pass.
- `mode=build`, `keep_failed_image=true`: optionally preserve a compressed SD
  image from a failed boot or GUI test as a 1-day artifact (uses extra storage).
- `mode=test-artifact`: set `artifact_run` and `artifact_attempt` for such a
  saved image. Verify its checksum and rerun strict Virtual Lab without building
  or publishing. This mode tests the previous image bytes, not new OS fixes.

Changes to userspace still need a new image. A change only to Virtual Lab can be
retested using either diagnostic mode instead of triggering a manual rebuild.
The existing automatic push build remains conservative and runs the full image
and all gates for relevant changes, including Virtual Lab source changes.
Stable/reference/Windows installer workflows are not modified by this patch.

## Display output diagnostic (run 47439607480)
The readiness marker passed while QEMU showed an inactive output. Use std VGA
for the next GUI run, and keep the virtio override for comparison. Guest
Wayland output diagnostics and optional screenshot are independent of QMP;
publication still requires actual repeated nonblank QEMU framebuffer captures.

### Lab home/lock repair (0.6.3)
The fresh rootfs corrects ownership of `/home/tablet` and tests writes to DConf as `tablet`. Virtual Lab sets an explicit SMBIOS product `TabletOS Virtual Lab` on its disposable overlay. Only this marked VM starts Phosh unlocked and disables idle locking. Physical devices and other VMs retain their normal screen lock policy. The guest verifies 1280x800 scale 1, power-on state, DConf values and the running launcher before the GUI marker; the host still requires repeated usable QMP frames. Inspect both PNGs manually; no image-content classifier proves the exact layout.

## Modern UI (0.6.5)
The performance checkout overlays the native GTK3 launcher and its DEB version,
leaving the stable 0.5.3 base and OTA source untouched. The default Aurora theme
uses static gradients, a 24-app grid, four themes, a touch dock, app search and
live CPU/RAM/ZRAM/storage/battery data. SVG icons are rendered once and cached in
memory; no live background blur, web renderer, KDE or new compositor. Layout
adapts to portrait and landscape. Use `tabletos-launcher --classic` to open the
previous launcher, or `tabletos-launcher --theme=lite` for a flat theme.
Themes are stored in the user's configuration and may be changed without reboot.
The dock's Applications icon lists installed desktop applications. Google Docs,
Sheets, Slides, Drive, Gmail, Calendar, Keep and Maps open in Chromium app-mode
windows with the same default browser profile, on demand only. Streaming apps
are also web apps; Internet, a compatible browser, account/login and DRM support
are required as appropriate. Offline editing is not bundled or guaranteed.
No LibreOffice, Android or KDE package is added. Normal Phosh lock/security and
all boot, cache and QEMU GUI gates remain. CI adds GTK rendering tests for every
theme and a portrait layout before kernel compilation/cache reuse. The runtime
GUI probe also requires the mapped modern launcher marker for 0.6.5. The
framebuffer test still checks live pixels rather than judging aesthetic quality.

### Modern UI: Aurora 2

The refined GTK home keeps the same 0.6.5 image/kernel integration and app catalogue. It uses a static SVG wallpaper, individually drawn icons with local gradient definitions, a ten-app dock and three cached live performance rings. The connection card reports local link state, not internet reachability; it does not fetch weather or use a background browser. Search and theme controls are in the header. The kernel job publishes `miix-modern-ui-preview-*` (actual Xvfb screenshots of the GTK launcher in all themes and portrait) before kernel compilation/cache lookup. Full QEMU GUI gating is unchanged.

## One verified package for CI, Windows Installer and Virtual Lab

The four existing boot tests run first. The image job packages the Windows
manifest and release parts, then runs the mandatory GUI test on that exact
JSON/parts input. Only after GUI PASS are release parts uploaded for publishing.
Failed diagnostic retention, when explicitly enabled, preserves the same
package (or a legacy compressed image if packaging was not reached). Retests
accept both. Local-package CI tests use installed IA32 OVMF and zstd in
offline mode. Local VM runs prefer installed firmware and fall back to verified
QEMU v10.1.0 IA32 only when missing; the report records the actual hashes.
See tools/README-VirtualLab.md.
Kernel build and cache keys remain unchanged.

### Aurora 3 (0.6.5)
The home launcher requests fullscreen and rechecks window/monitor geometry after output changes. A real GTK layout at 1280x800 must show six columns and an unclipped dock before the GUI readiness marker is accepted. Wallpaper is a local static SVG loaded by GTK; no runtime blur. Same canonical ZIP in Virtual Lab and Windows Manager; existing format/manifest remain compatible.

## Tablet Experience (0.6.6)

Aurora retains the six-column landscape layout and the same kernel/cache. The
header menu offers Auto/Laptop/Tablet, manual rotation lock and Squeekboard
show/hide. The user-session mode manager watches input udev events (debounced,
30-second reconciliation). It classifies full USB/Bluetooth keyboards, not
power buttons or virtual input. Proprietary docks not exposed as such require
manual selection. Laptop locks orientation and requests landscape only for a
single identifiable internal output after a dry run. Tablet unlocks rotation
and enables the screen keyboard. Automatic VM mode changes neither. Changes
are applied on transitions, not continuously over user overrides. Phosh owns
system gestures. The launcher implements local horizontal category swipes and
long-press application menus. Physical touch mapping and docking must be tested.

Open **Diagnostyka / Health Check** for on-demand checks, or run
`tabletos-health-check --json` from a graphical session as `tablet`. A separate
**Test rozszerzony** runs a bounded GTK GLArea render/readback and reports its
frame callback intervals, decodes a bundled 24-frame synthetic H.264 clip via
VA-API (requires hardware frames and hwdownload), and invokes the small
CPU/RAM/fsync benchmark. Tests are skipped if safe temperature, RAM and power
conditions are not known. No raw device writes or network tests. A report is
saved to `$XDG_STATE_HOME/tabletos-health/last-report.json` (default
`~/.local/state`). `PASS` confirms only the specific observation; unknown,
manual and warning checks are REVIEW. VM results never confirm physical i915,
VA-API, touch, dock or sensor functionality. EGL/GL client evidence does not
prove the compositor or Chromium uses the same driver. GPU hangs are still
possible with a faulty driver. The existing mandatory boot and screenshot gates
are retained. Health Check does not run permanently or collect private data.

### Aurora 3.1 — physical tablet usability

- Swipe up from the bottom strip of the Aurora home to open the installed-app
  menu. Swipe left from the right edge to dismiss that menu or reset home filters.
  Normal grid swipes and native Phosh overview gestures are preserved. This is
  not a system-wide Back key; other Wayland applications control their gestures.
- Web tiles use the existing `tabletos-web` command. Chromium Wayland is preferred
  for YouTube and ordinary web apps; Firefox ESR for Netflix, Prime, HBO Max and
  Spotify. Early startup errors try installed alternative backends/browsers.
  Logs are local under `~/.local/state/tabletos/web/` (or `$XDG_STATE_HOME`).
  An accepted launch is not a successful video playback test. Enable DRM in
  Firefox and allow its official Widevine download; subscriptions, provider
  support, codec availability and physical playback need a real-device test.
- Laptop mode reconciles the internal screen after late output discovery. A
  180-degree correction can be saved using the launcher menu, in Laptop mode.
  Tablet mode still follows the accelerometer. Boot firmware/GRUB orientation,
  external monitors, lockscreen security and the kernel are not modified.
- Image version stays 0.6.6; build number and Aurora 3.1 distinguish this userspace
  revision. Existing kernel cache inputs and strict QEMU gates are unchanged.
