# TabletOS BIOS v0.1 — Camera & SD Edition (research)

Target: Lenovo Miix 300-10IBY / 80NR, Insyde DACN25WW, 32-bit UEFI.

## Status: OFFLINE ONLY — NOT FLASHABLE

This module extracts the exact supplied Lenovo update package without executing it, identifies its authenticated-update PE wrapper and its LZMA-compressed DXE region, and constructs a research-only modification of the SetupUtility IFR standard default flags. It is not a BIOS update installer. No firmware or UEFI variables are written by these scripts. Never flash or execute any file with `NOT-FLASHABLE` in its name.

The PE wrapper contains a 1,416-byte WIN_CERTIFICATE directory; the OEM updater configuration says `SecureUpdate: viaESP=1`. The certificate's presence is verified structurally, not cryptographically. A modified capsule is not generated. The legitimate method of accepting a modified update has not been established. A raw SPI backup from this physical device and a verified recovery route are still missing. A matching read pair is necessary but not sufficient to establish complete coverage of the SPI device.

## Exact changes

| IFR setting | Setup offset (payload, not file) | Original standard default | Research default |
|---|---|---|---|
| Lenovo Fast Boot | 0x21c | 1 | 0 |
| ISP PCI Device Selection | 0x12b | 1 | 2 |

Four option-flag bytes change inside SetupUtility: 0x19e17, 0x19e1e, 0x1d0a8, 0x1d0af. Original module size 225696 bytes. The exact four-byte diff is independently validated and every other byte of the decoded DXE section is preserved. The FFS header checksum and FV header checksum are verified; the file uses fixed 0xAA data-checksum policy. No changes to Windows, rEFInd, boot order, Secure Boot, storage, EC or power management.

**Important limits:** IFR defaults do not necessarily override existing NVRAM or factory default stores. The ISP form declares a 530-byte varstore, whereas the previously supplied live payload was 700 bytes. Its offsets must not be used as raw firmware offsets. No physical SD boot or camera operation has been verified. AtomISP and appropriate sensor drivers/firmware are still required.

## Run on Manjaro, Debian or Termux (offline, no root)

Requires Python 3 and system libarchive with RAR support. Termux: `pkg install python libarchive`; Manjaro: `sudo pacman -S --needed python libarchive`. On Android allow Termux storage access if necessary. Keep Lenovo's original `dan25ww.exe` outside the repo. Use the exact original file (SHA256 `73aa4c485fca2bf903473fa5231fdca8da434f90767e140c33c9ccdee9535b27`).

From the repository root:

```sh
bash firmware/lenovo-miix-300/prepare.sh ~/storage/downloads/dan25ww.exe "$HOME/miix-bios-research"
python3 firmware/lenovo-miix-300/test-bios.py "$HOME/miix-bios-research/original/bios.original.bin"
```

Optional: append the path to your existing `setup.bin` to `prepare.sh` to include the read-only configuration report. All outputs go into a new directory outside the repo. This refuses unknown firmware hashes and existing output directories. Do not commit proprietary firmware or device-specific backups.

## Backup on the actual tablet

Copy `backup.sh` onto the running Miix. The default makes a read-only Setup backup and captures EFI boot entries and storage/PCI information:

```sh
sudo bash backup.sh "$HOME/miix-firmware-backup"
```

For an explicit SPI read attempt only, install your distribution's `flashrom` and use a NEW output path:

```sh
sudo bash backup.sh "$HOME/miix-spi-backup" --read-spi
```

It invokes only `flashrom -p internal -r`, twice, and compares the results. If flashrom refuses laptop access or cannot read the SPI regions, do not force it. Use an appropriately voltage-matched external SPI reader/programmer and verify complete reads instead. Device-specific flash images may contain identifiers and private data; store copies off the tablet, do not upload publicly. The scripts do not install firmware and do not provide a flash command.

## Next gate

Identify actual SPI chip, capacity and flash descriptor/region coverage, preserve full original firmware, and establish recovery from an external verified image. Then study how firmware consumes its default stores, how to preserve device-specific regions and whether a legitimate authenticated update/recovery mechanism supports the intended change. A successful capsule rebuild alone would not demonstrate that the tablet will boot or use the intended defaults.

Do not flash the research output. Do not bypass update signature checks or laptop safety interlocks. This module is separate from all OS OTA and boot installer workflows.
