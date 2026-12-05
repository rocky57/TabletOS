#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUT=${1:-$ROOT/artifacts}
# AURORA_OTA_PROFILE_V1: normal rootfs/legacy builds retain the original layout.
PROFILE=${2:-classic}
[[ $PROFILE == classic || $PROFILE == performance ]]
VERSION=$(cat "$ROOT/VERSION")
[[ $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
STAGE=$(mktemp -d)
trap 'rm -rf -- "$STAGE"' EXIT
chmod 755 "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/tabletos" "$OUT"
python3 - "$ROOT" <<'PY'
import pathlib,sys
r=pathlib.Path(sys.argv[1])
for name in ('tabletos-launcher','tabletos-update','tabletos-update-ui'):
 p=r/name;compile(p.read_text(),str(p),'exec')
PY
for f in tabletos-launcher tabletos-update tabletos-update-ui tabletos-update-terminal; do install -m755 "$ROOT/$f" "$STAGE/usr/bin/$f"; done
install -m755 "$ROOT/../system/tabletos-web" "$STAGE/usr/bin/tabletos-web"
install -m755 "$ROOT/../system/hardware-report.sh" "$STAGE/usr/bin/tabletos-hardware-report"
for f in "$ROOT/tabletos.desktop" "$ROOT/tabletos-update.desktop" "$ROOT/../system/apps/"*.desktop; do
 if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$f"; fi
 install -m644 "$f" "$STAGE/usr/share/applications/"
done
if [[ $PROFILE == performance ]]; then
 mode="$ROOT/../../devices/lenovo-miix-300-10iby/performance/mode_manager.py"
 python3 - "$mode" <<'PYMODE'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);compile(p.read_text(),str(p),'exec')
PYMODE
 install -D -m644 "$mode" "$STAGE/usr/lib/tabletos/performance/mode_manager.py"
fi
printf '%s\n' "$VERSION" > "$STAGE/usr/share/tabletos/shell-version"
cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: tabletos-shell
Version: $VERSION
Architecture: all
Maintainer: TabletOS Project <tabletos@localhost>
Depends: python3, python3-gi, gir1.2-gtk-3.0, xdg-utils, ca-certificates, sudo, apt, dpkg
Description: Experimental TabletOS launcher and update center
 Lightweight Phosh companion and explicitly confirmed public release updates.
 No kernel, EFI, firmware or user data in this package.
CONTROL
DEB="TabletOS-Shell_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT/$DEB"
dpkg-deb --info "$OUT/$DEB"
(cd "$OUT" && sha256sum "$DEB" > SHA256SUMS)
