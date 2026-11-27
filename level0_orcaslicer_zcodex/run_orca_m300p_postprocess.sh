#!/usr/bin/env bash
# Zortrax M300 Plus — Level 0 (0% Invasive) OrcaSlicer Post-Processing Launcher (Linux/macOS)
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [[ -f "${SCRIPT_DIR}/m300p_zcodex_profile.json" ]]; then
  exec python3 -u "${SCRIPT_DIR}/orca_to_zcodex_m300p.py" --profile "${SCRIPT_DIR}/m300p_zcodex_profile.json" "$@"
else
  exec python3 -u "${SCRIPT_DIR}/orca_to_zcodex_m300p.py" "$@"
fi
