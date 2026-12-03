# TabletOS v0.5.1 — development preview

## Update from v0.5

Run `bash Update-TabletOS-v0.5.1.sh` from Termux. The updater verifies its
embedded patch, checks the repository and clean working tree, tests, commits
and pushes to main. It needs the existing authenticated GitHub CLI for pushing
workflow changes. It never uses a forced push or resets user changes.

## Windows installation

After both workflows pass, open https://github.com/rocky57/TabletOS/releases
and download the 0.5.1 EXE for the **Windows** architecture (x86 or x64).
Keep a copy of the old Ubuntu SD and back up the ESP. Run as administrator.
Download latest now uses public Releases with no token. The system image
compatibility version stays 0.4.0; installer and launcher are 0.5.1. The
published ZIP parts are assembled and hashed during download. The image is
not decompressed a second time before writing. The
installer also accepts a previously downloaded compatible artifact ZIP.

If the old EXE says Volume lock failed, stop and close applications using the
card. Place the ZIP on a different drive. The new installer logs the volume
and Win32 error and retries transient errors; it never ignores a failed lock.
A target with no partitions is handled using the complete storage enumeration
and the native volume GUID/physical extent map. The full-image prescan is
optional; normal writing streams SHA256/GPT/ext4 verification and performs a
read-back afterwards. A corrupted local ZIP can leave an incomplete card.
Check SD access is a read-only diagnostic. For incompatible drivers, Export IMG
for Rufus produces a checked file; use Rufus or another independent raw image
writer on a **spare** SD. Select the original ZIP when adding the rEFInd entry.
Do not boot the written card before rEFInd verifies its root hash. Do not format
Linux partitions when Windows asks. Internal EFI changes remain restricted to
Miix 300-10IBY, with backups, space checks and confirmation.

## Shell

A lightweight GTK launcher gains clock, memory/battery indicators, responsive
large tiles, Wi-Fi/Bluetooth/settings links and local hardware diagnostics.
The OS adds an XDG autostart entry that can be disabled from the launcher. Phosh
remains the session and compositor; real autostart and touch need device tests.
Streaming shortcuts are browser links, not native Netflix/YouTube clients.

## SD workflow changes after v0.5

- A blank RAW/GPT/MBR card does not need to be initialized or formatted. A
  missing target partition is not a storage provider failure. Native volume
  discovery still runs independently, and all mapped volumes must lock.
- `Write SD (verify during write)` avoids the previous automatic prescan.
  The full manual verification button is optional; the written bytes are
  still read back. Keep the existing compatible ZIP to avoid another download.
- New packaged Windows tests simulate missing partitions, storage provider
  failures, native-only volumes, spanned volumes and truncated extent replies.
  They do not operate on a real disk.

## Test limitations

CI separately builds/tests the EXEs and QEMU boots the system. Public releases
are drafted and only published after required tests and uploads succeed. The
EXEs remain unsigned. Actual Windows storage IO, display, touch, Wi-Fi, camera
and multimedia hardware acceleration need physical tests. Camera patches and
M10 boot/flash support are unchanged. ARM64 rootfs is not flashable.
