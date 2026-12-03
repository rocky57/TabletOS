#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
# Pinned LTS release; update explicitly after review.
VERSION=6.12.120
URL="https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$VERSION.tar.xz"
WORK="$ROOT/work"; OUT="$WORK/out"; DEST="$ROOT/artifacts"; LOG="$ROOT/logs"
for path in "$WORK" "$DEST" "$LOG"; do
  [[ ! -e "$path" ]] || { echo "Existing build output: $path; move it aside." >&2; exit 2; }
done
mkdir -p "$WORK" "$OUT" "$DEST" "$LOG"
exec > >(tee "$LOG/build.log") 2>&1
trap 'rc=$?; echo "Miix reference build failed, line $LINENO, rc=$rc"; exit "$rc"' ERR
JOBS=${JOBS:-$(nproc)}
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]]
curl --fail --location --retry 3 --connect-timeout 20 "$URL" -o "$WORK/source.tar.xz"
sha256sum "$WORK/source.tar.xz" | awk '{print $1}' > "$DEST/source-sha256.txt"
tar -xJf "$WORK/source.tar.xz" -C "$WORK"
SRC="$WORK/linux-$VERSION"
KMAKE=(make -C "$SRC" O="$OUT" ARCH=x86_64)
[[ $("${KMAKE[@]}" -s kernelversion) == "$VERSION" ]]
"${KMAKE[@]}" x86_64_defconfig
# Merge profile; Kconfig dependencies determine actual selections.
ARCH=x86_64 "$SRC/scripts/kconfig/merge_config.sh" -m -O "$OUT" "$OUT/.config" "$ROOT/kernel/miix.config"
"${KMAKE[@]}" olddefconfig
cp "$OUT/.config" "$DEST/kernel.config"
cp "$ROOT/kernel/miix.config" "$DEST/requested.config"
python3 - "$ROOT/kernel/miix.config" "$OUT/.config" > "$DEST/hardware-audit.txt" <<'PY'
import sys

def config(path):
    values = {}
    for line in open(path):
        line = line.strip()
        if line.startswith('CONFIG_') and '=' in line:
            k,v = line.split('=',1); values[k]=v
        elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
            values[line.split()[1]]='n'
    return values

want, got = map(config, sys.argv[1:])
print('Static Kconfig report, not a device test')
for k,v in sorted(want.items()):
    actual = got.get(k, 'absent')
    print(f'{k}: requested={v}; actual={actual}; {"MATCH" if actual==v else "REVIEW"}')
for required in ['CONFIG_X86_64','CONFIG_EFI','CONFIG_EFI_STUB','CONFIG_EFI_MIXED','CONFIG_BLK_DEV_INITRD','CONFIG_MODULES']:
    if got.get(required) != 'y':
        raise SystemExit(f'Missing essential config {required}')
if got.get('CONFIG_DRM_I915') not in ('m','y'):
    raise SystemExit('i915 absent')
PY
cat "$DEST/hardware-audit.txt"
"${KMAKE[@]}" -j"$JOBS" bzImage modules
"${KMAKE[@]}" INSTALL_MOD_PATH="$WORK/modules" INSTALL_MOD_STRIP=1 modules_install
find "$WORK/modules" -type l \( -name build -o -name source \) -delete
install -m 644 "$OUT/arch/x86/boot/bzImage" "$DEST/bzImage"
# Check the x86 boot protocol header rather than treating an arbitrary file as a kernel.
python3 - "$DEST/bzImage" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    f.seek(0x202)
    if f.read(4) != b'HdrS':
        raise SystemExit('Invalid x86 kernel boot header')
PY
tar -C "$WORK/modules" -czf "$DEST/modules.tar.gz" lib/modules
"${KMAKE[@]}" -s kernelrelease > "$DEST/kernel-release.txt"
printf 'source=%s\nversion=%s\n' "$URL" "$VERSION" > "$DEST/build-info.txt"
cp "$SRC/COPYING" "$DEST/KERNEL-COPYING.txt"
cp "$LOG/build.log" "$DEST/build.log"
printf '%s\n' 'REFERENCE ONLY: no initramfs, EFI installer, verified firmware, camera runtime or device boot.' 'Do not replace your working kernel with these raw artifacts.' > "$DEST/REFERENCE-ONLY.txt"
(cd "$DEST" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS && sha256sum -c SHA256SUMS)
