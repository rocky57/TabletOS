#!/usr/bin/env bash
set -Eeuo pipefail
# PAM has already been opened with the same environment by phosh.service.
export XDG_SESSION_TYPE=wayland XDG_SESSION_DESKTOP=phosh XDG_CURRENT_DESKTOP=Phosh:GNOME
# Optional one-boot diagnostic; leave hardware acceleration enabled by default.
if grep -qw 'tabletos.safegraphics=1' /proc/cmdline; then
  export WLR_RENDERER=pixman LIBGL_ALWAYS_SOFTWARE=1
  echo 'TabletOS: requested software-renderer diagnostic' >&2
fi
exec /usr/bin/phosh-session
