#!/bin/bash
# CI only: operate exclusively on a regular copy of the Miix SD image in RUNNER_TEMP.
set -Eeuo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $EUID == 0 && -n ${RUNNER_TEMP:-} ]]
mode=${1:?baseline or candidate}; image=$(realpath "${2:?raw image}"); out=$(realpath "${3:?output directory}"); repo=$(realpath "${4:?repository directory}"); ota=$(realpath "${5:?OTA DEB}")
case $mode in baseline|candidate) ;; *) exit 2;; esac
[[ -f $image && ! -L $2 && $image == "$RUNNER_TEMP/"* && $out == "$RUNNER_TEMP/"* && $image == "$out/miix.img" ]]
[[ -f $ota && -d $out && -d $repo && $(stat -c %h "$image") == 1 ]]
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(mktemp -d "$RUNNER_TEMP/phosh-root.XXXXXX"); loop=''; mounted=0
cleanup(){
  if [[ $mounted == 1 ]]; then
    for p in proc dev sys; do
      if mountpoint -q "$root/$p"; then umount -R "$root/$p" || return 1; fi
    done
    umount "$root" || { echo "ERROR: rootfs unmount failed" >&2; return 1; }
    mounted=0
  fi
  if [[ -n $loop ]]; then losetup -d "$loop" || return 1; loop=''; fi
  rmdir "$root"
}
trap cleanup EXIT
attach(){ loop=$(losetup --find --show --partscan "$image"); [[ $loop =~ ^/dev/loop[0-9]+$ ]]; udevadm settle; }
assert_layout(){
  [[ -b ${loop}p1 && -b ${loop}p2 && ! -b ${loop}p3 ]]
  [[ $(blkid -s TYPE -o value "${loop}p1") == vfat && $(blkid -s TYPE -o value "${loop}p2") == ext4 ]]
  [[ $(lsblk -dn -o PTTYPE "$loop") == gpt ]]
}
attach; assert_layout
if [[ $mode == baseline ]]; then
  sha256sum "${loop}p1" | cut -d' ' -f1 >"$out/esp.before"
  uuid=$(blkid -s UUID -o value "${loop}p2"); start=$(cat "/sys/class/block/${loop##*/}p2/start")
  partuuid=$(blkid -s PARTUUID -o value "${loop}p2")
  losetup -d "$loop"; loop=''
  # The image is a disposable CI file, not any physical device.
  truncate -s +4096M "$image"
  attach; sgdisk -e "$loop"; growpart "$loop" 2
  losetup -d "$loop"; loop=''; attach; assert_layout
  [[ $(cat "/sys/class/block/${loop##*/}p2/start") == "$start" && $(blkid -s UUID -o value "${loop}p2") == "$uuid" && $(blkid -s PARTUUID -o value "${loop}p2") == "$partuuid" ]]
  code=0; e2fsck -pf "${loop}p2" || code=$?; [[ $code == 0 || $code == 1 ]]
  resize2fs "${loop}p2"
