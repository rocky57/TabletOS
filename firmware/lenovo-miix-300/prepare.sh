#!/usr/bin/env bash
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
[[ $# == 2 || $# == 3 ]] || { echo 'Usage: prepare.sh dan25ww.exe NEW_OUTPUT_DIR [setup.bin]' >&2; exit 2; }
exe=$(realpath "$1"); out=$2
[[ ! -e $out ]] || { echo 'STOP: output already exists' >&2; exit 1; }
mkdir -m 700 -- "$out"
args=(); if [[ $# == 3 ]]; then args=(--setup "$(realpath "$3")"); fi
python3 "$here/extract-bios.py" "$exe" "$out/original" "${args[@]}"
python3 "$here/patch-bios.py" "$out/original/bios.original.bin" "$out/research"
python3 "$here/verify-bios.py" "$out/original/bios.original.bin" "$out/research"
echo "Finished offline analysis: $out. DO NOT FLASH these files."
