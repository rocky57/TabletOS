#!/usr/bin/env bash
# Use Debian's own current archive keyring/debootstrap, never disable signature checks.
set -Eeuo pipefail
arch=${1:?architecture}; output=${2:?output directory}
case "$arch:$(uname -m)" in amd64:x86_64|arm64:aarch64) ;; *) echo 'Wrong native runner'; exit 2;; esac
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
[[ ! -e $output ]]
parent=$(realpath "$(dirname "$output")"); name=$(basename "$output")
docker run --rm --privileged \
  --env GITHUB_RUN_NUMBER --env GITHUB_RUN_ATTEMPT --env GITHUB_RUN_ID --env GITHUB_SHA --mount "type=bind,src=$repo,dst=/repo,readonly" --mount "type=bind,src=$parent,dst=/out" \
  debian:13-slim bash -euc 'apt-get update && apt-get install -y --no-install-recommends debootstrap debian-archive-keyring ca-certificates mount gpgv python3 && bash /repo/common/system/build-rootfs.sh "$1" "/out/$2"' _ "$arch" "$name"
