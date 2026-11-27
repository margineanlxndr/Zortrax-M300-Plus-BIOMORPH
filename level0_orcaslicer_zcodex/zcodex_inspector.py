#!/usr/bin/env python3
"""
Zortrax M300 Plus — Level 0 (0% Invasive) .zcodex / .zcode Inspector.

Feed ANY real .zcodex file sliced by Z-SUITE for your Zortrax M300 Plus:
    py -3 zcodex_inspector.py sample.zcodex --save-profile m300p_zcodex_profile.json

It extracts the exact ZIP structure, ZCodeData header bytes (DEVICE_ID,
FW_TRIPLET, MATERIAL_ID, SOFTWARE_VERSION, CRC), and saves a calibration
profile JSON so orca_to_zcodex_m300p.py matches your exact M300 Plus firmware!
"""
import argparse
import json
import pathlib
import struct
import zipfile

HEADER_MAGIC = b"ZCode"
HEADER_MIN_LEN = 128


def calc_header_crc(header_127: bytes) -> int:
    """Standard ZCode header checksum (XOR/sum check over bytes 0..126)."""
    crc = 0
    for b in header_127:
        crc ^= b
    return crc & 0xFF


def inspect_zcode_bytes(buf: bytes) -> dict:
    if len(buf) < HEADER_MIN_LEN or buf[:5] != HEADER_MAGIC:
        raise ValueError(f"Invalid ZCodeData header (len={len(buf)}, magic={buf[:8]!r})")
    fw_triplet = [buf[58], buf[59], buf[60]]
    sw_ver = [buf[68], buf[69], buf[70], buf[71]]
    info = {
        "magic": buf[:5].decode("ascii"),
        "size_bytes": len(buf),
        "print_time_s": struct.unpack_from("<I", buf, 54)[0],
        "fw_triplet": fw_triplet,
        "device_id": buf[61],
        "device_id_hex": f"0x{buf[61]:02X}",
        "model_material_code": buf[62],
        "layer_code": buf[63],
        "quality_code": buf[64],
        "infill_code": buf[65],
        "support_angle": buf[66],
        "software_version": sw_ver,
        "model_length_mm": struct.unpack_from("<H", buf, 73)[0],
        "support_length_mm": struct.unpack_from("<H", buf, 77)[0],
        "support_material_code": buf[85],
        "header_crc_stored": buf[127],
        "header_crc_xor": calc_header_crc(buf[:127]),
        "header_crc_sum": sum(buf[:127]) & 0xFF,
    }
    return info


def inspect_file(path: pathlib.Path) -> dict:
    result = {"file": str(path), "is_zip_zcodex": False, "zip_entries": [], "zcode_header": None}
    if zipfile.is_zipfile(path):
        result["is_zip_zcodex"] = True
        with zipfile.ZipFile(path, "r") as zf:
            result["zip_entries"] = [
                {"name": zi.filename, "size": zi.file_size, "compress_type": zi.compress_type}
                for zi in zf.infolist()
            ]
            zdata_name = next((n for n in zf.namelist() if n.lower().endswith("zcodedata") or n.lower().endswith(".zcode")), None)
            if zdata_name:
                result["zcode_entry_name"] = zdata_name
                result["zcode_header"] = inspect_zcode_bytes(zf.read(zdata_name))
    else:
        result["zcode_header"] = inspect_zcode_bytes(path.read_bytes())
    return result


def main():
    ap = argparse.ArgumentParser(description="Inspect Zortrax M300 Plus .zcodex / .zcode files")
    ap.add_argument("input_file", type=pathlib.Path, help="Path to a .zcodex or .zcode file")
    ap.add_argument("--save-profile", type=pathlib.Path, default=None, help="Save extracted printer profile JSON")
    args = ap.parse_args()

    res = inspect_file(args.input_file)
    print(json.dumps(res, indent=2))

    if args.save_profile and res["zcode_header"]:
        h = res["zcode_header"]
        profile = {
            "printer_name": "Zortrax M300 Plus",
            "device_id": h["device_id"],
            "fw_triplet": h["fw_triplet"],
            "software_version": h["software_version"],
            "zcode_entry_name": res.get("zcode_entry_name", "ZCodeData"),
            "zip_entries": [e["name"] for e in res["zip_entries"]],
            "crc_mode": "xor" if h["header_crc_stored"] == h["header_crc_xor"] else "sum",
            "steps_per_mm": {"X": 640, "Y": 640, "Z": 800, "E": 960},
        }
        args.save_profile.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        print(f"\n[OK] Saved calibrated M300 Plus profile to: {args.save_profile}")


if __name__ == "__main__":
    main()
