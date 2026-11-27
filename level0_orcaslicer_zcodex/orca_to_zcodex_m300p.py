#!/usr/bin/env python3
"""
Zortrax M300 Plus — Level 0 (0% Invasive) Pure-Python OrcaSlicer -> .zcodex Converter.

Zero hardware modifications, zero firmware flashing, 100% reversible!
Inspired by MarcinKowalik-AGH/Zortrax-Inventure-OrcaSlicer-integration, adapted
for Zortrax M300 Plus (300x300x300 single-extruder, .zcodex ZIP container).

Usage (CLI or OrcaSlicer Post-Processing):
    py -3 orca_to_zcodex_m300p.py input.gcode --output model.zcodex
    py -3 orca_to_zcodex_m300p.py input.gcode --profile m300p_zcodex_profile.json
"""
import argparse
import json
import math
import os
import pathlib
import re
import struct
import sys
import zipfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

HEADER_MAGIC = b"ZCode"
HEADER_LEN = 128

# Default M300 Plus profile (override with --profile extracted from a real Z-SUITE .zcodex!)
DEFAULT_PROFILE = {
    "printer_name": "Zortrax M300 Plus",
    "device_id": 0x0C,             # Calibrate with zcodex_inspector.py on 1 Z-SUITE .zcodex!
    "fw_triplet": [2, 6, 17],      # Matches Firmware 2.6.17-M300_Plus
    "software_version": [2, 32, 0, 0],
    "zcode_entry_name": "ZCodeData",
    "crc_mode": "xor",
    "steps_per_mm": {"X": 640.0, "Y": 640.0, "Z": 800.0, "E": 960.0},
    "bed_size_mm": [300.0, 300.0, 300.0],
}

MATERIAL_CODES = {
    "Z-ABS": 0x00,
    "Z-ULTRAT": 0x01,
    "Z-HIPS": 0x02,
    "Z-GLASS": 0x03,
    "Z-PETG": 0x04,
    "Z-PCABS": 0x05,
    "Z-PLA": 0x09,
    "Z-ASA": 0x0A,
    "Z-NYLON": 0x0B,
    "EXTERNAL": 0xFF,
}

# Classic ZCode binary opcodes
OP_HOME = 0x01
OP_SET_SPEED = 0x02
OP_MOVE_XYZ = 0x03
OP_SET_EXTRUDER_TEMP = 0x05
OP_SET_BED_TEMP = 0x06
OP_SET_FAN = 0x07
OP_WAIT_EXTRUDER_TEMP = 0x08
OP_WAIT_BED_TEMP = 0x09
OP_END_PRINT = 0xFF


@dataclass
class OrcaMetadata:
    material: str = "Z-ABS"
    layer_height: float = 0.19
    infill_pct: int = 20
    nozzle_temp: int = 260
    bed_temp: int = 80
    print_time_s: int = 0
    filament_mm: float = 0.0


def parse_orca_metadata(lines: List[str]) -> OrcaMetadata:
    meta = OrcaMetadata()
    for line in lines[:250] + lines[-120:]:
        s = line.strip()
        if not s.startswith(";"):
            continue
        if "material=" in s.lower():
            m = re.search(r"material\s*=\s*([A-Za-z0-9_\- ]+)", s, re.I)
            if m:
                meta.material = m.group(1).strip().upper()
        elif "layer_height" in s.lower():
            m = re.search(r"layer_height\s*[=:]\s*([0-9.]+)", s, re.I)
            if m:
                meta.layer_height = float(m.group(1))
        elif "sparse_infill_density" in s.lower() or "infill=" in s.lower():
            m = re.search(r"(?:sparse_infill_density|infill)\s*[=:]\s*([0-9]+)", s, re.I)
            if m:
                meta.infill_pct = int(m.group(1))
        elif "filament used [mm]" in s.lower():
            m = re.search(r"([0-9.]+)", s.split("=")[-1])
            if m:
                meta.filament_mm = float(m.group(1))
        elif "estimated printing time" in s.lower():
            h = re.search(r"(\d+)h", s)
            mn = re.search(r"(\d+)m", s)
            sc = re.search(r"(\d+)s", s)
            meta.print_time_s = (
                (int(h.group(1)) * 3600 if h else 0)
                + (int(mn.group(1)) * 60 if mn else 0)
                + (int(sc.group(1)) if sc else 0)
            )
    return meta


def pack_packet(opcode: int, payload: bytes) -> bytes:
    """Length-prefixed ZCode packet: [len][opcode][payload]."""
    body = bytes([opcode & 0xFF]) + payload
    if len(body) > 255:
        raise ValueError(f"Packet too large: {len(body)} bytes")
    return bytes([len(body)]) + body


