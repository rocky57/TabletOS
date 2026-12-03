#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
STAGE=$(mktemp -d)
trap 'rm -rf -- "$STAGE"' EXIT
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$ROOT/artifacts"
python3 - "$ROOT/tabletos-launcher" <<'PY'
import pathlib, sys
p=pathlib.Path(sys.argv[1]); compile(p.read_text(), str(p), 'exec')
PY
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$ROOT/tabletos.desktop"; fi
install -m 755 "$ROOT/tabletos-launcher" "$STAGE/usr/bin/tabletos-launcher"
install -m 644 "$ROOT/tabletos.desktop" "$STAGE/usr/share/applications/tabletos.desktop"
cat > "$STAGE/DEBIAN/control" <<'CONTROL'
Package: tabletos-shell
Version: 0.5.1
Architecture: all
Maintainer: TabletOS Project <tabletos@localhost>
Depends: python3, python3-gi, gir1.2-gtk-3.0, xdg-utils
Description: Experimental touch-friendly GTK application launcher
 Large touch tiles for web services and existing desktop applications.
 Requires an existing desktop session and browser for streaming services.
CONTROL
dpkg-deb --root-owner-group --build "$STAGE" "$ROOT/artifacts/TabletOS-Shell_0.5.1_all.deb"
dpkg-deb --info "$ROOT/artifacts/TabletOS-Shell_0.5.1_all.deb"
(cd "$ROOT/artifacts" && sha256sum TabletOS-Shell_0.5.1_all.deb > SHA256SUMS)
