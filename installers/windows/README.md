# TabletOS Windows Installer v0.5.9 (development preview)

Windows installer component 0.5.9; image format remains 0.4.0 (image release 0.5.3) (Debian 13, Phosh,
packaged kernel, split-boot). The monorepo's existing workflows and Linux installer
remain available. No change to Android images or camera drivers. Requires a NEW
successful `build-system.yml` run containing `WINDOWS-INSTALLER.json` after the
three QEMU tests. Older artifacts without that manifest are rejected.

## Windows

Download the corresponding artifact from `build-windows-installer.yml`:
`TabletOS-Installer-v0.5.9-win-x64` for 64-bit Windows or
`TabletOS-Installer-v0.5.9-win-x86` for 32-bit Windows (check Settings > System > About,
not the UEFI bitness). Extract the ZIP. `TabletOS-Installer.exe` is a self-contained
.NET 10 WinForms application; no WSL or Linux required. Windows 10 support for modern
.NET depends on the Windows release (supported LTSC/Enterprise releases; other builds
may run but are not supported). The EXE is unsigned, not yet tested on the physical
Miix. Verify the SHA256 from the exact trusted Actions run; do not disable security
software or Secure Boot to bypass warnings. Right-click > Run as administrator for
storage actions. Make a separate backup of important data and the whole existing ESP.

1. Download the EXE from public GitHub Releases (or the matching CI artifact).
   Use Refresh latest versions (also runs at startup), select the desired channel
   and release, and click Download selected. Performance / Aurora is the default.
   Classic is an explicit choice; there is no silent fallback. The list includes
   published previews, not drafts or unfinished builds. The installer downloads
   the indexed parts without login or token, verifies each
   part and the assembled ZIP during download, then parses the manifest. No
   automatic full-image decompression before writing.
   You can also select a compatible local Actions ZIP. Keep the ZIP on a drive
   other than the SD you are writing. The CI publication job uses its built-in
   GITHUB_TOKEN; end users do not need one. Older v0.5 manifests remain compatible.
2. Insert a SPARE SD through a USB reader. Use Refresh disks and explicitly select
   the correct card. Disconnect other removable disks. Only USB/SD with 512-byte
   logical sectors are eligible, never MMC/eMMC, NVMe, system/boot/pagefile disks.
   If the reader is not exposed by Windows Storage cmdlets, use a supported USB reader.
3. Click Write SD (verify during write). Verify package is optional and is never
   automatically repeated. Inspect the disk number, name, size and serial. Type the exact erase
   phrase. This destroys all previous partitions and data on that card. The program
   cross-checks the native Windows volume map, locks/dismounts actual volumes,
   checks disk identity again, streams the image with SHA256/GPT/ext4 checks,
   flushes and hashes the entire written image. Empty cards are supported when
   the native volume map confirms no Windows volumes. A corrupt local ZIP can
   be detected after writing has started; the spare card then needs rewriting. Never remove the card mid-write.
   If volume locking fails, inspect the logged Win32 code and volume GUID. Close
   Explorer or other programs; transient errors are retried up to 12 times.
   The installer will not force dismount or bypass a lock. Check SD access is
   read-only and does not guarantee a write lock. If the driver still rejects
   the lock, use Export IMG for Rufus to create a checked raw image file on a
   different drive, and use an independent writer with the spare SD. A failed/interrupted write leaves an incomplete card.
   Do not boot it. Do not accept Windows prompts to format unknown Linux partitions.
   No automatic expansion: extra capacity is left unused; GPT may need its backup
   header relocated when expanding later. This does not claim secure wiping.
4. On the Miix itself running Windows, insert the newly written card via USB reader
   (or built-in SD if reported as eligible) and select the SAME ZIP. Click Add to
   Miix rEFInd. The program validates the small boot kit, not the compressed image, and opens the physical disk read-only without locking/dismounting its volumes,
   then reads only GPT and root UUID metadata from the selected SD. It no longer
   hashes the entire EXT4 partition at this stage. Use the same ZIP as the
   successfully written card; matching metadata does not prove that the filesystem
   or its kernel modules are intact. Write SD still performs full read-back. It restricts installation
   to the detected Lenovo Miix 300-10IBY with Secure Boot already off, checks the
   system ESP, existing rEFInd IA32, Ubuntu and Microsoft folders and free space.
   After confirmation it adds only a versioned EFI/TabletOS slot and manual
   rEFInd stanza, preserving old entries, backup on ESP and under
   %LOCALAPPDATA%/TabletOS/Recovery. No NVRAM/BootOrder changes. It never deletes
   old slots. Copy the backup outside the device. If the Windows DMI/ESP/SD checks
   cannot pass, use the existing Linux `Install-TabletOS-Miix.sh` instead; don't
   bypass the safeguards. If Windows sees no SD until a USB reader is used, use one.
