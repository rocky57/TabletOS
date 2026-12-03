#!/usr/bin/env bash
# TabletOS v0.4: install only boot files into the existing Miix ESP.
# No partitioning, formatting, grub-install, NVRAM writes or changes to Ubuntu/Windows.
set -Eeuo pipefail
export LC_ALL=C
fail(){ printf 'BLAD: %s\n' "$*" >&2; exit 1; }
need(){ for x in "$@"; do command -v "$x" >/dev/null || fail "Brak narzedzia: $x"; done; }
valid_uuid(){ [[ $1 =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]; }
valid_kernel(){ [[ $1 =~ ^[0-9][a-zA-Z0-9.+~_-]{0,100}$ ]]; }
# Select a single, matching Debian kernel/initramfs/modules set; do not use host kernel.
select_kernel(){
  local r=$1 v f
  [[ -f $r/usr/share/tabletos/version && $(cat "$r/usr/share/tabletos/version") == 0.4.0 ]] || fail 'To nie jest rootfs TabletOS v0.4.'
  local -a ks
  mapfile -t ks < <(find "$r/boot" -maxdepth 1 -type f -name 'vmlinuz-*' -printf '%f\n' | sort -V)
  ((${#ks[@]})) || fail 'Brak kernela w /boot.'
  v=${ks[-1]#vmlinuz-}; valid_kernel "$v" || fail 'Niepoprawna wersja kernela.'
  for f in "vmlinuz-$v" "initrd.img-$v" "config-$v"; do [[ -s $r/boot/$f && ! -L $r/boot/$f ]] || fail "Brak rzeczywistego pliku boot/$f"; done
  [[ -d $r/lib/modules/$v && -f $r/lib/modules/$v/modules.dep ]] || fail "Brak modulow kernela $v."
  grep -qx 'CONFIG_X86_64=y' "$r/boot/config-$v" || fail 'Kernel nie jest x86-64.'
  grep -qx 'CONFIG_EFI_MIXED=y' "$r/boot/config-$v" || fail 'Kernel bez EFI mixed mode.'
  grep -qx 'CONFIG_EFI_STUB=y' "$r/boot/config-$v" || fail 'Kernel bez EFI stub.'
  printf '%s\n' "$v"
}
# Confirm required root-device modules are actually in the initramfs, unless built in.
check_initrd(){
  local r=$1 v=$2 listing cfg mod alt pattern
  need lsinitramfs
  listing=$(lsinitramfs "$r/boot/initrd.img-$v") || fail 'Nie mozna odczytac initramfs.'
  for pair in 'CONFIG_MMC mmc_core' 'CONFIG_MMC_BLOCK mmc_block' 'CONFIG_MMC_SDHCI sdhci' 'CONFIG_MMC_SDHCI_ACPI sdhci_acpi' 'CONFIG_MMC_SDHCI_PCI sdhci_pci' 'CONFIG_EXT4_FS ext4'; do
    read -r cfg mod <<< "$pair"
    if grep -qx "$cfg=y" "$r/boot/config-$v"; then continue; fi
    grep -qx "$cfg=m" "$r/boot/config-$v" || fail "Brak wymaganej funkcji $cfg"
    alt=${mod//_/-}; pattern="(^|/)($mod|$alt)\\.ko(\\.(xz|zst|gz))?$"
    grep -Eq "$pattern" <<< "$listing" || fail "Initramfs nie zawiera $mod"
  done
}
slot_for(){
  local uuid=$1 v=$2 r=$3 digest
  valid_uuid "$uuid" && valid_kernel "$v" || fail 'Niepoprawny UUID lub kernel.'
  digest=$(sha256sum "$r/boot/vmlinuz-$v" "$r/boot/initrd.img-$v" | awk '{print $1}' | sha256sum | cut -c1-12)
  printf '%s-%s-%s\n' "$uuid" "$v" "$digest"
}
# CI/runtime: build a standalone IA32 GRUB that never reads the SD before Linux starts.
make_kit(){
  local r=$1 uuid=$2 kit=$3 v slot
  valid_uuid "$uuid" || fail 'Niepoprawny UUID rootfs.'
  v=$(select_kernel "$r"); check_initrd "$r" "$v"; slot=$(slot_for "$uuid" "$v" "$r")
  need grub-mkstandalone sha256sum
  [[ ! -e $kit ]] || fail "Katalog kit juz istnieje: $kit"
  mkdir -p "$kit"
  printf '%s\n' "$slot" > "$kit/slot.txt"; printf '%s\n' "$uuid" > "$kit/root-uuid.txt"; printf '%s\n' "$v" > "$kit/kernel-version.txt"
  cat > "$kit/grub.cfg" <<GRUB
set default=0
set timeout=3
menuentry 'TabletOS (Miix compatibility)' {
  search --no-floppy --file --set=root /EFI/TabletOS/$slot/vmlinuz
  linux /EFI/TabletOS/$slot/vmlinuz root=UUID=$uuid ro rootwait i915.modeset=1 i915.enable_fbc=1 intel_idle.max_cstate=1 pcie_aspm=off console=ttyS0,115200n8 console=tty0
  initrd /EFI/TabletOS/$slot/initrd.img
}
menuentry 'TabletOS (standard kernel settings)' {
  search --no-floppy --file --set=root /EFI/TabletOS/$slot/vmlinuz
  linux /EFI/TabletOS/$slot/vmlinuz root=UUID=$uuid ro rootwait console=ttyS0,115200n8 console=tty0
  initrd /EFI/TabletOS/$slot/initrd.img
}
GRUB
  grub-mkstandalone -O i386-efi -o "$kit/grubia32.efi" --modules='part_gpt part_msdos fat search search_fs_file normal linux' --locales='' --fonts='' "boot/grub/grub.cfg=$kit/grub.cfg"
  # Hash boot inputs from the same rootfs, not a reference kernel artifact.
  sha256sum "$r/boot/vmlinuz-$v" | cut -d' ' -f1 > "$kit/kernel.sha256"
  sha256sum "$r/boot/initrd.img-$v" | cut -d' ' -f1 > "$kit/initrd.sha256"
  sha256sum "$kit/grubia32.efi" | cut -d' ' -f1 > "$kit/loader.sha256"
}
check_hash(){ local actual expected; actual=$(sha256sum "$1" | cut -d' ' -f1); expected=$(cat "$2"); [[ $expected =~ ^[0-9a-f]{64}$ && $actual == "$expected" ]] || fail "Niezgodna suma: $1"; }
validate_kit(){
  local r=$1 uuid=$2 kit=$3 v=$4
  [[ $(cat "$kit/root-uuid.txt") == "$uuid" && $(cat "$kit/kernel-version.txt") == "$v" && $(cat "$kit/slot.txt") == "$(slot_for "$uuid" "$v" "$r")" ]] || fail 'Boot kit nie odpowiada karcie/kernelowi.'
  check_hash "$r/boot/vmlinuz-$v" "$kit/kernel.sha256"
  check_hash "$r/boot/initrd.img-$v" "$kit/initrd.sha256"
  check_hash "$kit/grubia32.efi" "$kit/loader.sha256"
  # PE machine 0x014c = i386. Verify it is an actual IA32 PE executable.
  python3 - "$kit/grubia32.efi" <<'PY'
import sys,struct
with open(sys.argv[1],'rb') as f:
    assert f.read(2)==b'MZ', 'not PE'
    f.seek(60); off=struct.unpack('<I',f.read(4))[0]; f.seek(off)
    assert f.read(6)==b'PE\x00\x00\x4c\x01', 'not IA32 PE'
PY
}
stage_kit(){
  local r=$1 uuid=$2 kit=$3 dest=$4 v=$5
  validate_kit "$r" "$uuid" "$kit" "$v"
  mkdir -p "$dest"
  install -m644 "$r/boot/vmlinuz-$v" "$dest/vmlinuz"
  install -m644 "$r/boot/initrd.img-$v" "$dest/initrd.img"
  install -m644 "$kit/grubia32.efi" "$dest/grubia32.efi"
  check_hash "$dest/vmlinuz" "$kit/kernel.sha256"; check_hash "$dest/initrd.img" "$kit/initrd.sha256"; check_hash "$dest/grubia32.efi" "$kit/loader.sha256"
  cp "$kit/loader.sha256" "$dest/loader.sha256"
}
# Render only our stanza; keep every other existing byte except an explicit scanfor line
# if it must gain 'manual'. Reject ambiguous marker state instead of guessing.
render_refind(){
  local original=$1 dest=$2 slot=$3
  python3 - "$original" "$dest" "$slot" <<'PY'
import pathlib,re,sys
src,dst,slot=sys.argv[1:]; p=pathlib.Path(src); b=p.read_bytes()
assert re.fullmatch(r'[0-9a-f-]+-[A-Za-z0-9.+~_-]+',slot)
assert b'\x00' not in b, 'unsupported config encoding'
newl=b'\r\n' if b'\r\n' in b else b'\n'
begin=('# BEGIN TABLETOS '+slot).encode(); end=('# END TABLETOS '+slot).encode()
entry=newl.join([begin,('menuentry "TabletOS '+slot[-45:]+'" {').encode(),('    loader \\EFI\\TabletOS\\'+slot+'\\grubia32.efi').encode(),b'    ostype Linux',b'}',end])+newl
if begin in b or end in b:
    if b.count(begin)!=1 or b.count(end)!=1 or entry not in b:
        raise SystemExit('Existing TabletOS stanza differs; refusing to overwrite')
    pathlib.Path(dst).write_bytes(b); sys.exit(0)
# Preserve existing boot scan types. Fail on unusual quoted/continued scanfor.
lines=b.splitlines(keepends=True)
for i,line in enumerate(lines):
    if re.match(rb'^\s*scanfor\s+',line,re.I):
        x=re.match(rb'^(\s*scanfor\s+)([A-Za-z_, \t]+?)([ \t]*(?:#[^\r\n]*)?)(\r?\n)?$',line,re.I)
        if not x: raise SystemExit('Unusual scanfor; enable manual in rEFInd before retrying')
        if b'manual' not in re.split(rb'[,\s]+',x[2].lower()):
            lines[i]=x[1]+x[2].rstrip()+b',manual'+x[3]+(x[4] or b'')
b=b''.join(lines)
pathlib.Path(dst).write_bytes(b+ (b'' if b.endswith(newl) else newl)+newl+entry)
PY
}
usage(){ cat <<'HELP'
TabletOS v0.4 - Miix 300-10IBY / rEFInd IA32.
1. Write CI SD image to a SPARE microSD using a separate writer.
2. Insert the new card in a USB reader on running Ubuntu; unmount its partitions.
3. sudo bash Install-TabletOS-Miix.sh /dev/sdX2             # read-only preview
4. sudo bash Install-TabletOS-Miix.sh /dev/sdX2 --apply     # confirm INSTALL
   Use the actual ext4 TabletOS partition, never the existing Ubuntu or eMMC.
On booted TabletOS, after upgrading kernel packages:
   sudo tabletos-sync-boot --running --apply
   If ESP is not mounted, add --esp-device /dev/<verified-internal-ESP-partition>.
Existing boot slots are never deleted automatically. If EFI space is too low, abort.
HELP
}
# Private CI helpers also support tests without accessing physical media.
case ${1:-} in
  --build-kit) [[ $# == 4 ]] || exit 2; make_kit "$2" "$3" "$4"; exit;;
  --stage-kit) [[ $# == 5 ]] || exit 2; v=$(select_kernel "$2"); stage_kit "$2" "$3" "$4" "$5" "$v"; exit;;
  --render-refind) [[ $# == 4 ]] || exit 2; render_refind "$2" "$3" "$4"; exit;;
  -h|--help|'') usage; exit;;
esac
[[ $EUID == 0 ]] || fail 'Uruchom z sudo.'
need findmnt lsblk blkid mount umount python3 sha256sum df stat od install flock readlink lsinitramfs
apply=0; running=0; target=''; esp_device=''; esp=/boot/efi
while (($#)); do case $1 in
  --apply) apply=1; shift;;
  --running) running=1; shift;;
  --esp-device) [[ $# -ge 2 ]] || fail 'Brak urzadzenia EFI'; esp_device=$2; shift 2;;
  /dev/*) [[ -z $target ]] || fail 'Podaj jedna partycje root'; target=$1; shift;;
  *) fail "Nieznany argument: $1";;
esac; done
[[ $(cat /sys/firmware/efi/fw_platform_size 2>/dev/null) == 32 ]] || fail 'Wymagany uruchomiony UEFI IA32.'
[[ $(uname -m) == x86_64 ]] || fail 'Wymagany system x86-64.'
shopt -s nullglob
for sb in /sys/firmware/efi/efivars/SecureBoot-*; do
  [[ $(od -An -tu1 -j4 -N1 "$sb" | tr -d ' ') == 0 ]] || fail 'Secure Boot wlaczony lub nieodczytywalny. Boot kit nie jest podpisany.'
done
shopt -u nullglob
exec 9>/run/lock/tabletos-miix-boot.lock; flock -n 9 || fail 'Inny instalator dziala.'
work=$(mktemp -d); root_mounted=0; esp_mounted=0; tmpcfg=''; staging=''; created=''; committed=0
cleanup(){
  [[ -z $tmpcfg ]] || rm -f -- "$tmpcfg"
  [[ -z $staging ]] || rm -rf -- "$staging"
  # A published slot is kept even after failure: the menu may already reference it.
  (( root_mounted == 0 )) || umount "$work/root" || true
  (( esp_mounted == 0 )) || umount "$esp" || true
  rm -rf -- "$work"
}
trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM
# Resolve existing ESP; never silently use an unmounted /boot/efi directory.
if ! mountpoint -q "$esp"; then
  if [[ -z $esp_device ]]; then
    candidates=()
    while read -r dev typ; do
      [[ ${typ,,} == c12a7328-f81f-11d2-ba4b-00a0c93ec93b ]] || continue
      parent=$(lsblk -ndo PKNAME "$dev")
      [[ $parent == mmcblk* && -b /dev/${parent}boot0 ]] || continue
      [[ $(blkid -s TYPE -o value "$dev") == vfat ]] || continue
      candidates+=("$dev")
    done < <(lsblk -lnpo NAME,PARTTYPE)
    [[ ${#candidates[@]} == 1 ]] || fail 'EFI niejednoznaczna; podaj --esp-device z potwierdzona wewnetrzna partycja EFI.'
    esp_device=${candidates[0]}
  fi
  esp_device=$(readlink -f "$esp_device"); [[ -b $esp_device ]] || fail 'Niepoprawna partycja EFI.'
  ep=$(lsblk -ndo PKNAME "$esp_device"); [[ $ep == mmcblk* && -b /dev/${ep}boot0 ]] || fail 'EFI nie jest na wewnetrznym eMMC.'
  [[ $(blkid -s TYPE -o value "$esp_device") == vfat ]] || fail 'EFI nie jest FAT.'
  mkdir -p "$esp"; mount -t vfat -o ro "$esp_device" "$esp"; esp_mounted=1
fi
esp_src=$(findmnt -nro SOURCE --mountpoint "$esp"); esp_src=$(readlink -f "$esp_src")
[[ -b $esp_src && $(findmnt -nro FSTYPE --mountpoint "$esp") == vfat ]] || fail 'Niepoprawny mount EFI.'
if [[ -n $esp_device ]]; then [[ $(readlink -f "$esp_device") == "$esp_src" ]] || fail 'Podana EFI nie zgadza sie z zamontowana.'; fi
ep=$(lsblk -ndo PKNAME "$esp_src"); [[ $ep == mmcblk* && -b /dev/${ep}boot0 ]] || fail 'EFI nie jest na wewnetrznym eMMC.'
conf="$esp/EFI/refind/refind.conf"
[[ -f $conf && -s $esp/EFI/refind/refind_ia32.efi && -d $esp/EFI/ubuntu && -d $esp/EFI/Microsoft ]] || fail 'Nie znaleziono oczekiwanego rEFInd/Ubuntu/Windows.'
current=$(findmnt -nro SOURCE --mountpoint /); current=$(readlink -f "$current")
if (( running )); then
  [[ -z $target && -b $current ]] || fail 'Uzyj --running bez urzadzenia.'
  target=$current; r=/
  [[ $(lsblk -ndo PKNAME "$target") != "$ep" ]] || fail 'Nieoczekiwany root na eMMC.'
else
  [[ -n $target ]] || fail 'Podaj nowa partycje ext4 z karty SD.'
  target=$(readlink -f "$target"); [[ -b $target && $target != "$current" ]] || fail 'To biezacy system lub nie urzadzenie blokowe.'
  tp=$(lsblk -ndo PKNAME "$target"); cp=$(lsblk -ndo PKNAME "$current")
  [[ -n $tp && $tp != "$ep" && $tp != "$cp" && $(lsblk -ndo TYPE "$target") == part ]] || fail 'Nie wolno dotykac eMMC ani dysku biezacego systemu.'
  ! findmnt -rn -S "$target" >/dev/null || fail 'Odmontuj najpierw nowa partycje SD.'
  [[ $(blkid -s TYPE -o value "$target") == ext4 ]] || fail 'Root SD musi byc ext4.'
  mkdir "$work/root"; mount -t ext4 -o ro,noload "$target" "$work/root"; root_mounted=1; r="$work/root"
fi
[[ $(blkid -s TYPE -o value "$target") == ext4 ]] || fail 'Root nie jest ext4.'
uuid=$(blkid -s UUID -o value "$target"); valid_uuid "$uuid" || fail 'Niepoprawny UUID.'
mapfile -t matching < <(blkid -t "UUID=$uuid" -o device | sort -u)
[[ ${#matching[@]} == 1 && $(readlink -f "${matching[0]}") == "$target" ]] || fail 'Nieunikalny UUID; odlacz klon karty.'
v=$(select_kernel "$r"); check_initrd "$r" "$v"; slot=$(slot_for "$uuid" "$v" "$r")
kit="$r/usr/share/tabletos/miix-boot"
# First installation uses the CI kit. Running-system sync rebuilds it for the newest kernel.
if (( running )); then
  kit="$work/new-kit"; make_kit "$r" "$uuid" "$kit"
fi
validate_kit "$r" "$uuid" "$kit" "$v"
final="$esp/EFI/TabletOS/$slot"
render_refind "$conf" "$work/refind.new" "$slot"
if [[ -e $final ]]; then
  [[ -d $final ]] || fail 'Kolizja katalogu.'
  check_hash "$final/vmlinuz" "$kit/kernel.sha256"; check_hash "$final/initrd.img" "$kit/initrd.sha256"; check_hash "$final/grubia32.efi" "$final/loader.sha256"
  if (( ! running )); then check_hash "$final/grubia32.efi" "$kit/loader.sha256"; fi
  if cmp -s "$conf" "$work/refind.new"; then echo 'OK: ten zestaw jest juz zainstalowany. Nic nie zmieniono.'; exit 0; fi
  bytes=0
else
  bytes=$(( $(stat -c %s "$r/boot/vmlinuz-$v") + $(stat -c %s "$r/boot/initrd.img-$v") + $(stat -c %s "$kit/grubia32.efi") ))
fi
avail=$(df -B1 --output=avail "$esp" | tail -1 | tr -d ' ')
required=$((bytes+12*1024*1024))
printf 'EFI: %s\nRoot: %s\nUUID: %s\nKernel: %s\nWolne EFI: %s bajtow; wymagane z rezerwa: %s\n' "$esp_src" "$target" "$uuid" "$v" "$avail" "$required"
(( avail >= required )) || fail 'Za malo miejsca na EFI. Nie usuwam Ubuntu, Windows ani starych zestawow.'
if (( ! apply )); then echo 'PREVIEW OK: bez zmian na EFI lub SD. Dodaj --apply, aby zainstalowac.'; exit 0; fi
printf 'Zapisze TYLKO nowy zestaw TabletOS i wpis rEFInd na %s. Wpisz INSTALL: ' "$esp_src"
read -r answer; [[ $answer == INSTALL ]] || fail 'Anulowano.'
if (( esp_mounted )); then mount -o remount,rw "$esp"; fi
[[ $(findmnt -nro OPTIONS --mountpoint "$esp") =~ (^|,)rw(,|$) ]] || fail 'EFI jest tylko do odczytu.'
# Snapshot original config, and verify it has not changed during preview.
cp -- "$conf" "$work/refind.original"
render_refind "$work/refind.original" "$work/refind.new" "$slot"
stamp=$(date -u +%Y%m%dT%H%M%SZ)-$$
backup="$esp/EFI/refind/refind.conf.tabletos-$stamp.bak"
cp -- "$work/refind.original" "$backup"; cmp -s "$backup" "$work/refind.original" || fail 'Blad kopii zapasowej.'
if [[ ! -e $final ]]; then
  mkdir -p "$esp/EFI/TabletOS"
  staging=$(mktemp -d "$esp/EFI/TabletOS/.stage.XXXXXX")
  stage_kit "$r" "$uuid" "$kit" "$staging" "$v"
  sync; mv -T -- "$staging" "$final"; staging=''; created=$final
fi
cmp -s "$conf" "$work/refind.original" || fail 'Konfiguracja zmienila sie w trakcie instalacji.'
tmpcfg=$(mktemp "$esp/EFI/refind/.tabletos-conf.XXXXXX")
cat "$work/refind.new" > "$tmpcfg"; sync; mv -T -- "$tmpcfg" "$conf"; tmpcfg=''; committed=1; sync
printf 'OK. Kopia konfiguracji: %s\nZestaw: %s\nWylacz tablet, przeloz nowa karte i wybierz TabletOS w rEFInd.\n' "$backup" "$final"
