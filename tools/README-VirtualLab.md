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

## Windows (PowerShell from repository root)

Install Python, QEMU and zstd, and obtain a matching IA32 OVMF CODE/VARS pair
from a trusted distributor. Add QEMU and zstd to PATH. If QEMU is installed in
`Program Files\qemu`, the script also checks that location. Reopen PowerShell
after PATH changes. Do not substitute x64 firmware.

```powershell
python tools/TabletOS-VirtualLab.py C:\TabletOS\TabletOS-Miix-download.json --firmware C:\OVMF\OVMF32_CODE_4M.fd --vars C:\OVMF\OVMF32_VARS_4M.fd
```

The input can also be the joined `TabletOS-Miix.zip`, raw `.img`, or `.img.zst`.
For JSON input, put all release ZIP parts alongside the index. Every part and the
joined ZIP are checked against the index's SHA-256, and the compressed image
against its Windows installer manifest (when present). These checks detect
corruption, not an untrusted release source. Use assets from the intended build.

## Linux (Debian/Ubuntu, from repository root)

```bash
sudo apt-get update
sudo apt-get install python3 qemu-system-x86 qemu-utils ovmf-ia32 zstd
python3 tools/TabletOS-VirtualLab.py /path/to/TabletOS-Miix.zip
```

Package names and firmware paths depend on the distribution. If auto-detection
fails, use `--firmware /path/to/OVMF32_CODE_4M.fd --vars /path/to/OVMF32_VARS_4M.fd`.
For a trusted combined IA32 OVMF firmware, use `--firmware /path/to/OVMF32.fd`
without `--vars`. Firmware bitness is the caller's responsibility when supplying
an explicit path. Host Linux KVM is optional (`--accel kvm` on x86-64 with KVM
permissions); TCG is the cross-platform default. A desktop window requires a
QEMU display backend; use `--headless` on a server.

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

For the 0.6.1 performance image, `PASS` requires the exact kernel version
`6.12.120-tabletos-miix-p1`, the existing `TABLETOS_BOOT_OK` marker, and a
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
artifact even if the lab fails. The additional screenshot step is advisory
(non-blocking); it does not relax the existing boot gates. Download the artifact
and inspect `screen.png` and `report.json`. For the Performance Center, open
**Wydajnosc / Performance Center** in the VM manually and leave its window open
until the final capture. No screenshot is simulated or generated in advance.

Run portable tests without QEMU: `python3 tests/test-virtual-lab.py`.
