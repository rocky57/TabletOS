#!/usr/bin/env bash
# Disposable Debian Forky build container only; never install on the tablet.
set -Eeuo pipefail
[[ $EUID == 0 && -f /.dockerenv && ${TABLETOS_AURORA_CI:-} == yes ]]
. /etc/os-release
[[ $VERSION_CODENAME == forky && $(dpkg --print-architecture) == amd64 ]]
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
export DEBFULLNAME='TabletOS CI' DEBEMAIL='tabletos@localhost'
export DEB_BUILD_OPTIONS='nocheck parallel=2' DEB_BUILD_PROFILES=nocheck
base=0.59.0-1
version=${base}+tabletosaurora080.2
mkdir -p /out/{packages,source,logs} /build
# Debian's current authenticated Forky indexes. No sid binaries or untrusted repo.
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates build-essential fakeroot devscripts dpkg-dev python3 quilt debian-keyring
# Use the exact trust configuration already selected by the Debian image.
# APT treats .gpg and .pgp Signed-By strings as different even if they refer
# to the same keyring. Never introduce a second stanza with a guessed key.
python3 /input/test-apt-sources.py --require-apt 2>&1 | tee /out/logs/apt-source-regression.log
# Real local DEB upgrade and rollback in an isolated temporary dpkg database.
python3 /input/test-local-apt.py --require-real-apt 2>&1 | tee /out/logs/local-apt-regression.log
python3 /input/apt-sources.py --etc /etc/apt | tee /out/logs/apt-source-preflight.log
apt-get -o APT::Update::Error-Mode=any update
apt-cache policy phosh | tee /out/logs/phosh-policy.txt
apt-cache showsrc --only-source phosh | awk '/^Version:/{print}' | tee /out/logs/source-candidates.txt
candidate=$(apt-cache policy phosh | awk '/Candidate:/{print $2;exit}')
[[ $candidate == "$base" || $candidate =~ ^0\.59\.0-1\+b[0-9]+$ ]] || { echo "Forky binary candidate changed: $candidate. Review source pin $base before building." >&2; exit 1; }
useradd -m -s /bin/bash builder
chown builder:builder /build
cd /build
runuser -u builder -- apt-get source --download-only --only-source "phosh=$base"
[[ -f phosh_${base}.dsc ]]
runuser -u builder -- dpkg-source -x "phosh_${base}.dsc" tree
cd tree
[[ $(dpkg-parsechangelog -S Version) == "$base" ]]
# Build dependencies for the exact downloaded control file. Never remove packages.
apt-get -s --no-install-recommends --no-remove build-dep ./ | tee /out/logs/build-deps-plan.txt
apt-get -y --no-install-recommends --no-remove build-dep ./
runuser -u builder -- python3 /input/native-patch.py /build/tree | tee /out/logs/native-changes.json
# Record the changes in the Debian quilt patch stack, include corresponding source.
runuser -u builder -- env EDITOR=true VISUAL=true QUILT_PATCHES=debian/patches dpkg-source --commit . tabletos-aurora-native.patch
runuser -u builder -- env DEBFULLNAME="$DEBFULLNAME" DEBEMAIL="$DEBEMAIL" dch --force-distribution --distribution UNRELEASED --newversion "$version" 'TabletOS Aurora 0.8.0-dev2 native grid/dock, home gestures, task selection, control center and lockscreen visuals; upstream authentication preserved.'
# Preserve source package; do not strip source, licenses or native Debian packaging.
runuser -u builder -- env DEB_BUILD_OPTIONS="$DEB_BUILD_OPTIONS" DEB_BUILD_PROFILES="$DEB_BUILD_PROFILES" dpkg-buildpackage -F -us -uc 2>&1 | tee /out/logs/build-native.log
cd /build
shopt -s nullglob
packages=( *.deb ); [[ ${#packages[@]} -gt 0 ]]
for p in "${packages[@]}"; do
  [[ $(dpkg-deb -f "$p" Version) == "$version" ]]
  cp "$p" /out/packages/
done
[[ -f /out/packages/phosh_${version}_amd64.deb && -f /out/packages/phosh-common_${version}_all.deb ]]
# Validate the actual rebuilt executable contains the compiled C marker.
mkdir /tmp/aurora-binary; dpkg-deb -x "/out/packages/phosh_${version}_amd64.deb" /tmp/aurora-binary
[[ -x /tmp/aurora-binary/usr/libexec/phosh ]]
for marker in 'Aurora Shell 0.8.0-dev2 native app grid ready' 'Aurora native home gestures ready' 'Aurora native window selector ready' 'Aurora native control center ready'; do
  grep -aF "$marker" /tmp/aurora-binary/usr/libexec/phosh >/dev/null || { echo "Missing compiled marker: $marker"; exit 1; }
done
# A source package is usable only with all referenced original/debian tarballs.
cp "phosh_${version}.dsc" /out/source/
for f in phosh_*.orig.tar.* "phosh_${version}".debian.tar.* "phosh_${version}"*.buildinfo "phosh_${version}"*.changes; do [[ -f $f ]] && cp "$f" /out/source/; done
[[ -n $(find /out/source -name '*.orig.tar.*' -print -quit) && -n $(find /out/source -name '*.debian.tar.*' -print -quit) ]]
(cd /out/source; sha256sum -- * > SHA256SUMS)
(cd /out/packages; sha256sum -- *.deb > SHA256SUMS)
chmod -R a+rX /out
printf 'PASS: Aurora native package family, compiled marker, corresponding source and checksums\n'
