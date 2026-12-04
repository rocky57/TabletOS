#!/usr/bin/env bash
# CI: builds a full kernel/module set from pinned upstream source and Debian config.
set -Eeuo pipefail
export LC_ALL=C
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
base=$(realpath "${1:?Debian kernel config}")
out=$(realpath -m "${2:?new output directory}")
[[ -f $base && ! -e $out && $out != / && $(uname -m) == x86_64 && $EUID != 0 ]]
mkdir -p "$out"
work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT
src=$work/linux; obj=$work/obj; stage=$work/stage
version=6.12.120
commit=fa3ff5a9ce6f5ada4510bda0d8b891018a0be4b7
release="$version-tabletos-miix-p1"
mkdir -p "$src" "$obj" "$stage/boot" "$out/source" "$out/payload"
git -C "$src" init -q
git -C "$src" fetch --depth=1 --no-tags https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git "refs/tags/v$version" || git -C "$src" fetch --depth=1 --no-tags https://github.com/gregkh/linux.git "refs/tags/v$version"
[[ $(git -C "$src" rev-parse 'FETCH_HEAD^{commit}') == "$commit" ]]
git -C "$src" -c advice.detachedHead=false checkout -q --detach "$commit"
cp "$base" "$obj/.config"
kmake=(make -C "$src" O="$obj" ARCH=x86_64 CC=gcc HOSTCC=gcc LOCALVERSION= KCFLAGS=-mtune=silvermont)
[[ $("${kmake[@]}" -s kernelversion) == "$version" ]]
ARCH=x86_64 "$src/scripts/kconfig/merge_config.sh" -m -O "$obj" "$obj/.config" "$here/kernel.config"
"${kmake[@]}" olddefconfig
python3 "$here/audit-config.py" "$here/kernel.config" "$obj/.config" | tee "$out/source/config-audit.txt"
[[ $("${kmake[@]}" -s kernelrelease) == "$release" ]]
# Build log in CI; no native ISA assumptions. Keep mitigations and module signing.
"${kmake[@]}" -j"${JOBS:-$(nproc)}" bzImage modules
"${kmake[@]}" INSTALL_MOD_PATH="$stage" INSTALL_MOD_STRIP=1 modules_install
rm -f -- "$stage/lib/modules/$release/build" "$stage/lib/modules/$release/source"
install -m644 "$obj/arch/x86/boot/bzImage" "$stage/boot/vmlinuz-$release"
install -m644 "$obj/System.map" "$stage/boot/System.map-$release"
install -m644 "$obj/.config" "$stage/boot/config-$release"
python3 - "$stage/boot/vmlinuz-$release" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    f.seek(0x202)
    assert f.read(4) == b'HdrS', 'invalid x86 boot header'
PY
printf '%s\n' "$release" > "$out/payload/kernel-release.txt"
tar -C "$stage" -cf - boot lib | zstd -T2 -6 -o "$out/payload/kernel.tar.zst"
(cd "$out/payload"; sha256sum kernel.tar.zst kernel-release.txt > SHA256SUMS)
# Exact corresponding upstream source + build recipe and resolved config for GPL.
git -C "$src" archive --format=tar --prefix="linux-$version/" "$commit" | zstd -T2 -6 -o "$out/source/linux-$version.tar.zst"
cp "$here/kernel.config" "$here/audit-config.py" "$here/build-kernel.sh" "$out/source/"
cp "$base" "$out/source/debian-base.config"
cp "$obj/.config" "$out/source/kernel.config.resolved"
cp "$src/COPYING" "$out/source/COPYING"
printf 'version=%s\ncommit=%s\nrelease=%s\ncompiler=%s\nKCFLAGS=-mtune=silvermont\n' "$version" "$commit" "$release" "$(gcc -dumpfullversion)" > "$out/source/build-info.txt"
(cd "$out/source"; find . -maxdepth 1 -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS; sha256sum -c SHA256SUMS)
