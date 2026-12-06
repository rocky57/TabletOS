#!/bin/bash
# TabletOS Phosh 0.7.0 RC: build source packages, never import Testing binaries.
set -Eeuo pipefail
[[ ${TABLETOS_BACKPORT_CONTAINER:-} == yes && -f /.dockerenv && $EUID == 0 ]]
. /etc/os-release
[[ $VERSION_CODENAME == trixie && $(dpkg --print-architecture) == amd64 ]]
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
export DEBFULLNAME='TabletOS CI' DEBEMAIL='tabletos@localhost'
export DEB_BUILD_OPTIONS="nocheck parallel=$(nproc)" DEB_BUILD_PROFILES=nocheck
mkdir -p /out/{repo,logs,source} /build
# Keep the original Debian stable binary sources. Testing and unstable are SOURCE ONLY.
cat >/etc/apt/sources.list.d/tabletos-backport.sources <<'APT'
Types: deb
URIs: https://deb.debian.org/debian
Suites: trixie-backports
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb-src
URIs: https://deb.debian.org/debian
Suites: forky sid
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
APT
# Bootstrap ca-certificates using the image's existing signed Debian sources.
mv /etc/apt/sources.list.d/tabletos-backport.sources /tmp/tabletos-backport.sources
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates
mv /tmp/tabletos-backport.sources /etc/apt/sources.list.d/
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends build-essential fakeroot devscripts dpkg-dev python3 python3-debian debian-keyring locales-all
# Official backports; never lower upstream minimum dependency versions.
apt-get install -y --no-install-recommends -t trixie-backports debhelper libwayland-dev wayland-protocols
# Some later versions of phoc use the newer keyboard library. Prefer official backport if present.
if apt-cache policy libxkbcommon-dev | grep 'trixie-backports' >/dev/null; then
  apt-get install -y --no-install-recommends -t trixie-backports libxkbcommon-dev
fi
useradd -m -s /bin/bash builder
chown builder:builder /build
# Local, CI-only repository for our rebuilt packages. No such APT source is installed on a tablet.
chmod 755 /out /out/repo
printf 'deb [trusted=yes] file:/out/repo ./\n' >/etc/apt/sources.list.d/tabletos-local.list
: >/out/repo/Packages
index_repo(){ (cd /out/repo; dpkg-scanpackages --multiversion . /dev/null > Packages; gzip -n -kf Packages); apt-get -o APT::Update::Error-Mode=any update; }
index_repo
build_one(){
  local package=$1 version=$2 stage dsc src ver f
  stage=/build/$package; mkdir "$stage"; chown builder:builder "$stage"
  cd "$stage"
  # apt verifies source tarball hashes against authenticated Debian Sources indexes.
  runuser -u builder -- apt-get source --download-only --only-source "$package=$version"
  local ds=("$stage"/*.dsc); [[ ${#ds[@]} == 1 && -f ${ds[0]} ]]; dsc=${ds[0]}
  mkdir -p "/out/source/$package"
  cp "$stage"/* "/out/source/$package/"
  runuser -u builder -- dpkg-source -x "$dsc" "$stage/tree"
  src=$stage/tree; cd "$src"
  [[ $(dpkg-parsechangelog -S Source) == "$package" && $(dpkg-parsechangelog -S Version) == "$version" ]]
  # The old Debian 13 Evince package has the GTK3 development API under its old name.
  # Only rename the dependency, never alter Meson API checks or library versions.
  if [[ $package == phosh ]] && grep -q '\blibevince-gtk3-dev\b' debian/control && ! apt-cache show libevince-gtk3-dev 2>/dev/null | grep '^Package:' >/dev/null; then
    apt-cache show libevince-dev | grep '^Package:' >/dev/null
    sed -i 's/\blibevince-gtk3-dev\b/libevince-dev/g' debian/control
  fi
  if [[ $package == phosh ]] && grep -q '\blibhandy-dev\b' debian/control && ! apt-cache show libhandy-dev 2>/dev/null | grep '^Package:' >/dev/null; then
    apt-cache show libhandy-1-dev | grep '^Package:' >/dev/null
    sed -i 's/\blibhandy-dev\b/libhandy-1-dev/g' debian/control
  fi
  # dch changes only packaging metadata. Preserve the exact corresponding source plus change diff.
  ver="${version}+tabletos13.1"
  runuser -u builder -- env DEBFULLNAME="$DEBFULLNAME" DEBEMAIL="$DEBEMAIL" dch --force-distribution --distribution trixie --newversion "$ver" 'Rebuild for TabletOS Debian 13; no upstream feature patches.'
  cp debian/control "/out/source/$package/control.backport"
  cp debian/changelog "/out/source/$package/changelog.backport"
  printf '%s\t%s\t%s\n' "$package" "$version" "$ver" >>/out/source/versions.tsv
  # The local source tree supplies Build-Depends. APT still sees only stable/backport/local binaries.
  apt-get -s --no-install-recommends --no-remove build-dep ./ | tee "/out/logs/$package-build-deps.txt"
  apt-get -y --no-install-recommends --no-remove build-dep ./
  # Unit tests needing a running seat are not run in Docker; real VM testing is a separate mandatory gate.
  runuser -u builder -- env DEB_BUILD_OPTIONS="$DEB_BUILD_OPTIONS" DEB_BUILD_PROFILES="$DEB_BUILD_PROFILES" dpkg-buildpackage -us -uc -b
  cd "$stage"
  local debs=("$stage"/*.deb); [[ ${#debs[@]} -gt 0 && -f ${debs[0]} ]]
  for f in "${debs[@]}"; do
    [[ $(dpkg-deb -f "$f" Architecture) =~ ^(amd64|all)$ ]]
    cp "$f" /out/repo/
  done
  cp "$stage"/*.buildinfo /out/source/"$package"/
  index_repo
}
# Pinned versions from Debian source packages. If a signed index no longer offers
# one, CI stops; do not silently substitute another release.
while read -r pkg ver; do
  [[ $pkg != \#* && -n $pkg ]] || continue
  printf '\n=== Backport %s %s ===\n' "$pkg" "$ver"
  build_one "$pkg" "$ver" 2>&1 | tee "/out/logs/$pkg.log"
done </input/sources.txt
for pkg in phosh phoc; do
  found=0
  for f in /out/repo/"${pkg}"_*.deb; do
    [[ -f $f ]] || continue
    [[ $(dpkg-deb -f "$f" Version) == 0.59.0-1+tabletos13.1 ]] && found=1
  done
  [[ $found == 1 ]]
done
# Record compiler and dependency versions for auditability.
dpkg-query -W -f='${Package}\t${Version}\n' >/out/source/build-environment.tsv
(cd /out/repo; sha256sum *.deb > SHA256SUMS)
echo 'PASS: Phosh and Phoc source rebuilds (not yet a tested installable release).'