fi
[[ $(sha256sum "${loop}p1" | cut -d' ' -f1) == $(cat "$out/esp.before") ]]
mount "${loop}p2" "$root"; mounted=1
[[ $(cat "$root/usr/share/tabletos/version") == 0.4.0 && $(cat "$root/usr/share/tabletos/image-version") == 0.6.6 ]]
[[ $(cat "$root/usr/share/tabletos/miix-performance-kernel") =~ ^6\.12\.[0-9]+-tabletos-miix-p[0-9]+$ ]]
cat "$root/usr/share/tabletos/miix-performance-kernel" >"$out/kernel.txt"
# Record boot hashes and ensure they never change.
boot_hashes(){ (cd "$root"; find boot -xdev -type f -print0 | sort -z | xargs -0r sha256sum); }
if [[ $mode == baseline ]]; then boot_hashes >"$out/boot.before"; else boot_hashes >"$out/boot.pre-candidate"; cmp "$out/boot.before" "$out/boot.pre-candidate"; fi
mkdir -p "$root/var/tmp/tabletos-phosh-ci" "$root/proc" "$root/dev" "$root/sys"
# These mounts belong to the isolated GitHub runner. Never mount host EFI.
mount -t proc proc "$root/proc"
mount --rbind /dev "$root/dev"; mount --make-rslave "$root/dev"
mount --rbind /sys "$root/sys"; mount --make-rslave "$root/sys"
run(){ chroot "$root" /usr/bin/env LC_ALL=C DEBIAN_FRONTEND=noninteractive "$@"; }
# Offline chroot: suppress maintainer service startups and restore DNS/policy files.
work="$root/var/tmp/tabletos-phosh-ci"
[[ ! -e $root/var/tmp/tabletos-phosh-ci-only && ! -e $work/saved-policy && ! -e $work/saved-resolv ]]
touch "$root/var/tmp/tabletos-phosh-ci-only"
if [[ -e $root/usr/sbin/policy-rc.d || -L $root/usr/sbin/policy-rc.d ]]; then mv "$root/usr/sbin/policy-rc.d" "$work/saved-policy"; fi
printf '#!/bin/sh\nexit 101\n' >"$root/usr/sbin/policy-rc.d"; chmod 755 "$root/usr/sbin/policy-rc.d"
if [[ -e $root/etc/resolv.conf || -L $root/etc/resolv.conf ]]; then mv "$root/etc/resolv.conf" "$work/saved-resolv"; fi
cp -L /etc/resolv.conf "$root/etc/resolv.conf"
install -m755 "$here/phosh-update.py" "$work/phosh-update.py"
if [[ $mode == baseline ]]; then
  # TABLETOS_VT7_HUP_FIX: patch only the disposable downloaded baseline image.
  # Candidate inherits this exact policy, so the comparison uses the same boot path.
  perf="$here/../../devices/lenovo-miix-300-10iby/performance"
  unit="$root/etc/systemd/system/phosh.service.d/90-tabletos.conf"
  grep -qxF 'ExecStartPre=+/usr/bin/chvt 7' "$unit" || { echo 'Unexpected base VT startup policy; choose a compatible image' >&2; exit 1; }
  grep -qxF 'Restart=on-failure' "$unit" || { echo 'Unexpected base restart policy' >&2; exit 1; }
  install -D -m644 "$perf/phosh-vt-start.conf" "$root/etc/systemd/system/phosh.service.d/91-tabletos-vt-start.conf"
  install -m755 "$perf/gui-probe.sh" "$root/usr/local/lib/tabletos/gui-probe"
  # Test against current Aurora 0.6.16, not the original 0.6.6 shell.
  [[ $(dpkg-deb -f "$ota" Package) == tabletos-shell && $(dpkg-deb -f "$ota" Version) == 0.6.16 ]]
  install -m644 "$ota" "$work/aurora.deb"; run dpkg -i /var/tmp/tabletos-phosh-ci/aurora.deb
  [[ $(cat "$root/usr/share/tabletos/shell-version") == 0.6.16 ]]
  cp -r "$repo" "$work/repo"
  (cd "$work/repo"; sha256sum -c SHA256SUMS)
  localapt="$root/etc/apt/sources.list.d/tabletos-phosh-ci.list"
  [[ ! -e $localapt ]]
  printf 'deb [trusted=yes] file:/var/tmp/tabletos-phosh-ci/repo ./\n' >"$localapt"
  # Only the temporary VM may use this local repository; ordinary Debian
  # backports are signed by the distribution archive key.
  bpo="$root/etc/apt/sources.list.d/tabletos-phosh-ci-backports.list"
  [[ ! -e $bpo ]]
  if ! grep -Rqs 'trixie-backports' "$root/etc/apt/sources.list" "$root/etc/apt/sources.list.d"; then
    printf 'deb https://deb.debian.org/debian trixie-backports main\n' >"$bpo"
  fi
  run apt-get -o APT::Update::Error-Mode=any update
  run python3 /var/tmp/tabletos-phosh-ci/phosh-update.py assemble /var/tmp/tabletos-phosh-ci/bundle --repo /var/tmp/tabletos-phosh-ci/repo --lab
  [[ ! -e $out/bundle ]]; cp -r "$work/bundle" "$out/bundle"
  rm -f "$localapt" "$bpo"
  # No local package index or special source remains in the guest.
  run apt-get clean
  rm -rf "$root/var/lib/apt/lists/"*
  # Add a package version marker to the existing VM-only readiness check.
  # Its original Phosh/Wayland/D-Bus/DRM checks remain mandatory.
  python3 - "$root" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])/'usr/local/lib/tabletos/gui-probe'
