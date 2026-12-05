#!/usr/bin/env bash
set -Eeuo pipefail
source /usr/local/lib/tabletos/vm-lab-env.sh
# The documented --unlocked option is ONLY for our disposable, marked VM.
# Never bypass the physical tablet's password or ordinary VM locking policy.
if is_tabletos_lab; then
  echo 'TabletOS Virtual Lab: starting Phosh unlocked' >&2
  exec /usr/libexec/phosh "$@" --unlocked
fi
exec /usr/libexec/phosh "$@"