5. Shut down completely, move the new SD to the Miix card slot, start rEFInd and
   choose TabletOS. Preserve the old Ubuntu SD. Restore the saved rEFInd config if
   the new entry fails; do not remove Windows/Ubuntu files. QEMU verifies the
   split-boot mechanism, not this physical tablet.

The manifest hashes are integrity checks, not a publisher signature. Only use the
artifact or release from the trusted repository and reviewed workflow. The installer does not
handle Windows Secure Boot signing or firmware changes. The first Windows version
has no OTA, SD resize, automated firmware changes or Android flashing.

## M10 / TB-X505F

Use the M10 tab. Download official Android SDK platform-tools from the linked
Google page; extract and select the folder. ADB/Fastboot detection, build props,
bootloader state and version diagnostics only. ADB needs USB debugging and explicit
approval on the tablet. Drivers may be required on Windows. The rootfs remains
NOT BOOTABLE and the reference kernels NOT FLASHABLE. No unlock/reboot/flash commands.
Do not share serials or other identifiers from diagnostics publicly.

## Testing

CI builds both win-x64 and win-x86 and executes the packaged EXE's `--self-test`
branch (no physical device access) before publication. Python tests check manifest
creation, root UUID binding, and workflow wiring. The Windows raw-write and EFI
paths require manual integration testing on spare hardware. No production guarantee.

## Windows 0.5.2: Win32 87 raw-read fix

The installer now uses a reusable page-aligned native buffer for raw disk reads
and writes. Small GPT/EXT4 reads use bounded 4 KiB windows; the verifier hashes
only the requested bytes. Win32 87 may trigger smaller 64 KiB reads or an exact
logical-sector retry. Persistent errors still stop installation before any EFI
changes. Check SD access now performs an actual read of the first 4096 bytes.
The log shows failed offsets and transfer lengths. This is a Windows installer
update only: the existing 0.4.0 manifest-compatible ZIP and previously correctly
written spare SD can be reused. Try Add to Miix rEFInd first; do not rewrite the
card unless verification shows it is incomplete or does not match the ZIP.
If direct physical reads remain unsupported, try an external USB card reader or
the Linux installer from your existing Ubuntu. No integrity or disk-identity
checks have been removed.

## Windows installer 0.5.3: hidden system EFI mount fix

If `Add to Miix rEFInd` reaches `SD root verified` then fails with
`No MSFT_Partition objects found ... DriveLetter ... Z`, do not write the SD
again. The installer used a Storage-provider drive-letter lookup on a hidden
ESP, which may not be visible there even after `mountvol /s`. Version 0.5.3
queries the actual mounted volume's physical disk extent with Win32 and matches
its disk and byte offset against the partition table, without requiring a drive
letter in the Storage provider. It verifies the GPT EFI type, system flags,
internal bus, size, offset, and separation from the selected SD. It repeats
identity checks after confirmation. No safety gate has been removed. On any
unresolved identity mismatch, no EFI files are written; use the Linux installer
from the existing Ubuntu if the Windows driver cannot return the extent.

The old 0.4.0 image/ZIP format remains supported; new image releases and OTA
packages are 0.5.3 with explicit image build metadata. Use the same previously
verified ZIP and SD if repairing rEFInd. The installer still verifies the root
partition before changing EFI. See docs/TABLETOS-v0.5.3.md.

## Windows installer 0.5.4: Miix eMMC reported as SD

