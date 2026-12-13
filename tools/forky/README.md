# TabletOS Miix 0.7.1 Forky Edition (experimental)

This is a NEW image for Lenovo Miix 300-10IBY, not an upgrade of Debian 13.
The existing Stable image, Aurora 0.6.16 OTA, source backport laboratory,
release catalogue, boot tools and kernel recipes remain unchanged in Git.
Only the isolated image build checkout receives the Forky overlay.

## Build

- Workflow: **Build TabletOS Miix Forky 0.7.1 (experimental)**.
- Fresh amd64 rootfs from authenticated `forky` indexes, not `testing` or `sid`.
- Native Debian Phosh, Phoc, Mobile Settings, Stevia and portal, at least
  0.59.0. No forced dependencies, custom backports or unstable binary imports.
- Package versions are resolved when the build runs and recorded in packages.tsv.
  Testing is rolling; exact package versions can differ between builds.
- Keep the exact existing 6.12.120-tabletos-miix-p1 kernel recipe and cache
  identity. A valid cache hit is reused; a miss uses the existing build process.
  Also retain the native Debian kernel as in the existing image builder.
- Current Aurora launcher, Mode Manager (including keyboard rotation fix),
  Smart Wake, performance engine and hardware diagnostics. The image/shell
  identity is 0.7.1; internal performance-state protocol stays 0.6.6.
- The rootfs retains existing Intel VA-API, Mesa, firmware and hardware tools.
- Aurora landscape Home gesture (0.6.18 shared launcher): 90% screen width,
  up to 56 logical pixels high and a 28px upward-drag threshold. Portrait,
  native Phosh home bar, right-edge Back and opt-in behavior are unchanged.
  The transparent Wayland input strip may overlap controls near the bottom;
  disable system gestures if needed.
- Forky 0.7.1: local first-boot GTK password wizard (at least six digits or eight characters), a narrowly scoped one-time password helper and a normal VT2 login after configuration. The helper is disabled once a password has been set; no default password. Native Phosh tablet chassis policy instead of forcing transforms during PIN entry.
- RTL8723BS-specific WPA supplicant and non-randomized scan MAC for reliability; the hardware MAC can be visible during scans. WPA/PMF security is unchanged. This is a candidate mitigation, not proof of hardware repair.
- Global gesture dependencies installed and enabled for a fresh Forky image. The Aurora toggle can disable gestures. The requested landscape strip is nearly full width and 64-88 logical pixels high (14% of logical screen height, clamped). The actual geometry is measured. The transparent strip can overlap bottom controls; disable system gestures if needed. The gesture surfaces remain hidden while locked.
- Aurora > Zbierz logi, or the Zbierz logi application, creates one local support ZIP in Downloads. The archive has classified journal events, anonymous Wi-Fi settings, package/service state, dock mode and recent display/lock geometry. No automatic upload, raw journal messages, passwords, saved Wi-Fi keys or screenshots. Review before sharing.
- LocalSend 1.19.0 (official, SHA256-pinned DEB); installed by the shared Trixie/Forky rootfs builder, without a new APT repository or autostart.
- Forky OTA uses its own `ota-forky-v0.7.x` releases and strict channel-marked DEB validation. The first OTA is shell 0.7.2, compatible with Forky images 0.7.0 and 0.7.1. New images have the channel enabled. Existing tablets use Enable-TabletOS-Forky-OTA.sh once, then the update center. Existing passwords, boot files and partition layout remain unchanged. Kernel/firmware and Debian packages are separate maintenance operations.

The full existing QEMU IA32/x64 UEFI, split boot, rEFInd, and actual GUI
framebuffer gates remain mandatory. The Forky guest additionally verifies
native graphical package versions and the running Phoc process before the
GUI-ready marker. Build logs and VM logs are retained; optional failed image
retention is available on manual workflow dispatch. No automatic hardware
writes occur during CI. Successful QEMU is not a physical hardware test.

## Download / install

After both kernel and image jobs succeed, a separate prerelease
`miix-forky-v0.7.1-<run>-<attempt>` is published without setting Latest.
Windows Installer 0.5.14 has an explicit Experimental catalogue. Virtual Lab automatic selection remains Stable-only; local package selection is supported.
Download `TabletOS-Miix-download.json` and ALL `TabletOS-Miix.zip.partNNN`
files from the same Forky release (or successful workflow artifact) into one
folder. Use the existing installer's local package/index selector, or pass
the local JSON to `TabletOS-VirtualLab.py`. Keep all parts together.

Use a spare SD. The image and boot kit retain the existing 0.4.0 installer
format; the internal boot entry is specific to the new root UUID and boot kit.
Do not overwrite the working Stable SD or remove its working EFI entry.
On the Miix use the existing Add / Repair TabletOS Boot operation for the
new card after a verified write. Check available EFI space first.

## Acceptance on physical Miix

Before adopting Forky daily: test touchscreen, display rotation, keyboard
attach/detach, Wi-Fi, Bluetooth, sound, camera, suspend/resume, battery and
hardware rendering (DRI/Crocus and VA-API H.264). Compare cold boot and idle
RAM with Stable using the existing Performance and Health Check panels.
Debian Testing can temporarily lose packages or lag security updates.
This preview is not a supported Stable distribution upgrade.


## Forky Slim full image

Image ABI 0.7.1, initial shell 0.7.21. Use the Windows installer Forky channel and a newly written microSD. Keep the existing EFI/boot safety checks. Brave is the only preinstalled browser. KDE Connect replaces LocalSend; pair normally, no firewall bypass, no Plasma desktop. Kids 2.0.1 uses a separate offline Brave profile. Existing OTA installations are not automatically purged; for the clean profile write the full image.

Zbierz logi exports the normal support ZIP plus stability.json, kdeconnect.json and classified kernel/session/audio/KDE events from this and the previous retained boot. Persistent journal is capped at 64 MiB with a seven-day retention target. No credentials, device IDs or raw browser logs are intentionally included. User review before sharing is still recommended. Terminal: /usr/local/bin/tabletos-support --collect. KDE Connect: open the app and pair; if discovery fails, refresh and collect the ZIP.


### Stability 0.7.20

Fresh images install the signed Forky Glycin/Bubblewrap and missing audio/Wi-Fi dependencies, bounded restart of the complete Phosh session, short-power-key fallback, Brave memory policies and event-driven KDE Connect rediscovery. A QEMU GUI gate tests real SVG and PNG decoding as tablet with namespace sandboxing. The existing OTA allowlist is unchanged: system drop-ins and APT packages require a fresh image or the separate explicit device repair mode. Kernel/boot ABI unchanged. DRM legacy mode is an opt-in diagnostic only. The actual Glycin exit 127 root cause and physical stability still require verification.


### Native Phosh application catalog 0.7.21

Fresh images install native XDG desktop entries and original local PNG tiles for Google, Microsoft, multimedia and TabletOS apps. Default Phosh filter shows all applications. Existing Forky OTA payload paths are unchanged: use the new update center button or `tabletos-update-ui --repair-app-catalog` as the desktop user to install user-level shortcuts. Existing unrelated desktop entries are preserved. `--app-catalog-report` and the support ZIP distinguish absent metadata, missing theme icons and decode failures. No extra browser, autostart, sandbox bypass, kernel changes or browser profile changes.
