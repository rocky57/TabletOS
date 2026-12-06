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
# AURORA_070_RC4_XKB_COHERENCE
# All binary siblings must match: registry and X11 packages depend on the exact
# libxkbcommon version. Explicitly select a coherent official Debian backport
# family in one transaction, rather than upgrading just libxkbcommon-dev.
XKB_VERSION='1.13.1-1~bpo13+1'
install_xkb_family(){
  local v=$1 p got
  local packages=(libxkbcommon0 libxkbcommon-dev libxkbcommon-x11-0 libxkbcommon-x11-dev libxkbregistry0 libxkbregistry-dev libxkbcommon-tools)
  local args=()
  for p in "${packages[@]}"; do args+=("$p=$v"); done
  apt-cache policy "${packages[@]}" || return 1
  apt-get -s --no-install-recommends --no-remove install "${args[@]}" || return 1
  apt-get -y --no-install-recommends --no-remove install "${args[@]}" || return 1
  for p in "${packages[@]}"; do
    got=$(dpkg-query -W -f='${Version}' "$p") || return 1
    if [[ $got != "$v" ]]; then
      printf 'XKB version mismatch: %s %s != %s\n' "$p" "$got" "$v" >&2; return 1
    fi
    printf '%s\t%s\n' "$p" "$got"
  done
  echo "PASS: coherent Debian backports XKB family $v"
}
# END_AURORA_070_RC4_XKB_COHERENCE
install_xkb_family "$XKB_VERSION" 2>&1 | tee /out/logs/xkb-family.log
# AURORA_070_RC14_ELFUTILS
# Build container only. Keep the four exact ELF/DWARF library/dev siblings
# coherent before preflight and before any real source build. No ELF package
# is added to the tablet runtime allowlist.
ELFUTILS_VERSION='0.196-1~bpo13+2'
install_elfutils_family(){
  local v=$1 p got
  local packages=(libelf1t64 libdw1t64 libelf-dev libdw-dev)
  local optional=(elfutils libasm1t64 libasm-dev libdebuginfod1t64 libdebuginfod-dev libdebuginfod-common debuginfod)
  local args=()
  # Only already installed optional siblings are explicitly upgraded.
  for p in "${optional[@]}"; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null || true) == installed ]]; then
      packages+=("$p")
    fi
  done
  for p in "${packages[@]}"; do args+=("$p=$v"); done
  apt-cache policy "${packages[@]}" || return 1
  apt-get -s --no-install-recommends --no-remove install "${args[@]}" || return 1
  apt-get -y --no-install-recommends --no-remove install "${args[@]}" || return 1
  for p in "${packages[@]}"; do
    got=$(dpkg-query -W -f='${Version}' "$p") || return 1
    [[ $got == "$v" ]] || { printf 'ELFUTILS_VERSION_MISMATCH: %s %s != %s\n' "$p" "$got" "$v" >&2; return 1; }
    printf '%s\t%s\n' "$p" "$got"
  done
  echo "PASS: coherent Debian backports elfutils family $v"
}
# END_AURORA_070_RC14_ELFUTILS
install_elfutils_family "$ELFUTILS_VERSION" 2>&1 | tee /out/logs/elfutils-family.log
# Check that the stable portal is available from the signed Debian binary
# indexes. This is a simulation, not an installation in the build container.
apt-get -s --no-install-recommends --no-remove install xdg-desktop-portal-phosh=0.46.0-2 2>&1 | tee /out/logs/rc14-stable-portal.log
# AURORA_070_RC6_PIDFD_COMPAT
# The wlls example in Phoc 0.59 uses Linux >= 6.13 PIDFD_GET_INFO.
# Trixie's glibc already provides pidfd_getpid (GLIBC_2.39), including
# older-kernel support. Check the real declaration and link symbol now.
verify_pidfd_getpid(){ (
  local tmp
  tmp=$(mktemp -d) || return 1
  trap 'rm -rf -- "$tmp"' EXIT
  cc -std=gnu11 -Wall -Wextra -Werror -x c -o "$tmp/pidfd-probe" - <<'C' || return 1
#define _GNU_SOURCE
#include <sys/pidfd.h>
int main(void) { return pidfd_getpid(-1) == -1 ? 0 : 1; }
C
  test -s "$tmp/pidfd-probe" || return 1
  echo 'PASS: Debian libc pidfd_getpid declaration and link symbol'
); }
verify_pidfd_getpid 2>&1 | tee /out/logs/pidfd-api.log
# END_AURORA_070_RC6_PIDFD_COMPAT
useradd -m -s /bin/bash builder
chown builder:builder /build
# Local, CI-only repository for our rebuilt packages. No such APT source is installed on a tablet.
chmod 755 /out /out/repo
printf 'deb [trusted=yes] file:/out/repo ./\n' >/etc/apt/sources.list.d/tabletos-local.list
: >/out/repo/Packages
index_repo(){ (cd /out/repo; dpkg-scanpackages --multiversion . /dev/null > Packages; gzip -n -kf Packages); apt-get -o APT::Update::Error-Mode=any update; }
index_repo
# AURORA_070_RC3_SOURCE_PREFLIGHT
# Fetch every exact pinned source from authenticated APT indexes before compiling.
# Keep downloaded sources in the same private per-package build directories.
# Do not silently substitute versions or weaken repository verification.
prefetch_one(){ (
  local package=$1 version=$2 build_dir=$3 stage
  stage="$build_dir/$package"
  mkdir "$stage" || return 1
  chown builder:builder "$stage" || return 1
  cd "$stage" || return 1
  runuser -u builder -- apt-get source --download-only --only-source "$package=$version" || return 1
  local ds=("$stage"/*.dsc)
  [[ ${#ds[@]} == 1 && -f ${ds[0]} && ! -L ${ds[0]} ]] || return 1
); }
prefetch_sources(){
  local pins=$1 build_dir=$2 logs=$3 pkg ver extra failed=0 count=0
  local -A seen=()
  while read -r pkg ver extra || [[ -n ${pkg:-} ]]; do
    [[ -n $pkg && $pkg != \#* ]] || continue
    if [[ ! $pkg =~ ^[a-z0-9][a-z0-9+.-]*$ || ! $ver =~ ^[0-9][a-zA-Z0-9.+:~_-]*$ || -n $extra ]]; then
      echo "Invalid source pin: $pkg $ver" >&2; return 1
    fi
    if [[ ${seen[$pkg]:-} == yes ]]; then echo "Duplicate source pin: $pkg" >&2; return 1; fi
    seen[$pkg]=yes; count=$((count+1))
    printf 'Checking source %s %s\n' "$pkg" "$ver"
    if prefetch_one "$pkg" "$ver" "$build_dir" >"$logs/source-$pkg.log" 2>&1; then
      printf 'PASS: source %s %s\n' "$pkg" "$ver"
    else
      printf 'FAIL: source %s %s\n' "$pkg" "$ver" >&2
      # RC13: report exact source versions in the signed APT indexes. Never
      # substitute a newer source automatically or bypass signature checks.
      {
        printf 'SOURCE_PIN_UNAVAILABLE_OR_DOWNLOAD_FAILED: %s %s\n' "$pkg" "$ver"
        printf 'SOURCE_CANDIDATES (current authenticated source indexes):\n'
        apt-cache showsrc --only-source "$pkg" 2>/dev/null |
          awk -v wanted="$pkg" '/^Package: / { p=$2 } /^Version: / && p==wanted { print p, $2 }' |
          sort -u || true
      } >>"$logs/source-$pkg.log"
      cat "$logs/source-$pkg.log" >&2; failed=1
    fi
  done <"$pins"
  [[ $count -gt 0 && $failed == 0 ]] || return 1
  echo 'PASS: all pinned sources downloaded before compilation'
}
# END_AURORA_070_RC3_SOURCE_PREFLIGHT
prefetch_sources /input/sources.txt /build /out/logs
# RC12: verify the external build dependencies of the whole pinned source plan
# before starting the expensive compilation loop. No real APT changes here.
python3 /input/dependency-preflight.py /input/sources.txt /build 2>&1 | tee /out/logs/rc12-dependency-preflight.log
# AURORA_070_RC5_WAYLAND_PROTOCOLS
# 1.47 lacks the text-input-v3 revision 2 API used by bundled wlroots 0.20.
# Rebuild the pinned Debian source in Trixie and use the exact resulting package.
# It contains protocol descriptions, not replacement runtime Wayland libraries.
WAYLAND_PROTOCOLS_VERSION='1.50-1+tabletos13.1'
verify_wayland_protocols(){ (
  local got pcdir xml tmp header token
  got=$(dpkg-query -W -f='${Version}' wayland-protocols) || return 1
  if [[ $got != "$WAYLAND_PROTOCOLS_VERSION" ]]; then
    printf 'Unexpected wayland-protocols package: %s (expected %s)\n' "$got" "$WAYLAND_PROTOCOLS_VERSION" >&2; return 1
  fi
  [[ $(pkg-config --modversion wayland-protocols) == 1.50 ]] || { echo 'Wrong wayland-protocols pkg-config version' >&2; return 1; }
  pcdir=$(pkg-config --variable=pkgdatadir wayland-protocols) || return 1
  [[ -n $pcdir ]] || return 1
  xml="$pcdir/unstable/text-input/text-input-unstable-v3.xml"
  [[ -r $xml ]] || { echo "Missing protocol: $xml" >&2; return 1; }
  tmp=$(mktemp -d) || return 1
  trap 'rm -rf -- "$tmp"' EXIT
  header="$tmp/text-input-unstable-v3-protocol.h"
  wayland-scanner server-header "$xml" "$header" || return 1
  for token in \
      'enum zwp_text_input_v3_action' \
      'ZWP_TEXT_INPUT_V3_ACTION_NONE' \
      'ZWP_TEXT_INPUT_V3_ACTION_SUBMIT' \
      'ZWP_TEXT_INPUT_V3_ERROR_INVALID_ACTION' \
      'ZWP_TEXT_INPUT_V3_ACTION_SINCE_VERSION' \
      'ZWP_TEXT_INPUT_V3_LANGUAGE_SINCE_VERSION' \
      'ZWP_TEXT_INPUT_V3_PREEDIT_HINT_SINCE_VERSION' \
      'enum zwp_text_input_v3_preedit_hint' \
      'zwp_text_input_v3_send_action' \
      'zwp_text_input_v3_send_language' \
      'zwp_text_input_v3_send_preedit_hint' \
      '(*show_input_panel)' '(*hide_input_panel)' '(*set_available_actions)'; do
    grep -Fq "$token" "$header" || { printf 'Missing generated text-input-v3 API: %s\n' "$token" >&2; return 1; }
  done
  printf 'PASS: wayland-protocols %s, text-input-v3 revision 2 API (%s)\n' "$got" "$xml"
); }
install_wayland_protocols(){
  apt-get -s --no-install-recommends --no-remove install "wayland-protocols=$WAYLAND_PROTOCOLS_VERSION" || return 1
  apt-get -y --no-install-recommends --no-remove install "wayland-protocols=$WAYLAND_PROTOCOLS_VERSION" || return 1
  verify_wayland_protocols || return 1
}
# END_AURORA_070_RC5_WAYLAND_PROTOCOLS
# AURORA_070_RC7_GCR_COMPAT
# Testing's gir1.2-gcr-3-dev is a virtual package provided by libgcr-3-dev.
# Trixie has the real development package (including the GIR files), but
# does not advertise that newer virtual name. Preserve version constraints.
patch_phosh_gcr_control(){
  local control=$1
  [[ -f $control && ! -L $control ]] || return 1
  apt-cache show libgcr-3-dev | grep -Fx 'Package: libgcr-3-dev' >/dev/null || {
    echo 'Missing Debian 13 libgcr-3-dev' >&2; return 1;
  }
  python3 - "$control" <<'GCRPY'
import difflib
from pathlib import Path
import re
import sys
p = Path(sys.argv[1])
before = p.read_text()
# Match only a complete Debian package token, including when qualified by :any.
pattern = r'(?<![A-Za-z0-9+.-])gir1\.2-gcr-3-dev(?![A-Za-z0-9+.-])'
after, count = re.subn(pattern, 'libgcr-3-dev', before)
if not count:
    raise SystemExit('Expected Phosh GCR dependency not found; inspect source')
p.write_text(after)
sys.stdout.writelines(difflib.unified_diff(before.splitlines(keepends=True),
                                         after.splitlines(keepends=True),
                                         fromfile='a/debian/control',
                                         tofile='b/debian/control'))
print(f'PASS: Phosh GCR package alias replaced ({count} exact tokens)')
GCRPY
}
verify_phosh_gcr(){
  local gir_dir=${1:-/usr/share/gir-1.0} f
  [[ $(dpkg-query -W -f='${db:Status-Status}' libgcr-3-dev) == installed ]] || {
    echo 'libgcr-3-dev is not installed' >&2; return 1;
  }
  pkg-config --exists gcr-3 || { echo 'Missing gcr-3.pc' >&2; return 1; }
  for f in Gcr-3.gir GcrUi-3.gir; do
    [[ -s $gir_dir/$f ]] || { echo "Missing GCR introspection data: $f" >&2; return 1; }
    dpkg-query -L libgcr-3-dev | grep -Fx "$gir_dir/$f" >/dev/null || {
      echo "GCR GIR file not owned by libgcr-3-dev: $f" >&2; return 1;
    }
  done
  printf 'PASS: libgcr-3-dev %s, pkg-config gcr-3 %s, Gcr/GcrUi GIR files\n' \
    "$(dpkg-query -W -f='${Version}' libgcr-3-dev)" "$(pkg-config --modversion gcr-3)"
}
# END_AURORA_070_RC7_GCR_COMPAT
# AURORA_070_RC8_DCONF_BACKPORT
# Phosh 0.59 uses DConf >= 0.49. Build the actual Debian 51.0 source,
# not a falsified pkg-config version. Keep all installed siblings coherent.
DCONF_VERSION='51.0-2+tabletos13.1'
DCONF_BUILD_PACKAGES=(libdconf1 libdconf-dev dconf-gsettings-backend dconf-service dconf-cli)
verify_dconf_family(){
  local p got
  for p in "${DCONF_BUILD_PACKAGES[@]}"; do
    got=$(dpkg-query -W -f='${db:Status-Status} ${Version}' "$p") || return 1
    if [[ $got != "installed $DCONF_VERSION" ]]; then
      printf 'DConf package mismatch: %s (%s); expected installed %s\n' "$p" "$got" "$DCONF_VERSION" >&2
      return 1
    fi
    printf '%s\t%s\n' "$p" "$got"
  done
  [[ $(pkg-config --modversion dconf) == 51.0 ]] || { echo 'Wrong dconf.pc version' >&2; return 1; }
  pkg-config --atleast-version=0.49 dconf || return 1
  echo 'PASS: DConf 51.0 exact package family and required pkg-config API'
}
install_dconf_family(){
  local p args=()
  for p in "${DCONF_BUILD_PACKAGES[@]}"; do args+=("$p=$DCONF_VERSION"); done
  apt-get -s --no-install-recommends --no-remove install "${args[@]}" || return 1
  apt-get -y --no-install-recommends --no-remove install "${args[@]}" || return 1
  verify_dconf_family || return 1
}
# Check all direct required pkg-config dependencies of upstream 0.59.0
# plus its enabled GTK4 plugin preference dependencies. This does not
# replace Meson: bundled subprojects, tool checks and API/link checks remain.
verify_phosh_pkgconfig(){
  local spec name actual failed=0
  local specs=(
    'appstream >= 1.0.0' 'dconf >= 0.49'
    'libecal-2.0 >= 3.33.1' 'libedataserver-1.2 >= 3.33.1' 'fribidi'
    'gcr-3 >= 3.7.5' 'glib-2.0 >= 2.80' 'gio-2.0 >= 2.80' 'gio-unix-2.0 >= 2.80'
    'gnome-bluetooth-3.0 >= 46.0' 'gmobile >= 0.1.0' 'gmodule-no-export-2.0 >= 2.80'
    'gnome-desktop-3.0 >= 3.26' 'gobject-2.0 >= 2.80' 'gsettings-desktop-schemas >= 47'
    'gtk+-3.0 >= 3.22' 'gtk+-wayland-3.0 >= 3.22' 'gudev-1.0' 'json-glib-1.0'
    'libfeedback-0.0 >= 0.7.0' 'libhandy-1 >= 1.1.90' 'libnm >= 1.14'
    'polkit-agent-1 >= 0.122' 'libsoup-3.0 >= 3.6' 'libsystemd >= 241'
    'mm-glib >= 1.24' 'libsecret-1' 'libpipewire-0.3' 'upower-glib >= 1.90'
    'wayland-client >= 1.14' 'wayland-protocols >= 1.12'
    'libadwaita-1 >= 1.5' 'gtk4 >= 4.12'
  )
  for spec in "${specs[@]}"; do
    name=${spec%% *}
    actual=$(pkg-config --modversion "$name" 2>/dev/null) || actual='missing'
    if pkg-config --exists "$spec"; then
      printf 'PASS: %s (found %s)\n' "$spec" "$actual"
    else
      printf 'FAIL: %s (found %s)\n' "$spec" "$actual" >&2
      failed=1
    fi
  done
  [[ $failed == 0 ]] || return 1
  echo 'PASS: direct Phosh 0.59 pkg-config dependency matrix'
}
# END_AURORA_070_RC8_DCONF_BACKPORT
# AURORA_070_RC9_GNOME_PACKAGING
# Trixie's gnome-pkg-tools 0.22.10 runs the obsolete dh_gnome_clean.
# Debian 0.22.11 removed that step. Rebuild 0.22.13 as CI-only tooling;
# keep the real Debian packaging sequence and the source's requirements.
GNOME_TOOLS_VERSION='0.22.13+tabletos13.1'
verify_gnome_packaging_tools(){
  local got
  got=$(dpkg-query -W -f='${db:Status-Status} ${Version}' gnome-pkg-tools) || return 1
  if [[ $got != "installed $GNOME_TOOLS_VERSION" ]]; then
    printf 'Wrong GNOME packaging tools: %s (expected %s)\n' "$got" "$GNOME_TOOLS_VERSION" >&2
    return 1
  fi
  echo "PASS: CI-only gnome-pkg-tools $GNOME_TOOLS_VERSION"
}
install_gnome_packaging_tools(){
  local arg="gnome-pkg-tools=$GNOME_TOOLS_VERSION"
  apt-get -s --no-install-recommends --no-remove install "$arg" || return 1
  apt-get -y --no-install-recommends --no-remove install "$arg" || return 1
  verify_gnome_packaging_tools || return 1
}
verify_dconf_clean_sequence(){
  local plan
  verify_gnome_packaging_tools || return 1
  # Run as the same unprivileged builder in the actual DConf source tree.
  # This is only a dry run: dpkg-buildpackage still executes real clean.
  plan=$(runuser -u builder -- env DEB_BUILD_OPTIONS="$DEB_BUILD_OPTIONS" DEB_BUILD_PROFILES="$DEB_BUILD_PROFILES" dh clean --no-act 2>&1) || { printf '%s\n' "$plan" >&2; return 1; }
  printf '%s\n' "$plan"
  if grep -Eq '(^|[[:space:]/])dh_gnome_clean([[:space:]]|$)' <<<"$plan"; then
    echo 'Obsolete dh_gnome_clean is still selected; refusing to build.' >&2
    return 1
  fi
  if ! grep -Eq '(^|[[:space:]/])dh_clean([[:space:]]|$)' <<<"$plan"; then
    echo 'Expected normal dh_clean step missing; inspect packaging.' >&2
    return 1
  fi
  echo 'PASS: DConf clean sequence retains dh_clean without obsolete GNOME helper'
}
# END_AURORA_070_RC9_GNOME_PACKAGING
build_one(){
  local package=$1 version=$2 stage dsc src ver f
  stage=/build/$package
  # Reuse the exact source already downloaded and verified during preflight.
  [[ -d $stage && ! -L $stage ]]
  cd "$stage"
  local ds=("$stage"/*.dsc); [[ ${#ds[@]} == 1 && -f ${ds[0]} ]]; dsc=${ds[0]}
  mkdir -p "/out/source/$package"
  cp "$stage"/* "/out/source/$package/"
  runuser -u builder -- dpkg-source -x "$dsc" "$stage/tree"
  src=$stage/tree; cd "$src"
  [[ $(dpkg-parsechangelog -S Source) == "$package" && $(dpkg-parsechangelog -S Version) == "$version" ]]
  if [[ $package == phoc ]]; then
    [[ $version == 0.59.0-1 ]]
    runuser -u builder -- python3 /input/patch-wlls.py examples/wlls.c >"/out/source/$package/wlls-backport.patch"
    test -s "/out/source/$package/wlls-backport.patch"
    cat "/out/source/$package/wlls-backport.patch"
    echo 'PASS: wlls Trixie compatibility patch, source diff retained'
  fi
  # The old Debian 13 Evince package has the GTK3 development API under its old name.
  # Only rename the dependency, never alter Meson API checks or library versions.
  if [[ $package == phosh ]] && grep -q '\blibevince-gtk3-dev\b' debian/control && ! apt-cache show libevince-gtk3-dev 2>/dev/null | grep '^Package:' >/dev/null; then
    apt-cache show libevince-dev | grep '^Package:' >/dev/null
    sed -i 's/\blibevince-gtk3-dev\b/libevince-dev/g' debian/control
  fi
  if [[ $package == phosh || $package == phosh-osk-stevia ]] && grep -q '\blibhandy-dev\b' debian/control && ! apt-cache show libhandy-dev 2>/dev/null | grep '^Package:' >/dev/null; then
    apt-cache show libhandy-1-dev | grep '^Package:' >/dev/null
    sed -i 's/\blibhandy-dev\b/libhandy-1-dev/g' debian/control
  fi
  if [[ $package == phosh ]]; then
    [[ $version == 0.59.0-1 ]]
    patch_phosh_gcr_control debian/control 2>&1 | tee /out/logs/phosh-gcr-control.log
  fi
  # Record packaging changes and the exact wlls backport source diff.
  ver="${version}+tabletos13.1"
  local note='Rebuild for TabletOS Debian 13; no upstream feature patches.'
  if [[ $package == phoc ]]; then
    note='Rebuild for TabletOS Debian 13; use libc pidfd_getpid in wlls example for older kernel compatibility.'
  elif [[ $package == phosh ]]; then
    note='Rebuild for TabletOS Debian 13; use real libgcr-3-dev package name for GCR GIR development files.'
  fi
  runuser -u builder -- env DEBFULLNAME="$DEBFULLNAME" DEBEMAIL="$DEBEMAIL" dch --force-distribution --distribution trixie --newversion "$ver" "$note"
  cp debian/control "/out/source/$package/control.backport"
  cp debian/changelog "/out/source/$package/changelog.backport"
  printf '%s\t%s\t%s\n' "$package" "$version" "$ver" >>/out/source/versions.tsv
  # Native GTK requirement from the authenticated portal source Cargo.toml.
  # Do not silently downgrade Rust feature flags or falsify pkg-config.
  if [[ $package == xdg-desktop-portal-phosh ]]; then
    grep -Eq 'features[[:space:]]*=[[:space:]]*\[.*"v4_20"' Cargo.toml
    apt-get -s --no-install-recommends --no-remove satisfy "libgtk-4-dev (>= 4.20)"
    apt-get -y --no-install-recommends --no-remove satisfy "libgtk-4-dev (>= 4.20)"
    pkg-config --atleast-version=4.20 gtk4
  fi
  # The local source tree supplies Build-Depends. APT still sees only stable/backport/local binaries.
  apt-get -s --no-install-recommends --no-remove build-dep ./ | tee "/out/logs/$package-build-deps.txt"
  apt-get -y --no-install-recommends --no-remove build-dep ./
  if [[ $package == dconf ]]; then
    verify_dconf_clean_sequence 2>&1 | tee /out/logs/dconf-clean-sequence.log
  fi
  if [[ $package == phosh ]]; then
    verify_phosh_gcr 2>&1 | tee /out/logs/phosh-gcr-api.log
    verify_dconf_family 2>&1 | tee /out/logs/phosh-dconf-api.log
    verify_phosh_pkgconfig 2>&1 | tee /out/logs/phosh-pkgconfig.log
  fi
  if [[ $package == phoc || $package == phosh ]]; then
    verify_wayland_protocols
    verify_pidfd_getpid
  fi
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
  if [[ $pkg == gnome-pkg-tools ]]; then
    install_gnome_packaging_tools 2>&1 | tee /out/logs/gnome-packaging-tools.log
  fi
  if [[ $pkg == dconf ]]; then
    install_dconf_family 2>&1 | tee /out/logs/dconf-family.log
  fi
  if [[ $pkg == wayland-protocols ]]; then
    install_wayland_protocols 2>&1 | tee /out/logs/wayland-protocols-api.log
  fi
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