Some Miix 300-10IBY Windows drivers report both internal eMMC and removable microSD as SD. The internal system ESP is accepted for rEFInd file installation only after matching the physical extent, GPT type, system/boot flags and the disk containing the running Windows volume. USB, unknown buses, other disks and read-only/offline disks remain rejected. The raw-image write eligibility rules are unchanged. EFI identity, existing bootloader and available space are checked first. Add to Miix rEFInd performs only a fast GPT and UUID check (2048 logical bytes, a few aligned reads), repeated after confirmation. It does not hash the EXT4 partition. Full write/read-back checks remain mandatory for new card writes. This trades re-verification of SD contents for speed; it does not certify the current filesystem or its kernel modules. No change to the Linux image, OTA or kernel; use the existing matching ZIP and card.


## Windows installer 0.5.5: native Windows/EFI identity and public installer updates

0.5.4 still required all three Storage-provider system/boot flags. Those flags can be incomplete on older Windows eMMC drivers. 0.5.5 resolves the active ESP using `mountvol /s`, maps both that volume and the running Windows volume via the native volume-extent IOCTL, then cross-checks the Storage-provider disk number, GPT EFI type, byte offset and size. The extents must be on the same physical disk, not overlap, and not be on the selected spare card. The exact model, Secure Boot disabled, expected rEFInd IA32/Windows/Ubuntu boot files, free space, writable/online disk and configuration backup still apply. The SD/MMC bus restriction is retained, except that an unknown/empty bus is accepted only with the known 1 MiB offset / 260 MiB Miix geometry and all other independent checks. Raw-image write protection is unchanged. Flags and both native extents are logged before any ESP file write. If a check fails, the specific reason appears in the log. This is a targeted fix for a suspected source of the recurring error, not a confirmed hardware result.

Use **Refresh disks**, select the already-written spare microSD, then **Check Miix EFI** to test the EFI identity without needing a system ZIP or reading the SD filesystem. It temporarily mounts the ESP, performs checks, and removes that temporary mount; it does not change SD data or ESP files. On success, use the same matching ZIP and **Add to Miix rEFInd**. Only the quick GPT/root UUID check is performed; no full EXT4 scan. Do not write the SD again just to fix EFI.

**Check installer update** looks for a newer published installer release in the public `rocky57/TabletOS` repository (including tested prereleases). It selects the Windows architecture, checks file size and SHA256 against `SHA256SUMS` and the GitHub asset digest when available, verifies PE architecture, and saves a new EXE. Same/older versions, incorrect architecture, missing/duplicate checksum and partial downloads are rejected. Close the old installer and run the new file manually; the running EXE is never replaced or launched automatically. The installer is unsigned, and HTTPS and release checksums are not an independent publisher signature. This update feature does not update the Linux image or modify EFI. The system version and existing Linux OTA remain 0.5.3.

Windows CI must compile both EXEs and pass the packaged self-tests before publication. Physical Miix testing is still required.

## Windows installer 0.5.6: short rEFInd compatibility path

For an existing, matching SD, run Add to Miix rEFInd again. The installer preserves the old boot kit and entry and adds a separately verified copy of the same IA32 GRUB binary at `EFI/TOSBOOT/<8-hex>.EFI`. This keeps the original embedded GRUB paths and does not duplicate the kernel or initramfs. The new manual menu entry selects the actual ESP GPT partition GUID when Storage exposes it, or defaults to rEFInd's own volume when unavailable. The short alias is never overwritten if its contents differ. No SD writes, no full EXT4 scan, and no new NVRAM entry. Select **TabletOS Miix (compat ...)** in rEFInd. This is a compatibility workaround, not a confirmed root cause or hardware fix. If it still fails, report the exact rEFInd menu entry and error; the existing Windows and Ubuntu remain untouched. Windows compilation and physical-device tests are required.

## Windows installer 0.5.7: boot repair
For the existing matching SD and ZIP, use **Add / Repair TabletOS Boot**. The repair uses `EFI/TOSBOOT/R<7-hex>.EFI` and the GPT ESP GUID when available, removes only exact legacy/compatibility stanzas for this slot, and keeps other OS entries and backups. It tolerates a missing or invalid original GRUB when the remaining slot files match the ZIP. A damaged or colliding repair alias is rejected rather than overwritten. Full SD rewrite is unnecessary. The image remains 0.5.3. CI adds a real IA32 rEFInd chainloading smoke test using an equivalent generated menu stanza. Physical testing is still required.