def build_header(meta: OrcaMetadata, profile: dict, total_e_mm: float, est_time_s: float) -> bytes:
    buf = bytearray(HEADER_LEN)
    buf[0:5] = HEADER_MAGIC
    buf[5] = 0x01  # Format version

    pt = meta.print_time_s if meta.print_time_s > 0 else int(est_time_s)
    struct.pack_into("<I", buf, 54, max(1, pt))

    fw = profile.get("fw_triplet", [2, 6, 17])
    buf[58], buf[59], buf[60] = fw[0] & 0xFF, fw[1] & 0xFF, fw[2] & 0xFF
    buf[61] = int(profile.get("device_id", 0x0C)) & 0xFF
    buf[62] = MATERIAL_CODES.get(meta.material, 0xFF)
    buf[63] = int(round(meta.layer_height * 100)) & 0xFF
    buf[64] = 0x01  # Normal quality
    buf[65] = min(100, max(0, meta.infill_pct)) & 0xFF
    buf[66] = 30    # Default support angle

    sw = profile.get("software_version", [2, 32, 0, 0])
    for i in range(4):
        buf[68 + i] = sw[i] & 0xFF

    fil_mm = int(round(meta.filament_mm if meta.filament_mm > 0 else total_e_mm))
    struct.pack_into("<H", buf, 73, min(65535, max(0, fil_mm)))
    buf[85] = 0xFF  # Single extruder (no separate support material)

    if profile.get("crc_mode", "xor") == "sum":
        buf[127] = sum(buf[:127]) & 0xFF
    else:
        crc = 0
        for b in buf[:127]:
            crc ^= b
        buf[127] = crc & 0xFF
    return bytes(buf)


def convert_gcode_to_zcode(gcode_text: str, profile: dict) -> Tuple[bytes, dict]:
    lines = gcode_text.splitlines()
    meta = parse_orca_metadata(lines)

    # Auto-detect M200 Plus (200x200x180) vs M300 Plus (300x300x300) from ORCA METADATA header
    profile = dict(profile)
    header_scan = "\n".join(lines[:40]).lower()
    if "m200 plus" in header_scan or "m200plus" in header_scan:
        profile["printer_name"] = "Zortrax M200 Plus"
        profile["bed_size_mm"] = [200.0, 200.0, 180.0]

    steps = profile["steps_per_mm"]
    bed_x, bed_y, bed_z = profile["bed_size_mm"]

    abs_xyz = True
    abs_e = True
    x = y = z = e = 0.0
    f_mm_min = 3000.0
    total_e = 0.0
    est_time = 0.0
    move_count = 0
    clipped_moves = 0

    packets = bytearray()
    param_re = re.compile(r"([XYZEFSP])([-+]?[0-9]*\.?[0-9]+)")

    for raw in lines:
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].upper()
        params = {k: float(v) for k, v in param_re.findall(line[len(cmd):].upper())}

        if cmd == "G90":
            abs_xyz = True
        elif cmd == "G91":
            abs_xyz = False
        elif cmd == "M82":
            abs_e = True
        elif cmd == "M83":
            abs_e = False
        elif cmd == "G92":
            if "E" in params:
                e = params["E"]
            if "X" in params:
                x = params["X"]
            if "Y" in params:
                y = params["Y"]
            if "Z" in params:
                z = params["Z"]
        elif cmd == "G28":
            packets.extend(pack_packet(OP_HOME, b"\x07"))
            x = y = z = 0.0
        elif cmd in ("M104", "M109") and "S" in params:
            t = int(round(max(0.0, min(300.0, params["S"]))))
            meta.nozzle_temp = t if t > 0 else meta.nozzle_temp
            op = OP_WAIT_EXTRUDER_TEMP if cmd == "M109" else OP_SET_EXTRUDER_TEMP
            packets.extend(pack_packet(op, struct.pack("<H", t)))
        elif cmd in ("M140", "M190") and "S" in params:
            t = int(round(max(0.0, min(120.0, params["S"]))))
            meta.bed_temp = t if t > 0 else meta.bed_temp
            op = OP_WAIT_BED_TEMP if cmd == "M190" else OP_SET_BED_TEMP
            packets.extend(pack_packet(op, struct.pack("<H", t)))
        elif cmd == "M106":
            s_val = int(round(max(0.0, min(255.0, params.get("S", 255.0)))))
            packets.extend(pack_packet(OP_SET_FAN, bytes([s_val])))
        elif cmd == "M107":
            packets.extend(pack_packet(OP_SET_FAN, b"\x00"))
        elif cmd in ("G0", "G1"):
            if "F" in params and params["F"] > 0:
                f_mm_min = params["F"]
                speed_mm_s = max(1, min(65535, int(round(f_mm_min / 60.0))))
                packets.extend(pack_packet(OP_SET_SPEED, struct.pack("<H", speed_mm_s)))

            nx = params["X"] if ("X" in params and abs_xyz) else (x + params.get("X", 0.0))
            ny = params["Y"] if ("Y" in params and abs_xyz) else (y + params.get("Y", 0.0))
            nz = params["Z"] if ("Z" in params and abs_xyz) else (z + params.get("Z", 0.0))

            if "E" in params:
                de = (params["E"] - e) if abs_e else params["E"]
                ne = params["E"] if abs_e else (e + params["E"])
            else:
                de = 0.0
                ne = e

            # Clamp safely to M300 Plus 300x300x300 envelope
            cx = max(0.0, min(bed_x, nx))
            cy = max(0.0, min(bed_y, ny))
            cz = max(0.0, min(bed_z, nz))
            if (cx, cy, cz) != (nx, ny, nz):
                clipped_moves += 1

            dist = math.sqrt((cx - x) ** 2 + (cy - y) ** 2 + (cz - z) ** 2)
            if dist > 0 and f_mm_min > 0:
                est_time += dist / (f_mm_min / 60.0)
            if de > 0:
                total_e += de

            sx = int(round(cx * steps["X"]))
            sy = int(round(cy * steps["Y"]))
            sz = int(round(cz * steps["Z"]))
            se = int(round(de * steps["E"]))
            packets.extend(pack_packet(OP_MOVE_XYZ, struct.pack("<iiii", sx, sy, sz, se)))

            x, y, z, e = cx, cy, cz, ne
            move_count += 1

    packets.extend(pack_packet(OP_END_PRINT, b""))
    header = build_header(meta, profile, total_e, est_time)
    zcode_bytes = header + bytes(packets)

    stats = {
        "printer": profile["printer_name"],
        "device_id": f"0x{profile['device_id']:02X}",
        "material": meta.material,
        "nozzle_temp": meta.nozzle_temp,
        "bed_temp": meta.bed_temp,
        "moves": move_count,
        "clipped_moves": clipped_moves,
        "filament_mm": round(total_e, 2),
        "est_time_s": int(round(est_time)),
        "zcode_size_bytes": len(zcode_bytes),
    }
    return zcode_bytes, stats