s=p.read_text();old="        printf '\\nTABLETOS_GUI_OK\\n'"
assert s.count(old)==1
new='''        echo '=== Phosh stack live metrics ==='
        dpkg-query -W phosh phoc phosh-mobile-settings squeekboard || true
        free -m
        ps -C phosh,phoc,squeekboard -o comm,pid,rss,%cpu || true
        echo TABLETOS_PHOSH_STACK_METRICS_END
'''+old
p.write_text(s.replace(old,new,1))
PY
else
  cp -r "$out/bundle" "$work/bundle"
  # Same offline installer/recovery path intended for the real tablet.
  run python3 /var/tmp/tabletos-phosh-ci/phosh-update.py plan /var/tmp/tabletos-phosh-ci/bundle --lab
  run python3 /var/tmp/tabletos-phosh-ci/phosh-update.py apply /var/tmp/tabletos-phosh-ci/bundle --lab
  run python3 /var/lib/tabletos/phosh-070-rollback/recover.py rollback --lab
  # Disposable VM only, after the exact package rollback was verified.
  [[ $(cat "$root/usr/share/tabletos/shell-version") == 0.6.16 ]]
  rm -rf "$root/var/lib/tabletos/phosh-070-rollback"
  run python3 /var/tmp/tabletos-phosh-ci/phosh-update.py apply /var/tmp/tabletos-phosh-ci/bundle --lab
  run dpkg-query -W phosh phoc phosh-mobile-settings squeekboard \
    phosh-core gnome-control-center gnome-settings-daemon gnome-settings-daemon-common \
    xdg-desktop-portal-phosh phosh-osk-stevia phosh-osk-stevia-common libpms-1.0-0
  [[ $(run dpkg-query -W -f='${Version}' xdg-desktop-portal-phosh) == 0.46.0-2 ]]
  run apt-get check
  boot_hashes >"$out/boot.after"; cmp "$out/boot.before" "$out/boot.after"
  [[ $(sha256sum "${loop}p1" | cut -d' ' -f1) == $(cat "$out/esp.before") ]]
  echo 'PASS: offline install, package rollback, reinstall, no EFI/kernel file changes' | tee "$out/transaction-pass.txt"
  # Test that the expected new processes actually start, not only that packages unpack.
  python3 - "$root" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])/'usr/local/lib/tabletos/gui-probe'
s=p.read_text();old="        printf '\\nTABLETOS_GUI_OK\\n'"
assert s.count(old)==1
new='''        if [[ $(dpkg-query -W -f='${Version}' phosh) != 0.59.0-1+tabletos13.1 || $(dpkg-query -W -f='${Version}' phoc) != 0.59.0-1+tabletos13.1 ]] || ! pgrep -u tablet -x phoc >/dev/null; then
          echo TABLETOS_PHOSH_VERSION_OR_PROCESS_MISMATCH
          exit 1
        fi
        echo TABLETOS_PHOSH_059_RUNNING
'''+old
p.write_text(s.replace(old,new,1))
PY
fi
rm -f "$root/usr/sbin/policy-rc.d" "$root/etc/resolv.conf"
if [[ -e $work/saved-policy || -L $work/saved-policy ]]; then mv "$work/saved-policy" "$root/usr/sbin/policy-rc.d"; fi
if [[ -e $work/saved-resolv || -L $work/saved-resolv ]]; then mv "$work/saved-resolv" "$root/etc/resolv.conf"; fi
rm -f "$root/var/tmp/tabletos-phosh-ci-only"
rm -rf "$work"
boot_hashes >"$out/boot.final-$mode"; cmp "$out/boot.before" "$out/boot.final-$mode"
sync
cleanup; trap - EXIT
