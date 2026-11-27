#!/usr/bin/env python3
"""Automated tests for Level 0 OrcaSlicer -> .zcodex converter & inspector."""
import pathlib
import tempfile
import zipfile
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import orca_to_zcodex_m300p as conv
import zcodex_inspector as insp

SAMPLE_GCODE = """
; ===== ORCA METADATA BEGIN =====
; printer=Zortrax M300 Plus
; material=Z-ABS
; layer_height=0.19
; infill=20
; ===== ORCA METADATA END =====
G90
M83
M140 S80
M104 S260
G28
M190 S80
M109 S260
M106 S102
G1 X10 Y10 Z0.3 F1800
G1 X120 E9.0 F1000
G1 X120 Y120 E9.0 F2400
G1 X350 Y350 Z310 F3000 ; out-of-bounds test -> must clamp to 300x300x300!
G1 E-3.0 F1800
M104 S0
M140 S0
M107
; estimated printing time (normal mode) = 12m 34s
; filament used [mm] = 18.0
"""


def run_tests():
    zbytes, stats = conv.convert_gcode_to_zcode(SAMPLE_GCODE, conv.DEFAULT_PROFILE)
    assert zbytes[:5] == b"ZCode", "Invalid ZCode magic"
    assert len(zbytes) > 128, "Missing packet payload"
    assert stats["moves"] == 5, f"Expected 5 moves, got {stats['moves']}"
    assert stats["clipped_moves"] == 1, f"Expected 1 clamped OOB move, got {stats['clipped_moves']}"
    assert stats["material"] == "Z-ABS"

    with tempfile.TemporaryDirectory() as td:
        out_zcodex = pathlib.Path(td) / "test_cube.zcodex"
        conv.write_zcodex(zbytes, stats, out_zcodex, conv.DEFAULT_PROFILE)
        assert zipfile.is_zipfile(out_zcodex), "Output .zcodex is not a valid ZIP"

        res = insp.inspect_file(out_zcodex)
        assert res["is_zip_zcodex"] is True
        h = res["zcode_header"]
        assert h["magic"] == "ZCode"
        assert h["device_id"] == conv.DEFAULT_PROFILE["device_id"]
        assert h["header_crc_stored"] == h["header_crc_xor"], "Header CRC mismatch!"
        assert h["print_time_s"] == 12 * 60 + 34

    print("[PASS] All Level 0 OrcaSlicer -> .zcodex converter & inspector tests passed!")
    print("Stats:", stats)


if __name__ == "__main__":
    run_tests()
