#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
TARGET=${1:-mainline-7.1.3}
case "$TARGET" in
  mainline-7.1.3)
    REPO=https://github.com/msm89x7-mainline/linux.git
    BRANCH=msm89x7/7.1.3
    EXPECTED=7.1.3
    ;;
  samsung-7.2.8)
    REPO=https://github.com/yarons/linux_msm89x7.git
    BRANCH=gtowifi/android-7.2.8-r21
    EXPECTED=7.2.8
    ;;
  *) echo "Unknown target: $TARGET" >&2; exit 2 ;;
esac

CONFIG_REPO=https://github.com/yarons/gtowifi_lineageos.git
CONFIG_BRANCH=lineage-23.2
CONFIG_PATH=kconfigs/config-postmarketos-qcom-msm89x7.aarch64
WORK="$ROOT/work/$TARGET"
SRC="$WORK/linux"
CFG_SRC="$WORK/config-source"
OUT="$WORK/out"
DEST="$ROOT/artifacts/$TARGET"
LOG="$ROOT/logs/$TARGET"
JOBS=${JOBS:-$(nproc)}
BUILD_MODULES=${BUILD_MODULES:-0}
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || { echo 'JOBS must be a positive integer'; exit 2; }
[[ "$BUILD_MODULES" == 0 || "$BUILD_MODULES" == 1 ]] || { echo 'BUILD_MODULES must be 0 or 1'; exit 2; }
# Do not reuse stale outputs or delete anything automatically.
if [[ -e "$WORK" || -e "$DEST" || -e "$LOG" ]]; then
  echo "Existing build directories found. Move work/$TARGET, artifacts/$TARGET and logs/$TARGET aside before retrying." >&2
  exit 2
fi
mkdir -p "$WORK" "$OUT" "$DEST/reference-dtbs" "$LOG"
exec > >(tee "$LOG/build.log") 2>&1
trap 'rc=$?; echo "Build failed (exit $rc) at line $LINENO"; exit "$rc"' ERR

echo 'REFERENCE BUILD ONLY - NOT A LENOVO BOOT IMAGE'
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_USER=ci KBUILD_BUILD_HOST=x505f-reference
export KBUILD_BUILD_TIMESTAMP="$(date -u '+%Y-%m-%d %H:%M:%S UTC')"

git clone --depth 1 --single-branch --branch "$BRANCH" "$REPO" "$SRC"
git clone --depth 1 --single-branch --branch "$CONFIG_BRANCH" "$CONFIG_REPO" "$CFG_SRC"
[[ -s "$CFG_SRC/$CONFIG_PATH" ]] || { echo "Missing reference config: $CONFIG_PATH"; exit 1; }

KMAKE=(make -C "$SRC" O="$OUT" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-)
VERSION=$("${KMAKE[@]}" -s kernelversion)
[[ "$VERSION" == "$EXPECTED" ]] || { echo "Expected $EXPECTED, got $VERSION"; exit 1; }
{
  printf 'target=%s\nkernel_version=%s\nkernel_repo=%s\nkernel_branch=%s\nkernel_commit=%s\n' \
    "$TARGET" "$VERSION" "$REPO" "$BRANCH" "$(git -C "$SRC" rev-parse HEAD)"
  printf 'config_repo=%s\nconfig_branch=%s\nconfig_commit=%s\nconfig_path=%s\n' \
    "$CONFIG_REPO" "$CONFIG_BRANCH" "$(git -C "$CFG_SRC" rev-parse HEAD)" "$CONFIG_PATH"
  printf 'modules_requested=%s\n' "$BUILD_MODULES"
  aarch64-linux-gnu-gcc --version
} | tee "$DEST/build-info.txt"

cp "$CFG_SRC/$CONFIG_PATH" "$OUT/.config"
cp "$OUT/.config" "$DEST/reference-input.config"
# Avoid debug-info disk usage and distro-specific certificate file paths.
"$SRC/scripts/config" --file "$OUT/.config" \
  -d DEBUG_INFO -d DEBUG_INFO_BTF -d DEBUG_INFO_BTF_MODULES -e DEBUG_INFO_NONE \
  --set-str SYSTEM_TRUSTED_KEYS '' --set-str SYSTEM_REVOCATION_KEYS ''
"${KMAKE[@]}" olddefconfig
cp "$OUT/.config" "$DEST/kernel.config"

grep -qx 'CONFIG_ARM64=y' "$OUT/.config"
grep -qx 'CONFIG_ARCH_QCOM=y' "$OUT/.config"
python3 "$ROOT/scripts/audit-kernel.py" "$SRC" "$OUT/.config" > "$DEST/hardware-audit.txt"
cat "$DEST/hardware-audit.txt"

"${KMAKE[@]}" -j"$JOBS" Image.gz
# Build selected reference DTBs, never package one as a Lenovo boot image.
mapfile -t DTBS < <(find "$SRC/arch/arm64/boot/dts/qcom" -maxdepth 1 -type f \
  \( -name 'sdm429-*.dts' -o -name 'sdm439-*.dts' \) -printf '%f\n' | sort)
if (( ${#DTBS[@]} == 0 )); then
  echo 'No SDM429/SDM439 reference board DTS found; refusing incomplete artifact.'
  exit 1
fi
printf '%s\n' "${DTBS[@]}" > "$DEST/reference-dts-list.txt"
DTB_TARGETS=()
for dts in "${DTBS[@]}"; do DTB_TARGETS+=("qcom/${dts%.dts}.dtb"); done
"${KMAKE[@]}" -j"$JOBS" "${DTB_TARGETS[@]}"
for dtb in "${DTB_TARGETS[@]}"; do
  install -m 644 "$OUT/arch/arm64/boot/dts/$dtb" "$DEST/reference-dtbs/"
done
install -m 644 "$OUT/arch/arm64/boot/Image.gz" "$DEST/Image.gz"
"${KMAKE[@]}" -s kernelrelease > "$DEST/kernel-release.txt"

if [[ "$BUILD_MODULES" == 1 ]]; then
  grep -qx 'CONFIG_MODULES=y' "$OUT/.config"
  "${KMAKE[@]}" -j"$JOBS" modules
  "${KMAKE[@]}" INSTALL_MOD_PATH="$WORK/modules" INSTALL_MOD_STRIP=1 modules_install
  # Only ship the installed modules; remove build/source symlinks.
  find "$WORK/modules" -type l \( -name build -o -name source \) -delete
  tar -C "$WORK/modules" -czf "$DEST/modules.tar.gz" lib/modules
  echo 'Modules compiled and installed; hardware operation not tested.' > "$DEST/modules-status.txt"
else
  echo 'Modules not built. CONFIG_*=m only describes configuration, not a compiled driver.' > "$DEST/modules-status.txt"
fi

cat > "$DEST/NOT-FLASHABLE.txt" <<'WARNING'
Experimental reference kernel binaries, not a boot image for Lenovo TB-X505F.
Do not flash these files or Samsung DTBs to a Lenovo device.
No Lenovo board port, boot chain, Android vendor integration, VPU runtime or device boot verified.
WARNING
python3 "$ROOT/scripts/validate-artifacts.py" "$DEST"
# Preserve license/source provenance with binaries.
install -m 644 "$SRC/COPYING" "$DEST/KERNEL-COPYING.txt"
cp "$LOG/build.log" "$DEST/build.log"
(cd "$DEST" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS && sha256sum -c SHA256SUMS)
echo "Reference artifacts verified structurally: $DEST"