## Windows installer 0.5.8: EFI space recovery
Close all other installer instances. With the matching SD selected, use **Check Miix EFI** to inspect space and SHA256-identical files; **Recover EFI space** archives abandoned `.stage-YYYYMMDDTHHMMSS-xxxxxxxx` directories on the Windows system volume before removing them. Only known flat staging files older than ten minutes are eligible. Active rEFInd includes, config references, unknown entries and reparse points block recovery or cause the candidate to be skipped. No committed boot slot, TOSBOOT alias or other OS file is removed by recovery. A space shortage during **Add / Repair TabletOS Boot** offers the same explicit confirmation, then rechecks actual free space. Incomplete staging from the current invocation is cleaned in `finally`. Retain the verified backup until physical boot succeeds. Duplicate reporting is diagnostic only; a matching hash does not establish that a loader is unused.

## Windows installer 0.5.9: safe cancellation

`Cancel / Stop` stays available while a worker is running. Clicking the window
close button also requests cancellation and closes the window once the worker
has completed cleanup. Downloads, hash/copy loops, child diagnostic commands
and volume lock retries observe the request. HTTP header/list requests and
individual body reads have a 60-second timeout. Interrupted downloads or
exports delete their temporary file; they do not publish an incomplete result.
A cancelled SD write/read-back requires a complete rewrite and verification.
Do not unplug the card while stopping. EFI mount/unmount and final config
commit/rollback are protected from cancellation; recovery deletion completes
after all backups have been verified. A completed immutable boot slot may be
retained for reuse, even if cancellation occurs before the rEFInd config
commit. A stuck Windows storage driver, kernel I/O or flush cannot be safely
forced to return; cancellation is cooperative, not a hard process kill.
Existing disk identity, volume lock and EFI safeguards remain mandatory.


## Windows installer 0.5.10: verified EFI transaction completion

On a physical Miix, the old installer left `.stage-*` boot files, a staged
TOSBOOT alias and `refind.conf.tabletos-new-*` without the final names. A
manual repair promoted the verified files and wrote `refind.conf` directly;
GRUB 2.12 then started. This update transfers that procedure into **Add /
Repair TabletOS Boot**. The exact cause of the earlier incomplete commit is
not established.

Close older installers. Select the same matching ZIP and already correctly
written SD card. A fully staged kit reserves 1 MiB for config/metadata; fresh
payloads retain the 12 MiB reserve. The installer checks the internal ESP identity and card UUID,
validates the package boot kit, and reuses an unambiguous complete staged kit
and alias only when their sizes, SHA256 and IA32 loader match the ZIP. A
missing active config can be recovered only from a prior prepared/backup
pair with unambiguous contents whose generated entry matches the selected slot and ESP. Otherwise restore
a known working config manually; it does not guess. Existing conflicting
committed files are refused, not overwritten. A verified Windows-volume backup
of every kit file, alias, original and prepared config is kept before promotion.
The active config is written last via FileStream and Flush(true), with read-back
and best-effort rollback on error, not File.Move(overwrite). A native volume
flush is attempted; a driver denial is logged. The temporary mount point is
removed and recreated and the ESP identity and all final SHA256 values checked
again. Only then is COMMITTED FILES VERIFIED logged. This is not a power-loss
atomic guarantee: the Windows backup remains essential. Pending complete files
are retained on cancellation or failure, incomplete newly written files cleaned.
Windows/Ubuntu bootloaders, NVRAM, the SD contents and Linux image are unchanged.
No new SD write is necessary for the matching existing card. Check Miix EFI
reports missing config and recovery candidates; Recover EFI space refuses to
clean without an active config. Safe Cancel remains cooperative. The packaged
EXE self-tests use temporary directories, not a physical FAT32 ESP. Physical
boot and durability tests of this C# implementation still required.

## Windows 0.5.12: public image catalogue

The installer and image versions are separate. On startup and Refresh latest
versions, the catalogue shows the highest published version and run/attempt
for both Performance/Aurora and Classic. It supports both `miix-performance-v`
and `miix-v` tags, sorted by version, run ID and attempt. Select All published
Miix releases to choose an older image explicitly. No draft, incomplete asset
listing or unrelated installer/OTA release is offered. A missing Performance
release is reported; Classic is never chosen silently. The listing is based
on uploaded assets; the manifest is fetched and verified against the exact
selected tag and asset sizes/digests before downloading the ZIP. A failed
manifest check stops the download rather than silently switching release.
The confirmation shows image version, build number, attempt, date, size and
preview status. The saved ZIP name includes the exact tag. Local ZIPs show
their actual manifest identity. A failed online check does not prevent local
installation. No authentication or changes to raw disk/EFI safeguards.

