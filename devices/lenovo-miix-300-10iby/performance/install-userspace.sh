#!/usr/bin/env bash
# CI: only install into a fresh TabletOS 0.6.6 rootfs, never the running host.
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(realpath "${1:?CI rootfs directory}")
[[ $EUID == 0 && $root != / && -f $root/usr/share/tabletos/image-version && $(cat "$root/usr/share/tabletos/image-version") == 0.6.6 ]]
[[ -f $root/usr/share/tabletos/miix-performance-kernel && -x $root/usr/bin/python3 ]]
for f in perf_core.py perf_engine.py perf_ui.py perf_cli.py; do
  install -D -m644 "$here/$f" "$root/usr/lib/tabletos/performance/$f"
done
# Fixed wrappers avoid sudo/pkexec and don't expose arbitrary privileged commands.
for pair in 'tabletos-performance-center perf_ui.py' 'tabletos-performance perf_cli.py'; do
  read -r name module <<< "$pair"
  mkdir -p "$root/usr/bin"
  printf '#!/bin/sh\nexec /usr/bin/python3 -B /usr/lib/tabletos/performance/%s "$@"\n' "$module" > "$root/usr/bin/$name"
  chmod 755 "$root/usr/bin/$name"
done
install -D -m644 "$here/tabletos-performance.service" "$root/etc/systemd/system/tabletos-performance.service"
install -D -m644 "$here/tabletos-performance.desktop" "$root/usr/share/applications/tabletos-performance.desktop"
mkdir -p "$root/etc/systemd/journald.conf.d" "$root/etc/modules-load.d" "$root/etc/mpv"
cat > "$root/etc/systemd/journald.conf.d/60-tabletos-performance.conf" <<'JOURNAL'
[Journal]
SystemMaxUse=32M
RuntimeMaxUse=16M
SystemMaxFileSize=8M
RuntimeMaxFileSize=4M
JOURNAL
# On this dedicated image BFQ is built as a module. Runtime only selects it on an SD root.
printf 'bfq\n' > "$root/etc/modules-load.d/tabletos-performance.conf"
# Existing auto-safe hwdec stays in effect. Optional network-video profile;
# yt-dlp is needed for URLs using the ytdl hook (not bundled by this patch).
cat >> "$root/etc/mpv/mpv.conf" <<'MPV'

[tabletos-stream]
hwdec=auto-safe
ytdl-format=bestvideo[height<=720][vcodec^=avc1]+bestaudio/best[height<=720][vcodec^=avc1]/best[height<=720]
MPV
# Lightweight default for supported Phoc/GTK animations; users can override it.
schemas="$root/usr/share/glib-2.0/schemas"
if [[ -x $root/usr/bin/glib-compile-schemas && -f $schemas/org.gnome.desktop.interface.gschema.xml ]]; then
  cat > "$schemas/99_tabletos_performance.gschema.override" <<'SCHEMA'
[org.gnome.desktop.interface]
enable-animations=false
SCHEMA
  chroot "$root" /usr/bin/glib-compile-schemas /usr/share/glib-2.0/schemas
else
  echo 'Warning: animation default unavailable; leaving existing settings unchanged.' >&2
fi
systemctl --root="$root" enable tabletos-performance.service
systemctl --root="$root" is-enabled tabletos-performance.service
# Verify target interpreter, GTK and policy modules without starting a GUI or touching hardware.
chroot "$root" /usr/bin/python3 -B /usr/lib/tabletos/performance/perf_engine.py --self-test
chroot "$root" /usr/bin/tabletos-performance-center --self-test
chroot "$root" /usr/bin/tabletos-health-check --help >/dev/null
# Gate every QEMU boot on fresh service data, not just a successful kernel launch.
cat > "$root/usr/lib/tabletos/performance/boot-check.py" <<'PY'
import sys,time
from perf_core import state_read
for _ in range(20):
    s=state_read()
    if s and s.get('version')=='0.6.6' and s.get('requested') in ('eco','balanced','turbo','stock') and s.get('mem',{}).get('MemTotal',0)>0:
        sys.exit(0)
    time.sleep(1)
sys.exit('Performance service failed to provide real metrics')
PY
cat > "$root/etc/systemd/system/tabletos-boot-marker.service.d/20-performance-engine.conf" <<'UNIT'
[Unit]
Wants=tabletos-performance.service
After=tabletos-performance.service
[Service]
ExecStartPre=/usr/bin/python3 -B /usr/lib/tabletos/performance/boot-check.py
UNIT