def write_zcodex(
    zcode_bytes: bytes,
    stats: dict,
    out_path: pathlib.Path,
    profile: dict,
    reference_zcodex: Optional[pathlib.Path] = None,
) -> None:
    entry_name = profile.get("zcode_entry_name", "ZCodeData")
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(entry_name, zcode_bytes)
        zf.writestr("m300p_biomorph_meta.json", json.dumps(stats, indent=2))
        # If user provides a reference .zcodex from Z-SUITE, preserve auxiliary preview/UI files
        if reference_zcodex and zipfile.is_zipfile(reference_zcodex):
            with zipfile.ZipFile(reference_zcodex, "r") as ref:
                for name in ref.namelist():
                    if name != entry_name and name != "m300p_biomorph_meta.json":
                        zf.writestr(name, ref.read(name))


def main():
    ap = argparse.ArgumentParser(description="Convert OrcaSlicer G-code to Zortrax M300 Plus .zcodex (Level 0)")
    ap.add_argument("input_gcode", type=pathlib.Path, help="Input .gcode or .gcode.pp from OrcaSlicer")
    ap.add_argument("--output", "-o", type=pathlib.Path, default=None, help="Output .zcodex path")
    ap.add_argument("--profile", type=pathlib.Path, default=None, help="Calibrated profile JSON from zcodex_inspector.py")
    ap.add_argument("--reference-zcodex", type=pathlib.Path, default=None, help="Optional Z-SUITE .zcodex to clone preview/UI assets")
    ap.add_argument("--emit-zcode", action="store_true", help="Also emit raw .zcode alongside .zcodex")
    args = ap.parse_args()

    profile = dict(DEFAULT_PROFILE)
    if args.profile and args.profile.exists():
        profile.update(json.loads(args.profile.read_text(encoding="utf-8")))

    gcode_text = args.input_gcode.read_text(encoding="utf-8", errors="replace")
    zcode_bytes, stats = convert_gcode_to_zcode(gcode_text, profile)

    # Support OrcaSlicer SLIC3R_PP_OUTPUT_NAME environment variable automatically
    if args.output:
        out_path = args.output
    elif os.environ.get("SLIC3R_PP_OUTPUT_NAME"):
        out_path = pathlib.Path(os.environ["SLIC3R_PP_OUTPUT_NAME"]).with_suffix(".zcodex")
    else:
        out_path = args.input_gcode.with_suffix(".zcodex")

    write_zcodex(zcode_bytes, stats, out_path, profile, args.reference_zcodex)
    if args.emit_zcode:
        out_path.with_suffix(".zcode").write_bytes(zcode_bytes)

    print(f"[OK] Generated {out_path} ({out_path.stat().st_size} bytes)")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
