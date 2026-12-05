#!/usr/bin/env bash
# CI: only install into a fresh experimental rootfs, not the live system.
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(realpath "${1:?CI rootfs directory}")
[[ $EUID == 0 && $root != / && -f $root/usr/share/tabletos/image-version && $(cat "$root/usr/share/tabletos/image-version") == 0.6.6 ]]
for f in /usr/bin/eglinfo /usr/bin/vainfo /usr/bin/ffmpeg /usr/bin/gsettings /usr/bin/busctl; do
  [[ -x $root$f ]] || { echo "Missing Health Check dependency: $f" >&2; exit 1; }
done
chroot "$root" /usr/bin/python3 -B -c 'import pyudev,gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk,GLib,Gio'
# These operations run in the target only. No schema writes here.
for pair in 'org.gnome.desktop.a11y.applications screen-keyboard-enabled' 'org.gnome.settings-daemon.peripherals.touchscreen orientation-lock'; do
  read -r schema key <<< "$pair"
  if ! chroot "$root" /usr/bin/env GSETTINGS_BACKEND=memory /usr/bin/gsettings get "$schema" "$key"; then
    echo "Warning: optional mode setting unavailable: $pair; runtime will report it." >&2
  fi
done
for f in mode_manager.py health_check.py health_gl.py health-h264.mp4; do
  install -D -m644 "$here/$f" "$root/usr/lib/tabletos/performance/$f"
done
# perf_core is installed later by install-userspace.sh, before the final image.
for pair in 'tabletos-mode mode_manager.py' 'tabletos-health-check health_check.py'; do
  read -r name module <<< "$pair"
  mkdir -p "$root/usr/bin"
  printf '#!/bin/sh\nexec /usr/bin/python3 -B /usr/lib/tabletos/performance/%s "$@"\n' "$module" > "$root/usr/bin/$name"
  chmod 755 "$root/usr/bin/$name"
done
install -D -m644 "$here/tabletos-mode.desktop" "$root/etc/xdg/autostart/tabletos-mode.desktop"
install -D -m644 "$here/tabletos-health.desktop" "$root/usr/share/applications/tabletos-health.desktop"
# Validate the installed code syntax without launching a GUI or touching hardware.
chroot "$root" /usr/bin/python3 -B -c 'from pathlib import Path; p=Path("/usr/lib/tabletos/performance"); [compile((p/n).read_text(),n,"exec") for n in ("mode_manager.py","health_check.py","health_gl.py")]'
chroot "$root" /usr/bin/tabletos-mode --help >/dev/null
printf 'PASS: Tablet Experience and Health Check installed\n'
