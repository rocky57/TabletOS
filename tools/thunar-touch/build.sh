#!/usr/bin/env bash
# Run inside the selected Debian container, not on the host or tablet.
set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C
suite=${1:?suite}; [[ $suite == trixie || $suite == forky ]]
. /etc/os-release
[[ $ID == debian && $VERSION_CODENAME == "$suite" ]]
[[ $(dpkg --print-architecture) == amd64 ]]
# Only enable source indexes for the already configured, authenticated Debian repositories.
if [[ -f /etc/apt/sources.list.d/debian.sources ]]; then
 sed -i -E 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/debian.sources
else
 echo 'Expected official Debian deb822 sources' >&2; exit 1
fi
apt-get -o APT::Update::Error-Mode=any update
apt-get --no-install-recommends install -y build-essential dpkg-dev fakeroot python3 xvfb xauth dbus-x11
apt-get --no-install-recommends build-dep -y thunar
mkdir -p /work; cd /work
apt-get source thunar
shopt -s nullglob
src=(thunar-*/debian/changelog); [[ ${#src[@]} == 1 ]]; cd "${src[0]%/debian/changelog}"
base=$(dpkg-parsechangelog -SVersion)
[[ $base =~ ^[0-9][A-Za-z0-9.+~:-]+$ && $base != *tabletos* ]]
python3 /input/patch-thunar.py "$PWD"
mkdir -p /out
# Ship the corresponding source as well as the rebuilt binary.
source_bundle=$(mktemp -d)
cp /work/*.dsc /work/*.orig.tar.* /work/*.debian.tar.* "$source_bundle/"
cp /input/patch-thunar.py /input/build.sh "$source_bundle/"
tar -cJf /out/thunar-touch-source.tar.xz -C "$source_bundle" .
rm -rf "$source_bundle"
export DEB_BUILD_OPTIONS="parallel=2"
xvfb-run -a dpkg-buildpackage -b -us -uc
cd /work
packages=(thunar_*_amd64.deb); [[ ${#packages[@]} == 1 ]]
original=${packages[0]}
[[ $(dpkg-deb -f "$original" Package) == thunar ]]
[[ $(dpkg-deb -f "$original" Version) == "$base" ]]
# Retain the original Debian payload and its dependency versions (thunar-data etc.).
# Only version the patched Thunar binary package, not the shared libraries/data.
mkdir -p /out
stage=$(mktemp -d); trap 'rm -rf "$stage"' EXIT
dpkg-deb -R "$original" "$stage"
python3 - "$stage/DEBIAN/control" "$base" <<'PY2'
from pathlib import Path
import re,sys
p=Path(sys.argv[1]);s=p.read_text();v=sys.argv[2]
s,n=re.subn(r'^Version: '+re.escape(v)+r'$', 'Version: '+v+'+tabletos1',s,flags=re.M);assert n==1
# Preserve the original source version for the binary-only local build.
if not re.search(r'^Source:',s,re.M):s=s.replace('Package: thunar\n','Package: thunar\nSource: thunar ('+v+')\n',1)
p.write_text(s)
PY2
# The code marker is a literal data key referenced by the compiled callback setup.
grep -aFq 'tabletos-touch-context' "$stage/usr/bin/thunar"
dpkg-deb --root-owner-group -b "$stage" /out/thunar-touch.deb
printf '%s\n' "$base" > /out/source-version.txt
printf '%s\n' "$suite" > /out/suite.txt
# Check the actual repackaged Debian binary and its dependency closure in the same suite.
apt-get --no-remove --no-install-recommends install -y /out/thunar-touch.deb
[[ $(dpkg-query -W -f='${Version}' thunar) == "$base+tabletos1" ]]
xvfb-run -a dbus-run-session -- thunar --version
(cd /out; sha256sum thunar-touch.deb source-version.txt suite.txt thunar-touch-source.tar.xz > SHA256SUMS; sha256sum -c SHA256SUMS)
