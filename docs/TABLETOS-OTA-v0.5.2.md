# TabletOS OTA 0.5.2

This version adds a public-release userspace update channel and a separate Debian package updater. The base image remains 0.4.0; Windows installer remains 0.5.1 (FIX2). `common/tablet-shell/VERSION` is the authoritative shell/update-package version.

## Existing installations (no SD rewrite)

In running **TabletOS Debian 13**, not Windows or Ubuntu, download `TabletOS-Shell_0.5.2_all.deb` and `SHA256SUMS` from the `ota-v0.5.2` release (or the provided bootstrap ZIP). In the download directory:

```sh
sha256sum -c SHA256SUMS
sudo apt install ./TabletOS-Shell_0.5.2_all.deb
```

The `tablet` account needs a password; the current image's first-boot physical admin setup is on tty2 (Ctrl+Alt+F2), return with Ctrl+Alt+F7. Do not enable passwordless sudo. Reopen the launcher to see **Aktualizacje**. Alternatively open **Aktualizacje TabletOS** from Phosh's app grid. The package works on amd64 and arm64 userspace, but X505F still has no verified bootable OS.

## From the system

- `tabletos-update check`: checks public releases without a token; prints JSON.
- `sudo tabletos-update apply`: downloads the newest compatible newer `ota-vX.Y.Z` package, verifies SHA256 (and API asset digest when available), checks DEB metadata and allowed file paths, previews APT, asks for `TAK`, then installs. Close/reopen launcher afterwards.
- `sudo tabletos-update debian`: refreshes signed Debian repositories, simulates upgrade, excludes boot-critical and firmware packages, checks the exact candidate plan again, asks for `TAK`. It refuses removals or unexpected changes/new dependencies. Some updates can be held back. It does not run autoremove or a full distribution upgrade.
- `tabletos-update boot-status`: shows active and installed kernels; informational only. The existing Miix tool `sudo tabletos-sync-boot --running` previews a manually installed kernel boot kit; `--running --apply` adds a new slot after explicit confirmation. Do not remove the old kernel/modules or reboot before verifying the new kit. This release intentionally does not automate kernel upgrades: available EFI space and physical boot remain unverified. No automatic EFI modification in the OTA channel.

All install actions require the owner's sudo password and confirmation in a terminal; no background automatic installs. User files, the home directory, Windows, Ubuntu and rEFInd are not part of this package. This is not a full A/B updater, and Debian package transactions are not guaranteed to roll back on power loss. Keep backups. Future packages must remain compatible with the restricted payload file list, or upgrade the updater in a compatible step first. APT itself may run standard Debian package scripts. No separate project package signature is provisioned yet: GitHub HTTPS, published SHA256 and asset digest check integrity, not an independent release signing identity. Only install releases from the project you trust.

## Developer workflow

Bump `common/tablet-shell/VERSION` for each changed OTA release. `.github/workflows/build-ota.yml` runs tests, GTK smoke tests and DEB construction, then creates a draft prerelease and publishes the assets only if tests pass. It will not overwrite an existing version. Future full images include the same DEB and the existing autostart entry. The OTA workflow is separate from Windows installer and image building.

### Termux developer updater (FIX1)

The repository updater detects Android/Termux and runs the portable OTA suite before committing, without using the Termux-patched `dpkg-deb` to build a Debian `/usr` package. The real DEB integration suite remains mandatory in Linux CI, along with GTK smoke tests. On Linux the updater runs the full suite locally. If packaging fails in CI, stdout and stderr are shown with the failing exit code. This is a build/test portability fix; the installed package remains version 0.5.2 and does not change kernel, EFI, or Windows installer code.
