#!/usr/bin/env bash
set -Eeuo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/dist}; mkdir -p "$out"; out=$(realpath "$out")
stage=$(mktemp -d); trap 'rm -rf "$stage"' EXIT
install -Dm644 "$here/index.html" "$stage/usr/share/tabletos-kids/index.html"
install -Dm755 "$here/tabletos-kids" "$stage/usr/bin/tabletos-kids"
install -Dm644 "$here/tabletos-kids.desktop" "$stage/usr/share/applications/tabletos-kids.desktop"
install -Dm644 "$here/tabletos-kids.svg" "$stage/usr/share/icons/hicolor/scalable/apps/tabletos-kids.svg"
mkdir -p "$stage/DEBIAN"; chmod 755 "$stage"
cat > "$stage/DEBIAN/control" <<'CONTROL'
Package: tabletos-kids
Version: 2.0.0
Architecture: all
Maintainer: TabletOS Project <tabletos@localhost>
Depends: chromium
Recommends: espeak-ng
Section: education
Priority: optional
Description: Mali Odkrywcy - offline educational games, quizzes and parent-approved packs
CONTROL
dpkg-deb --root-owner-group --build "$stage" "$out/tabletos-kids_2.0.0_all.deb"
(cd "$out"; sha256sum tabletos-kids_2.0.0_all.deb > SHA256SUMS)