## Unified package (installer 0.5.12)

Use **Open package / parts...** with the same complete ZIP, download JSON, or
numbered ZIP part used by Virtual Lab. JSON and all parts must be together.
Choose a destination for the assembled ZIP. Each part and the assembled ZIP
are SHA-256 checked, and its manifest must match the index build identity.
An existing matching ZIP is reused; a conflicting ZIP is refused, never
overwritten. This operation is cancellable and does not access SD/EFI.
The downloaded ZIP can be opened directly by Virtual Lab, no IMG export
required. All physical disk and EFI checks are unchanged.

### Run the same package in QEMU
Open/download a package once, then use **Run in QEMU** in a non-elevated installer. Python 3.9+ and QEMU must be installed. The EXE embeds the same Virtual Lab Python source used in CI; no separate checkout or Python script download is required. Optional custom QEMU directory. VM writes a temporary QCOW2 overlay only; Cancel / Stop terminates the VM process tree and may leave temporary files on forced cancellation. The image is unchanged. Diagnostics in `%LOCALAPPDATA%/TabletOS/VM-results`. Reopen as administrator only for SD/EFI operations.


## Windows Manager 0.5.13: replace existing TabletOS boot kit

On the physical Miix, use **Write SD** and then **Add / Repair TabletOS Boot**
with the SAME verified package and card. Existing rEFInd, Windows and Ubuntu
are retained. The installer will offer **Replace existing TabletOS boot?**
when it can identify obsolete complete installer-generated boot kits. It
validates the old slot name against the SHA256 of kernel and initramfs,
checks the GRUB hash and PE32 IA32 header and verifies known TOSBOOT copies.
It removes only exact generated rEFInd stanzas for those slots; custom,
modified, unknown, colliding or externally referenced slots/aliases stay.
EFI configuration files and firmware entries are inspected for references.
An include directive or failed inspection disables automatic replacement.
Recover EFI space remains stage-only. A verified pending stage takes
precedence: finish that transaction first and run Add / Repair once more.

The confirmation shows current free space, reclaimable logical bytes and
required space including reserve. Both new and old files plus original,
interim and final configs are saved and SHA256-checked on the running Windows
volume in `C:\TabletOS-Replacement-<stamp>` (drive may differ). No deletion
until the backup and disk/card identity checks pass. Cancel is available
before commit; during deletion/copy/rollback it is deferred. After freeing
space, the installer measures actual free space again, copies the new kit,
writes refind.conf last, flushes and remounts the ESP, and verifies all
new files and removal of the archived paths. A normal exception triggers
rollback from the Windows backup; on success, the old files are archived,
not retained on the ESP. Unknown files may mean more than one kit remains.

If you want to return to an earlier release, select its original ZIP and
matching old SD, then use Add / Repair to replace the current boot kit.
The archived directory includes `transaction.json`, `old/`, `new/` and
config backups for manual recovery. A sudden power failure is not atomic;
if `committed.txt` or `rolled-back.txt` is absent after an interrupted
operation, do not boot TabletOS until you have verified/recovered EFI.
Do not manually delete the archives until the new build boots. No changes
to the SD during EFI replacement, no NVRAM writes, and no partition resize.
Packaged self-tests exercise success and rollback in temporary directories;
physical FAT32/SD operation still requires testing.

## Windows installer 0.5.14: explicit Forky catalogue

Use the Forky 0.7+ (experimental) channel to select a published Debian Forky
image. Performance / Aurora remains the default; Classic, Performance and
Forky never silently fall back to another channel. All published Miix releases
includes the three channels. The exact selected release index, build identity
and ZIP part hashes are still mandatory. Forky is a fresh image, not an OTA
upgrade of Trixie. Use a spare SD. The existing Virtual Lab automatic catalogue
remains Stable-only; the verified local ZIP works with Virtual Lab. No change
to raw-disk writes, EFI, kernel or the existing Linux image format.
