#!/usr/bin/env bash
set -Eeuo pipefail
out=${1:?output config}
# Debian signed repository, no third-party distro kernel config or host config.
docker run --rm --platform linux/amd64 debian:13-slim bash -ec '
  apt-get update >&2
  pkg=$(apt-cache depends linux-image-amd64 | awk '\''$1 == "Depends:" && $2 ~ /^linux-image-[0-9].*-amd64$/ {print $2; exit}'\'')
  test -n "$pkg"
  cd /tmp; apt-get download "$pkg" >&2
  mkdir extracted; dpkg-deb -x ./*.deb extracted
  set -- extracted/boot/config-*
  test "$#" = 1 && test -s "$1"
  cat "$1"
' > "$out"
grep -qx CONFIG_EFI_MIXED=y "$out"
