# TabletOS 0.7.0 - Phosh/Phoc 0.59 RC

This experimental graphics update is separate from the Aurora 0.6.16 OTA.
The base image remains Miix Performance 0.6.6, Debian 13 amd64 and IA32 EFI.
The RC rebuilds Debian source packages for Debian 13; no Testing binary APT
repository is installed on the tablet. The source versions are pinned in
`sources.txt`. If source packages or compatible dependencies are unavailable,
the build must fail rather than relax requirements. RC14 upgrades Phosh Mobile
Settings, GNOME Settings Daemon and their exact runtime siblings, while retaining the stable portal.
Squeekboard remains installed; Stevia is required by new Mobile Settings.
The transaction may update graphics and other
narrowly approved runtime libraries; the manifest lists the exact changes.

## RC14: Debian stable portal and coherent build elfutils

RC14 targets Phosh/Phoc, Stevia and Mobile Settings 0.59 while retaining
xdg-desktop-portal-phosh 0.46.0-2 from authenticated Debian Trixie. The
standalone phosh-file-selector 0.2.1 and portal 0.59 source builds are deferred
because they require a newer GTK/Rust stack. This does not lower any upstream
build or runtime dependency. Mobile Settings declares portal >= 0.46~; the
actual source builds, strict offline transaction, rollback and QEMU checks
must still pass. The older portal does not provide the newer file chooser
features. If the stable portal conflicts with another new package, fail
closed rather than remove packages or force dependencies.

The build-only elfutils family is explicitly aligned to the official Debian
backport 0.196-1~bpo13+2 before the dependency matrix. Core library, GTK,
GLib, ELF development package, kernel and EFI changes remain outside the
runtime allowlist. No new Testing binary repository is enabled.

## RC13 source pin repair (experimental, NOT installable yet)

RC12 source prefetch succeeded for 16 of 17 packages, but the signed source
indexes no longer offered libnotify 0.8.8-1. RC13 pins Debian source 0.8.9-1
and requires libnotify4 0.8.9-1+tabletos13.1 in the exact runtime family.
On future source download failures, the per-source log records the versions
advertised by the current authenticated source indexes. No automatic version
substitution is permitted. This fix does not resolve the later GTK/Rust
dependency blockers; the complete dependency matrix and QEMU gates remain.

## RC12 dependency gate (experimental, NOT installable yet)

RC11 requested removal of phosh-core, gnome-control-center, gnome-settings-daemon,
phosh-mobile-settings and xdg-desktop-portal-phosh. RC12 pins the compatible
desktop source family and adds a read-only early dependency matrix. The portal
0.59 Cargo manifest requires native GTK >= 4.20 and new Rust crates; Debian 13
has GTK 4.18 and older Rust crate packages. This is a known unresolved blocker.
RC12 intentionally stops before compilation if compatible dependencies are
not available, listing each missing direct Build-Depends and combined APT
errors in `phosh-070-build-logs/rc12-dependency-preflight.log`. It also prints
candidate source pins from authenticated indexes for review. The early report
does not prove transitive compatibility of planned source binaries or their
ABI; real build-dep simulation, compilation and QEMU remain mandatory.
No Testing binary packages, GLib/core upgrade, fake dependencies, forced
removals or GTK feature downgrades are introduced by this patch.
Do not install any source-build artifact until the original VM gates pass.

## Build and validation

Push the new files to the TabletOS main branch. In GitHub Actions open
**TabletOS 0.7.0 Phosh backport lab** (`build-phosh-070.yml`). This is a separate
workflow and does not change ordinary Aurora OTA release selection. The two jobs
build the source packages and then test a disposable verified published Miix
image, upgraded to Aurora 0.6.16. The VM test first boots the baseline, then
applies the offline transaction, rolls it back, reapplies it, and boots the
candidate. Both QEMU GUI gates require an actual framebuffer and Phosh/Wayland
readiness. The candidate also requires the precise Phosh/Phoc 0.59 package
versions and a running Phoc process. Serial logs contain RAM/RSS/CPU readings
for comparison. The CI records boot file and EFI partition hashes.

Only after successful jobs download **TabletOS-Phosh-070-RC** from that run.
Do not install `phosh-070-build-inputs`, which contains intermediate packages.
Keep the archive from your own trusted GitHub workflow; the manifest and VM
marker provide integrity checks, not an independent cryptographic signature.
The build and VM diagnostics artifacts are available on failure. The workflow
does not publish a public automatic OTA. It does not prove physical touch,
accelerometer, lock screen rotation, suspend, Wi-Fi, or real Bay Trail GPU
acceleration; the VM probe deliberately disables locking. Check those on Miix.

## Install on the tablet (only after successful CI)

1. Make a full backup of the SD card or test on a spare card with a known-good
   original. Connect the charger and a physical keyboard. Install Aurora
   0.6.16 first, expand the SD partition if needed, and confirm at least 2 GiB
   free (`df -h /`). Check that Ctrl+Alt+F3 opens a text login and that sudo works.
2. Download and unpack the tested artifact in a local directory (for example
   `~/Downloads/TabletOS-Phosh-070-RC`). It must contain `phosh-update.py`,
   `manifest.json`, `VM-PASSED.json`, `new/`, and `old/`.
3. Close apps, go to the text console (Ctrl+Alt+F3) and log in as tablet.
   Change to the actual unpacked directory. Run:

   ```sh
   cd ~/Downloads/TabletOS-Phosh-070-RC
   sudo systemctl stop greetd
   sudo python3 ./phosh-update.py plan .
   ```

   If the plan fails, do not run apply. Restart greetd or reboot. The plan
   requires the installed versions to match the tested baseline exactly, even
   if a newer stable security update is installed. It never forces a downgrade
   or fetches different packages on the device. Share the error if it fails.

4. If the plan succeeds, use the same text console:

   ```sh
   sudo python3 ./phosh-update.py apply .
   sudo reboot
   ```

   Type INSTALL at the confirmation prompt. Reboot only after successful
   completion; if installation is interrupted, see Recovery below. The Aurora
   version marker is still 0.6.16; use `dpkg-query -W phosh phoc` to inspect the
   new stack. There is no ordinary OTA 0.7.0 yet. Avoid unrelated graphical
   package upgrades until the RC has been validated on hardware.

## Recovery

If the graphical session fails after a completed install, switch to a physical
text console, log in, stop greetd and run:

```sh
sudo systemctl stop greetd
sudo python3 /var/lib/tabletos/phosh-070-rollback/recover.py rollback
sudo reboot
```

Type ROLLBACK to approve the exact inverse transaction. The old packages and
manifest are retained in a root-owned directory. Rollback is supported after a
completed package transaction only; it is not a full filesystem/configuration
snapshot. If dpkg is interrupted, the versions differ or the console does not
work, do not force package removal/downgrades. Restore the original SD backup.
The recovery directory is intentionally retained after rollback; another apply
requires a reviewed cleanup of that directory. Kernel, EFI, drivers and user
files are not direct targets of the updater. Package maintainer scripts and
schema/configuration changes may have additional effects, which is why the
full SD backup and physical tests are necessary.
