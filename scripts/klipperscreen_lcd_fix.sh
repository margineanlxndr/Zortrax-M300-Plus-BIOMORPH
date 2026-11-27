#!/usr/bin/env bash
# ==============================================================================
# Zortrax M300 Plus — KlipperScreen LCD Re-init Fix (MTF0397SWI / OTM8019A)
# U-Boot chainloading leaves the MIPI DSI panel in an inconsistent state.
# Reloading the panel-mtf0397swi kernel module before Xorg/KlipperScreen fixes
# blank/garbled screen on boot.
# ==============================================================================
set -euo pipefail

# 1. Reload MIPI panel driver
/sbin/modprobe -r panel-mtf0397swi 2>/dev/null || true
sleep 0.2
/sbin/modprobe panel-mtf0397swi
sleep 0.5

# 2. Verify DRM & FT6236 touch devices
echo "[INFO] DRM devices:"
ls -l /dev/dri/ || true
echo "[INFO] Input devices (look for FT6236 / edt_ft5x06):"
grep -E "Name=" /proc/bus/input/devices || true
