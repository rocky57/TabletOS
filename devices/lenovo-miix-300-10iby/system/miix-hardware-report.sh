#!/usr/bin/env bash
# Read-only; no firmware extraction, no Wi-Fi credentials, no device changes.
set -u
section() { printf '\n--- %s ---\n' "$1"; }
section model
for p in /sys/class/dmi/id/{product_name,product_version,board_name} /sys/firmware/efi/fw_platform_size; do
  [[ ! -r $p ]] || { printf '%s: ' "$p"; cat "$p"; }
done
uname -a
section wifi-sdio
for d in /sys/bus/sdio/devices/*; do
  [[ -d $d ]] || continue
  printf '%s\n' "$d"
  for f in vendor device modalias; do [[ ! -r $d/$f ]] || cat "$d/$f"; done
  readlink "$d/driver" || true
done
section wifi-drivers
lsmod | grep -Ei '8723|brcm|cfg80211|mac80211' || true
for m in r8723bs brcmfmac; do modinfo -F firmware "$m" 2>/dev/null || true; modinfo -p "$m" 2>/dev/null || true; done
section wifi-state
if command -v nmcli >/dev/null; then nmcli -f TYPE,STATE device status; nmcli radio wifi; fi
section wifi-events
journalctl -b -u NetworkManager -u wpa_supplicant --no-pager -n 150 2>&1 || true
section camera-ids
for d in /sys/bus/acpi/devices/*; do
  [[ -d $d ]] || continue
  case ${d##*/} in *2056*|*5648*|*2680*|*OVTI*|*HIMX*|*INT347*) printf '%s\n' "$d"; readlink "$d/physical_node/driver" || true;; esac
done
section camera-modules
for m in atomisp ov5648 hm2056; do
  printf '%s\n' "$m"
  modinfo -F filename "$m" 2>/dev/null || true
  modinfo -F alias "$m" 2>/dev/null || true
  modinfo -F firmware "$m" 2>/dev/null || true
done
section camera-firmware
for dir in /usr/lib/firmware /lib/firmware; do
  [[ ! -d $dir ]] || find "$dir" -maxdepth 3 -iname 'shisp*' -print 2>/dev/null
done
section camera-nodes
ls -l /dev/video* /dev/media* 2>/dev/null || true
if command -v v4l2-ctl >/dev/null; then v4l2-ctl --list-devices 2>&1 || true; fi
if command -v media-ctl >/dev/null; then for d in /dev/media*; do [[ ! -e $d ]] || media-ctl -d "$d" -p 2>&1 || true; done; fi
section kernel-events
journalctl -b -k --no-pager 2>&1 | grep -Ei 'atomisp|ov5648|hm2056|shisp|8723|brcmfmac|sdio|firmware|wlan|wlp|supplicant|deauth|disassoc|denied|permission' | tail -160 || true
printf '\nReview report before sharing: logs may contain SSIDs, MAC addresses and hostnames. No saved passwords requested.\n'
