#!/usr/bin/env bash
set -Eeuo pipefail
# PAM has already been opened with the same environment by phosh.service.
export XDG_SESSION_TYPE=wayland XDG_SESSION_DESKTOP=phosh XDG_CURRENT_DESKTOP=Phosh:GNOME
# The v0.6.2 TCG VM repeatedly crashed inside llvmpipe AVX2 VPGATHERDD.
# Limit the software renderer only in VMs. Keep hardware i915/Crocus on Miix.
if systemd-detect-virt --vm --quiet; then
  export GALLIUM_OVERRIDE_CPU_CAPS=sse4.1 LP_NATIVE_VECTOR_WIDTH=128
  echo 'TabletOS graphics profile: VM Mesa SSE4.1 / 128-bit vectors' >&2
fi
# Optional one-boot diagnostic on either hardware or a VM; never the default
# on physical Miix. Not a substitute for testing the hardware renderer.
if grep -qw 'tabletos.safegraphics=1' /proc/cmdline; then
  export WLR_RENDERER=pixman LIBGL_ALWAYS_SOFTWARE=1
  export GALLIUM_OVERRIDE_CPU_CAPS=sse2 LP_NATIVE_VECTOR_WIDTH=128
  echo 'TabletOS graphics profile: requested software-renderer diagnostic' >&2
fi
# Commit test-only settings BEFORE the GNOME session reads them. PAM should
# have started the user bus; bound the wait and retain diagnostics on failure.
source /usr/local/lib/tabletos/vm-lab-env.sh
if is_tabletos_lab; then
  export GSETTINGS_BACKEND=dconf XDG_CONFIG_HOME=/home/tablet/.config
  export XDG_RUNTIME_DIR="/run/user/$(id -u)"
  export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
  for attempt in {1..20}; do
    [[ -S $XDG_RUNTIME_DIR/bus ]] && break
    sleep 1
  done
  if [[ -S $XDG_RUNTIME_DIR/bus ]] && configure_lab_idle; then
    echo 'TabletOS Virtual Lab: DConf idle=0 and lock-enabled=false verified' >&2
  else
    echo 'TabletOS Virtual Lab: unable to persist idle settings before session' >&2
  fi
fi
exec /usr/bin/phosh-session
