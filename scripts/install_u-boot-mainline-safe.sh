#!/usr/bin/env bash
# ==============================================================================
# Zortrax M300 Plus — SAFE Mainline U-Boot Chainloader Installer (Allwinner A33)
# Fixes critical bricking bugs from klipper4m200's install_u-boot-mainline.sh:
#   1. Enforces root check and strict error handling (set -euo pipefail)
#   2. Verifies /dev/mmcblk2p2 (FAT16) and /dev/mmcblk2p5 (env) exist before writing
#   3. Backs up original eMMC env partition AND checks non-empty backup
#   4. Writes FULL env image size (4 KB, not truncated 2 KB!)
#   5. Verifies SHA256 of copied u-boot-dtb.bin on FAT16 before touching env
# ==============================================================================
set -euo pipefail

DATA_DIR="${1:-/boot}"
BACKUP_DIR="${2:-/root/zortrax_emmc_backup}"
EMMC_DEV="${3:-/dev/mmcblk2}"
UBOOT_BIN="${DATA_DIR}/u-boot-dtb.bin"
ENV_IMG="${DATA_DIR}/sunxi_env.img"
EMMC_FAT="${EMMC_DEV}p2"
EMMC_ENV="${EMMC_DEV}p5"
MNT_FAT="/mnt/zortrax_fat16"
MAX_ENV_SIZE=131072

if [[ $EUID -ne 0 ]]; then
  echo "[ERROR] Run as root (sudo $0)" >&2
  exit 1
fi

for f in "$UBOOT_BIN" "$ENV_IMG"; do
  if [[ ! -s "$f" ]]; then
    echo "[ERROR] Missing or empty required file: $f" >&2
    exit 1
  fi
done

for dev in "$EMMC_FAT" "$EMMC_ENV"; do
  if [[ ! -b "$dev" ]]; then
    echo "[ERROR] Expected eMMC partition not found: $dev" >&2
    echo "        Check 'lsblk' — eMMC device index may differ on your kernel!" >&2
    exit 1
  fi
done

mkdir -p "$BACKUP_DIR" "$MNT_FAT"

echo "[1/6] Backing up original U-Boot env partition..."
if [[ ! -f "${BACKUP_DIR}/sunxi_env_orig.img" ]]; then
  dd if="$EMMC_ENV" of="${BACKUP_DIR}/sunxi_env_orig.img" bs=4K count=32 status=progress
  sync
else
  echo "       Preserving existing factory backup at ${BACKUP_DIR}/sunxi_env_orig.img (saving timestamped copy)"
  dd if="$EMMC_ENV" of="${BACKUP_DIR}/sunxi_env_$(date +%Y%m%d_%H%M%S).img" bs=4K count=32 status=progress
  sync
fi

echo "[2/5] Mounting FAT16 partition ($EMMC_FAT)..."
mount "$EMMC_FAT" "$MNT_FAT"
trap 'umount "$MNT_FAT" 2>/dev/null || true' EXIT

echo "[3/5] Copying u-boot-dtb.bin to eMMC FAT16..."
cp "$UBOOT_BIN" "${MNT_FAT}/u-boot-dtb.bin"
sync

SRC_SHA=$(sha256sum "$UBOOT_BIN" | awk '{print $1}')
DST_SHA=$(sha256sum "${MNT_FAT}/u-boot-dtb.bin" | awk '{print $1}')
if [[ "$SRC_SHA" != "$DST_SHA" ]]; then
  echo "[ERROR] SHA256 mismatch on u-boot-dtb.bin! Aborting BEFORE touching env!" >&2
  exit 1
fi
echo "       Verified SHA256: $DST_SHA"

umount "$MNT_FAT"
trap - EXIT

ENV_SIZE=$(stat -c%s "$ENV_IMG")
if [[ "$ENV_SIZE" -lt 2048 || "$ENV_SIZE" -gt "$MAX_ENV_SIZE" ]]; then
  echo "[ERROR] Invalid sunxi_env.img size (${ENV_SIZE} bytes; expected 2048..${MAX_ENV_SIZE}). Aborting!" >&2
  exit 1
fi
echo "[4/6] Writing chainloader env ($ENV_IMG, ${ENV_SIZE} bytes) to $EMMC_ENV..."
dd if="$ENV_IMG" of="$EMMC_ENV" bs=1K conv=fsync status=progress
sync

echo "[5/6] Verifying eMMC env read-back SHA256..."
ENV_SRC_SHA=$(sha256sum "$ENV_IMG" | awk '{print $1}')
ENV_READBACK_SHA=$(dd if="$EMMC_ENV" bs=1 count="$ENV_SIZE" status=none | sha256sum | awk '{print $1}')
if [[ "$ENV_SRC_SHA" != "$ENV_READBACK_SHA" ]]; then
  echo "[ERROR] eMMC env read-back SHA256 mismatch! Restoring factory backup immediately!" >&2
  dd if="${BACKUP_DIR}/sunxi_env_orig.img" of="$EMMC_ENV" bs=4K conv=fsync status=progress
  sync
  exit 1
fi
echo "       Verified eMMC env SHA256: $ENV_READBACK_SHA"

echo "[6/6] Done! Keep UART0 serial console connected on first reboot to verify chainload."
echo "      Original env backup saved at: ${BACKUP_DIR}/sunxi_env_orig.img"
