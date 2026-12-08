#!/usr/bin/env bash
# Install a separate camera kernel on the existing SD root, no firmware/EFI writes.
set -Eeuo pipefail
export LC_ALL=C
fail(){ printf 'STOP: %s\n' "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail 'Uruchom przez sudo bash.'
[[ $(cat /sys/class/dmi/id/product_name) == 80NR && $(cat /sys/class/dmi/id/bios_version) == DACN25WW ]] || fail 'Wymagany Miix 80NR / DACN25WW.'
[[ $(cat /sys/firmware/efi/fw_platform_size) == 32 ]] || fail 'Wymagany 32-bit EFI.'
for x in python3 zstd mkinitramfs lsinitramfs depmod sha256sum modinfo; do command -v "$x" >/dev/null || fail "Brak $x"; done
payload=$(realpath "${1:-$(dirname -- "$0")}")
v=6.12.120-tabletos-miix-p2-camera
[[ -f $payload/kernel.tar.zst && -f $payload/kernel-release.txt && -f $payload/SHA256SUMS ]] || fail 'Podaj katalog wypakowanego artefaktu miix-camera-kernel.'
[[ $(cat "$payload/kernel-release.txt") == "$v" ]] || fail 'Nieoczekiwana wersja.'
# Require exactly the expected manifest entries; no absolute or parent paths.
python3 - "$payload" <<'PY'
import hashlib,re,pathlib,sys
p=pathlib.Path(sys.argv[1]); rows=(p/'SHA256SUMS').read_text().splitlines(); expected={'kernel.tar.zst','kernel-release.txt'}; seen=set()
for row in rows:
    m=re.fullmatch(r'([0-9a-f]{64}) [ *](kernel\.tar\.zst|kernel-release\.txt)',row)
    assert m and m[2] not in seen,'Bad manifest'
    f=p/m[2]; assert f.is_file() and not f.is_symlink()
    with f.open('rb') as stream: assert hashlib.file_digest(stream,'sha256').hexdigest()==m[1],f'Bad SHA256 {f}'
    seen.add(m[2])
assert seen==expected
PY
root=$(readlink -f "$(findmnt -nro SOURCE --mountpoint /)")
[[ $root =~ ^/dev/mmcblk[0-9]+p[0-9]+$ && -b $root ]] || fail 'Root nie jest na SD.'
disk=$(lsblk -ndo PKNAME "$root")
[[ $(cat "/sys/class/block/$disk/device/type") == SD ]] || fail 'Nie wolno instalowac kernela na eMMC.'
[[ $(readlink -f "$(findmnt -nro SOURCE --target /boot)") == "$root" && $(readlink -f "$(findmnt -nro SOURCE --target /lib/modules)") == "$root" ]] || fail '/boot lub modules nie leza na SD root.'
[[ -f /usr/share/tabletos/image-version ]] || fail 'Nie znaleziono TabletOS.'
if [[ -s /boot/vmlinuz-$v && -s /boot/initrd.img-$v && -d /lib/modules/$v ]]; then
  modinfo -k "$v" atomisp >/dev/null || fail 'Istniejacy kernel nie ma AtomISP.'
  echo 'Kernel kamery juz zainstalowany. Stary kernel pozostaje.'
  exit 0
fi
for p in "/lib/modules/$v" /boot/{vmlinuz,initrd.img,config,System.map}-"$v"; do [[ ! -e $p ]] || fail "Istnieje niekompletny plik $p. Nie nadpisuje."; done
free=$(df -B1 --output=avail / | tail -1 | tr -d ' '); (( free >= 1500*1024*1024 )) || fail 'Wymagane co najmniej 1.5 GiB wolnego miejsca na root SD.'
work=$(mktemp -d /var/tmp/tabletos-camera.XXXXXX); created=0
cleanup(){ rc=$?; if (( rc != 0 && created )); then rm -rf -- "/lib/modules/$v" /boot/{vmlinuz,initrd.img,config,System.map}-"$v"; fi; rm -rf -- "$work"; }
trap cleanup EXIT
# Unpack only safe regular members/directories of the exact camera kernel ABI.
zstd -dc "$payload/kernel.tar.zst" | python3 -c '
import sys,tarfile,pathlib,os
out=pathlib.Path(sys.argv[1]); v=sys.argv[2]; seen=set()
with tarfile.open(fileobj=sys.stdin.buffer,mode="r|") as t:
    for m in t:
        name=m.name.removeprefix("./").rstrip("/"); p=pathlib.PurePosixPath(name)
        assert name and not p.is_absolute() and ".." not in p.parts and name not in seen,name
        assert name in ("boot","lib","lib/modules","lib/modules/"+v) or name in ("boot/vmlinuz-"+v,"boot/System.map-"+v,"boot/config-"+v) or name.startswith("lib/modules/"+v+"/"),name
        assert m.isdir() or m.isfile(),name
        seen.add(name); dest=out.joinpath(*p.parts)
        if m.isdir(): dest.mkdir(parents=True,exist_ok=True)
        else:
            dest.parent.mkdir(parents=True,exist_ok=True)
            with t.extractfile(m) as a, dest.open("xb") as b:
                import shutil; shutil.copyfileobj(a,b)
            dest.chmod(m.mode & 0o777)
' "$work" "$v"
for f in vmlinuz System.map config; do [[ -s $work/boot/$f-$v ]] || fail "Brak $f"; done
for opt in CONFIG_INTEL_ATOMISP=y CONFIG_VIDEO_ATOMISP=m CONFIG_VIDEO_OV5648=m CONFIG_EFI_MIXED=y CONFIG_EFI_STUB=y; do grep -qxF "$opt" "$work/boot/config-$v" || fail "Brak $opt"; done
[[ -d $work/lib/modules/$v ]] || fail 'Brak modulow kernela.'
created=1
cp -a "$work/lib/modules/$v" /lib/modules/
for f in vmlinuz System.map config; do install -m644 "$work/boot/$f-$v" "/boot/$f-$v"; done
depmod "$v"
modinfo -k "$v" atomisp >/dev/null
# A private initramfs config keeps the running kernel and global config untouched.
cp -a /etc/initramfs-tools "$work/initramfs-conf"
for m in mmc_core mmc_block sdhci sdhci_acpi sdhci_pci ext4 pwm_lpss_platform; do
  if modinfo -k "$v" "$m" >/dev/null 2>&1; then grep -qxF "$m" "$work/initramfs-conf/modules" || echo "$m" >> "$work/initramfs-conf/modules"; fi
done
mkinitramfs -d "$work/initramfs-conf" -o "$work/initrd.img-$v" "$v"
lsinitramfs "$work/initrd.img-$v" > "$work/initrd-files.txt"
for pair in 'CONFIG_MMC mmc_core' 'CONFIG_MMC_BLOCK mmc_block' 'CONFIG_MMC_SDHCI sdhci' 'CONFIG_MMC_SDHCI_ACPI sdhci_acpi' 'CONFIG_MMC_SDHCI_PCI sdhci_pci' 'CONFIG_EXT4_FS ext4'; do
  read -r cfg m <<< "$pair"
  if grep -qx "$cfg=y" "/boot/config-$v"; then continue; fi
  grep -qx "$cfg=m" "/boot/config-$v" || fail "Brak $cfg"
  grep -Eq "(^|/)($m|${m//_/-})\\.ko(\\.(xz|zst|gz))?$" "$work/initrd-files.txt" || fail "Brak $m w initramfs"
done
install -m644 "$work/initrd.img-$v" "/boot/initrd.img-$v"
sync; created=0
printf '\nOK: zainstalowano %s obok %s.\n' "$v" "$(uname -r)"
cat <<'EOF'
Nie zmieniono EFI, BootOrder, rEFInd ani starego kernela.
Aby dodac nowy kernel do dzialajacego Split Boot:
  sudo tabletos-sync-boot --running --apply
Potwierdz INSTALL. Stary slot pozostaje, o ile jest miejsce na ESP.
Albo odswiez loader na SD przez BIOS Utility 1.4 (akcja sd).
Po uruchomieniu nowego kernela: sudo modprobe atomisp; sudo dmesg | grep -Ei 'atomisp|ipu|shisp|2056|5648'
Firmware Bay Trail shisp_2400b0_v21.bin nie jest dolaczone. Sensory HM2056/OV5648 nie sa potwierdzone jako wspierane przez IPU bridge.
EOF
