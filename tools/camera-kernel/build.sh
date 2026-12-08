#!/usr/bin/env bash
set -Eeuo pipefail
export LC_ALL=C
base=$(realpath "${1:?Debian base config}")
out=$(realpath -m "${2:?Output directory}")
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
source="$repo/devices/lenovo-miix-300-10iby/performance"
work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT
cp "$source/"{build-kernel.sh,kernel.config,audit-config.py} "$work/"
python3 - "$work" <<'PY'
import sys,re,pathlib
root=pathlib.Path(sys.argv[1]); p=root/'build-kernel.sh'; s=p.read_text()
assert s.count('release="$version-tabletos-miix-p1"')==1
s=s.replace('release="$version-tabletos-miix-p1"','release="$version-tabletos-miix-p2-camera"')
p.write_text(s)
p=root/'kernel.config'; s=p.read_text()
opts={'CONFIG_LOCALVERSION':'"-tabletos-miix-p2-camera"','CONFIG_STAGING':'y','CONFIG_STAGING_MEDIA':'y','CONFIG_MEDIA_SUPPORT':'m','CONFIG_MEDIA_SUPPORT_FILTER':'n','CONFIG_MEDIA_PCI_SUPPORT':'y','CONFIG_VIDEO_DEV':'m','CONFIG_MEDIA_CONTROLLER':'y','CONFIG_INTEL_ATOMISP':'y','CONFIG_VIDEO_ATOMISP':'m','CONFIG_IPU_BRIDGE':'m','CONFIG_PMIC_OPREGION':'y','CONFIG_VIDEO_OV5648':'m','CONFIG_INTEL_ATOMISP2_PM':'n'}
lines=[]
for line in s.splitlines():
    m=re.match(r'(?:# )?(CONFIG_[A-Za-z0-9_]+)(?:=| is not set)',line)
    if m and m[1] in opts:continue
    lines.append(line)
lines+=['','# Camera edition - separate ABI, no changes to normal Performance/Forky kernel.']
for k,v in opts.items():lines.append(f'# {k} is not set' if v=='n' else f'{k}={v}')
p.write_text('\n'.join(lines)+'\n')
PY
bash "$work/build-kernel.sh" "$base" "$out"
[[ $(cat "$out/payload/kernel-release.txt") == 6.12.120-tabletos-miix-p2-camera ]]
# Build gate: require the actual driver in the module archive, not just its Kconfig.
zstd -dc "$out/payload/kernel.tar.zst" | tar -tf - > "$out/source/module-list.txt"
grep -Eq '/atomisp\.ko(\.(xz|zst|gz))?$' "$out/source/module-list.txt"
grep -Eq '/ov5648\.ko(\.(xz|zst|gz))?$' "$out/source/module-list.txt"
(cd "$out/source"; sha256sum module-list.txt >> SHA256SUMS; sha256sum -c SHA256SUMS)
