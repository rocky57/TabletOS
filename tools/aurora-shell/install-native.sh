#!/usr/bin/env bash
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(realpath "${1:?rootfs}"); pkgs=$(realpath "${2:?packages}")
[[ $EUID == 0 && $root != / && ${GITHUB_RUN_ID:-} =~ ^[0-9]+$ ]]
[[ $(cat "$root/usr/share/tabletos/image-version") == 0.7.1 && $(cat "$root/usr/share/tabletos/distribution-suite") == forky ]]
for p in dev proc sys run; do [[ -d $root/$p && ! -L $root/$p ]] && ! mountpoint -q "$root/$p"; done
cleanup(){ for p in run sys proc dev; do if mountpoint -q "$root/$p"; then umount -R "$root/$p" || true; fi; done; }
trap cleanup EXIT
mount --rbind /dev "$root/dev"; mount --make-rslave "$root/dev"
mount -t proc proc "$root/proc"
mount --rbind /sys "$root/sys"; mount --make-rslave "$root/sys"
mount -t tmpfs tmpfs "$root/run"
python3 "$here/install-native.py" "$root" "$pkgs"
cleanup
for p in dev proc sys run; do ! mountpoint -q "$root/$p"; done
