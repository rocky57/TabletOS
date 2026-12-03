# TabletOS 0.5.3: EFI fix and image version/build identity

The Windows installer resolves the system ESP via its physical disk/offset rather
than its temporary drive letter. Existing verified v0.4 ZIPs and cards are supported.
On the Miix, use **Add to Miix rEFInd** with the exact ZIP used for the card.
Do not rewrite the card merely to repair the EFI entry. No protection was removed.

## Versions

- `TABLETOS_VERSION` is the release version of newly built system images.
- `TABLETOS_BASE_VERSION` is the compatible disk/boot format (0.4.0).
- `/usr/share/tabletos/image-version` and `build-info.json` identify the installed image;
  `/usr/share/tabletos/version` stays at 0.4.0 for old OTA and boot tools.
- `common/tablet-shell/VERSION` and `/usr/share/tabletos/shell-version` identify
  the independently upgradable OTA package. Updating the shell does not change the image identity.
- Installer `0.5.3` accepts new image tags as well as legacy v0.4.0 tags.
  The existing raw filename and manifest `systemVersion` field still describe the compatible
  disk format. New manifests and release indices include a `build` object.

For example, build 42 attempt 1 produces `TabletOS-Miix300-v0.5.3-build42-a1-SD-QEMU-TESTED`.
The public release title and image metadata use the same build number and attempt.
GitHub increments run_number for each new run of the workflow; retrying the same run
increments run_attempt instead. The metadata also includes the full commit SHA and run ID.
All three QEMU checks and existing integrity checks remain required before publication.
The Windows and OTA workflows also display their own GitHub build numbers.

The actual GitHub build number is assigned in CI. Neither QEMU image generation
nor the native Windows EXE nor physical tablet operation is proven by the local source tests.
