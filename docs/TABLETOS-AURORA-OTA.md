# Aurora 3.1 OTA: existing Miix Performance 0.6.6

1. In TabletOS, open Updates, check, and install OTA 0.6.7. Enter the owner
   sudo password and type TAK when the updater previews the APT plan.
2. Close and reopen Updates. Check again and install 0.6.8 Performance.
3. Save your work and restart TabletOS. Check the Shell version in About.

The first release is a bridge: existing clients enforce a fixed, exact set of
12 package files. The bridge preserves that set and contains the merged modern
launcher, browser recovery and channel-aware updater. Classic images can
install the bridge, but continue to use their classic launcher. The second
release uses a distinct tag, `ota-performance-v0.6.8`, which old clients ignore.
Only compatible Miix Performance image 0.6.6 with its existing mode manager and
custom kernel marker can select it, after the bridge. It adds precisely one
previously unpackaged userspace module: the updated Mode Manager. Future
Performance updates must retain that payload and channel; generic updates
must not replace it. The base image and its build overlay versions are not
changed by this OTA migration. Future releases must increment the respective
OTA version in the builder and publication workflow.

The updater still refuses arbitrary paths, maintainer scripts, EFI/kernel
payloads, removals and unexpected APT operations. No data wipe, systemd service
changes, repartitioning, kernel or firmware updates are performed. The new
mode manager starts after reboot via the existing session autostart. Browser
DRM playback and physical touch/orientation need a real tablet test; the OTA
package does not install or bypass DRM. SHA256 and HTTPS check integrity, not
an independent signing identity. Keep a working SD backup, and do not interrupt
DPKG while it is installing.

GitHub Actions: build-ota.yml publishes the two packages only after portable,
real DEB and native GTK smoke tests. Full-image builds remain independent.
