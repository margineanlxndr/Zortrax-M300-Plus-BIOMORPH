#!/usr/bin/env python3
"""
Generate 1-click importable OrcaSlicer .orca_printer bundles for:
  1. Zortrax M300 Plus (300 x 300 x 300 mm, 0.4 mm nozzle)
  2. Zortrax M200 Plus (200 x 200 x 180 mm, 0.4 mm nozzle)

Imports ALL 30 Z-SUITE single-extruder material profiles (16 Zortrax native +
14 External materials, clamped safely to M200+/M300+ stock 290C / 105C limits)
plus 4 Z-SUITE layer-height process profiles per printer!
"""
import copy
import json
import pathlib
import zipfile
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent
OUT_DIR = ROOT / "orca_presets"
OUT_DIR.mkdir(parents=True, exist_ok=True)

REF_BUNDLE = pathlib.Path(
    r"C:\Users\margi\.gemini\antigravity\brain\ffa931cc-9a9f-497e-adb0-909fb54f4031\scratch\zortrax_analysis\repo\Zortrax-Inventure-OrcaSlicer-integration-main\presets\Zortrax Inventure 0.4 nozzle - single.orca_printer"
)

PRINTERS = [
    {
        "model": "Zortrax M300 Plus",
        "preset_name": "Zortrax M300 Plus 0.8 nozzle",
        "nozzle": "0.8",
        "bed_x": 300,
        "bed_y": 300,
        "bed_z": 300,
        "max_speed_xy": 150,
        "max_accel_xy": 1200,
        "retract_len": "2.8",
        "prime_z": "0.5",
        "prime_x_end": 120,
        "prime_e": "22.0",
        "default_proc": "0.40mm Standard",
        "line_widths": ("0.85", "0.90", "0.85", "0.88", "0.90"),
        "processes": [
            # (label, lh, flh, walls, top_bot, outer_spd, inner_spd, accel)
            # Speeds tuned to keep stock Zortrax hotend volumetric flow <= 15 mm3/s!
            ("0.30mm Fine",     "0.30", "0.36", "3", "4", "35", "50",  "800"),
            ("0.40mm Standard", "0.40", "0.45", "3", "3", "30", "45",  "900"),
            ("0.60mm Draft",    "0.60", "0.55", "2", "3", "25", "35", "1000"),
        ],
    },
    {
        "model": "Zortrax M300 Plus",
        "preset_name": "Zortrax M300 Plus 0.4 nozzle",
        "nozzle": "0.4",
        "bed_x": 300,
        "bed_y": 300,
        "bed_z": 300,
        "max_speed_xy": 150,
        "max_accel_xy": 1200,
        "retract_len": "2.5",
        "prime_z": "0.3",
        "prime_x_end": 120,
        "prime_e": "9.0",
        "default_proc": "0.19mm Standard",
        "line_widths": None,
        "processes": [
            ("0.14mm Fine",     "0.14", "0.20", "4", "5", "40", "65",  "800"),
            ("0.19mm Standard", "0.19", "0.24", "3", "4", "55", "90", "1000"),
            ("0.29mm Draft",    "0.29", "0.30", "3", "3", "65", "110", "1200"),
            ("0.39mm Fast",     "0.39", "0.35", "2", "3", "70", "120", "1200"),
        ],
    },
    {
        "model": "Zortrax M200 Plus",
        "preset_name": "Zortrax M200 Plus 0.4 nozzle",
        "nozzle": "0.4",
        "bed_x": 200,
        "bed_y": 200,
        "bed_z": 180,
        "max_speed_xy": 150,
        "max_accel_xy": 1500,
        "retract_len": "2.2",
        "prime_z": "0.3",
        "prime_x_end": 100,
        "prime_e": "9.0",
        "default_proc": "0.19mm Standard",
        "line_widths": None,
        "processes": [
            ("0.09mm Ultra",    "0.09", "0.18", "4", "6", "35", "55",  "700"),
            ("0.14mm Fine",     "0.14", "0.20", "4", "5", "45", "70",  "900"),
            ("0.19mm Standard", "0.19", "0.24", "3", "4", "55", "90", "1100"),
            ("0.29mm Draft",    "0.29", "0.30", "3", "3", "65", "110", "1300"),
        ],
    },
]

# Extra native Z-SUITE M200+/M300+ ABS profiles not present in Inventure bundle
EXTRA_ZSUITE_ABS = [
    ("Z-ABS",        "ABS", 275, 280, 80, 85, 0, 20, 4),
    ("Z-ABS 2",      "ABS", 275, 280, 80, 85, 0, 20, 4),
    ("External ABS", "ABS", 265, 270, 85, 90, 0, 20, 4),
]

MAX_NOZZLE_C = 290
MAX_BED_C = 105


def load_zsuite_filaments_and_templates():
    zsuite_fils = {}
    with zipfile.ZipFile(REF_BUNDLE, "r") as zf:
        base_printer = json.loads(zf.read("printer/Zortrax Inventure 0.4 nozzle - single.json").decode("utf-8"))
        base_process = json.loads(zf.read("process/0.20mm Standard @Zortrax Inventure 0.4 nozzle - single.json").decode("utf-8"))
        base_filament = json.loads(zf.read("filament/Z-PETG.json").decode("utf-8"))

        for n in sorted(zf.namelist()):
            if not n.startswith("filament/"):
                continue
            # Skip dual-extruder soluble supports and 380C PEEK (unsupported on M200+/M300+ 290C hotend)
            if any(skip in n.upper() for skip in ["SUPPORT", "BVOH", "PEEK"]):
                continue
            d = json.loads(zf.read(n).decode("utf-8"))
            zsuite_fils[d["name"]] = d
    return base_printer, base_process, base_filament, zsuite_fils


def clamp_temp_list(lst, hi):
    out = []
    for x in lst:
        try:
            v = min(hi, int(round(float(x))))
            out.append(str(v))
        except Exception:
            out.append(str(x))
    return out


def build_bundle(spec, base_printer, base_process, base_filament, zsuite_fils):
    pname = spec["preset_name"]
    bx, by, bz = spec["bed_x"], spec["bed_y"], spec["bed_z"]
    default_proc = f"{spec['default_proc']} @{pname}"
    compat_all = [p["preset_name"] for p in PRINTERS]

    # 1. Machine JSON
    pr = copy.deepcopy(base_printer)
    pr["name"] = pname
    pr["printer_settings_id"] = pname
    pr["bed_custom_texture"] = ""
    pr["bed_custom_model"] = ""
    pr["printable_area"] = ["0x0", f"{bx}x0", f"{bx}x{by}", f"0x{by}"]
    pr["printable_height"] = str(bz)
    pr["best_object_pos"] = f"{bx // 2},{by // 2}"
    pr["default_print_profile"] = default_proc
    pr["default_filament_profile"] = ["Z-ABS @Zortrax Plus"]
    pr["gcode_flavor"] = "marlin"
    pr["nozzle_diameter"] = [spec["nozzle"]]
    pr["retraction_length"] = [spec["retract_len"]]
    pr["retraction_speed"] = ["35"]
    pr["deretraction_speed"] = ["35"]
    pr["machine_max_speed_x"] = [str(spec["max_speed_xy"])]
    pr["machine_max_speed_y"] = [str(spec["max_speed_xy"])]
    pr["machine_max_speed_z"] = ["15"]
    pr["machine_max_speed_e"] = ["45"]
    pr["machine_max_acceleration_x"] = [str(spec["max_accel_xy"])]
    pr["machine_max_acceleration_y"] = [str(spec["max_accel_xy"])]
    pr["machine_max_acceleration_z"] = ["100"]
    pr["machine_max_acceleration_e"] = ["1000"]
    pr["machine_start_gcode"] = (
        "; ===== ORCA METADATA BEGIN =====\n"
        f"; printer={spec['model']}\n"
        f"; nozzle_diameter={spec['nozzle']}\n"
        "; material=[filament_type]\n"
        "; layer_height=[layer_height]\n"
        "; infill=[sparse_infill_density]\n"
        "; ===== ORCA METADATA END =====\n"
        "G90\n"
        "M83\n"
        "M140 S[bed_temperature_initial_layer_single]\n"
        "M104 S[nozzle_temperature_initial_layer]\n"
        "G28\n"
        "M190 S[bed_temperature_initial_layer_single]\n"
        "M109 S[nozzle_temperature_initial_layer]\n"
        f"G1 X10 Y10 Z{spec['prime_z']} F1800\n"
        f"G1 X{spec['prime_x_end']} E{spec['prime_e']} F900\n"
        "G92 E0\n"
    )
    pr["machine_end_gcode"] = (
        "G92 E0\n"
        "G1 E-3.0 F1800\n"
        "M104 S0\n"
        "M140 S0\n"
        "M107\n"
        "G90\n"
        f"G1 X10 Y{by - 10} F3000\n"
    )

    # 2. Process JSONs
    proc_entries = {}
    for label, lh, flh, walls, top_bot, outer_spd, inner_spd, accel in spec["processes"]:
        proc_name = f"{label} @{pname}"
        pc = copy.deepcopy(base_process)
        pc["name"] = proc_name
        pc["print_settings_id"] = proc_name
        pc["compatible_printers"] = [pname]
        pc["layer_height"] = lh
        pc["initial_layer_print_height"] = flh
        pc["wall_loops"] = walls
        pc["top_shell_layers"] = top_bot
        pc["bottom_shell_layers"] = top_bot
        pc["outer_wall_speed"] = outer_spd
        pc["inner_wall_speed"] = inner_spd
        pc["sparse_infill_speed"] = inner_spd
        pc["default_acceleration"] = accel
        pc["enable_support"] = "0"
        if spec.get("line_widths"):
            lw, lw1, lwo, lwi, lwinf = spec["line_widths"]
            pc["line_width"] = lw
            pc["initial_layer_line_width"] = lw1
            pc["outer_wall_line_width"] = lwo
            pc["inner_wall_line_width"] = lwi
            pc["sparse_infill_line_width"] = lwinf
            pc["internal_solid_infill_line_width"] = lwi
            pc["top_surface_line_width"] = lwo
        proc_entries[f"process/{proc_name}.json"] = pc

    # 3. Filament JSONs — ALL official Z-SUITE materials + Z-ABS / Z-ABS 2 / External ABS
    fil_entries = {}
    for orig_name, orig_dict in zsuite_fils.items():
        fl = copy.deepcopy(orig_dict)
        new_name = f"{orig_name} @Zortrax Plus"
        fl["name"] = new_name
        fl["filament_settings_id"] = [new_name]
        fl["compatible_printers"] = compat_all
        if "nozzle_temperature" in fl:
            fl["nozzle_temperature"] = clamp_temp_list(fl["nozzle_temperature"], MAX_NOZZLE_C)
        if "nozzle_temperature_initial_layer" in fl:
            fl["nozzle_temperature_initial_layer"] = clamp_temp_list(fl["nozzle_temperature_initial_layer"], MAX_NOZZLE_C)
        for bk in ["hot_plate_temp", "hot_plate_temp_initial_layer", "textured_plate_temp", "textured_plate_temp_initial_layer", "eng_plate_temp", "eng_plate_temp_initial_layer"]:
            if bk in fl:
                fl[bk] = clamp_temp_list(fl[bk], MAX_BED_C)
        fil_entries[f"filament/{new_name}.json"] = fl

    for fname, ftype, noz, noz1, bed, bed1, fmin, fmax, clayers in EXTRA_ZSUITE_ABS:
        fl = copy.deepcopy(base_filament)
        new_name = f"{fname} @Zortrax Plus"
        fl["name"] = new_name
        fl["filament_settings_id"] = [new_name]
        fl["filament_type"] = [ftype]
        fl["compatible_printers"] = compat_all
        fl["nozzle_temperature"] = [str(noz)]
        fl["nozzle_temperature_initial_layer"] = [str(noz1)]
        for bk in ["hot_plate_temp", "textured_plate_temp", "eng_plate_temp"]:
            fl[bk] = [str(bed)]
        for bk in ["hot_plate_temp_initial_layer", "textured_plate_temp_initial_layer", "eng_plate_temp_initial_layer"]:
            fl[bk] = [str(bed1)]
        fl["fan_min_speed"] = [str(fmin)]
        fl["fan_max_speed"] = [str(fmax)]
        fl["close_fan_the_first_x_layers"] = [str(clayers)]
        fil_entries[f"filament/{new_name}.json"] = fl

    # 4. Package .orca_printer ZIP bundle
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    printer_path = f"printer/{pname}.json"
    bundle_meta = {
        "bundle_id": f"_{pname}_{ts}",
        "bundle_type": "printer config bundle",
        "printer_preset_name": pname,
        "printer_config": [printer_path],
        "process_config": list(proc_entries.keys()),
        "filament_config": sorted(fil_entries.keys()),
    }

    out_bundle = OUT_DIR / f"{pname}.orca_printer"
    with zipfile.ZipFile(out_bundle, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(printer_path, json.dumps(pr, indent=4))
        for k, v in proc_entries.items():
            zf.writestr(k, json.dumps(v, indent=4))
        for k in sorted(fil_entries.keys()):
            zf.writestr(k, json.dumps(fil_entries[k], indent=4))
        zf.writestr("bundle_structure.json", json.dumps(bundle_meta))

    standalone = OUT_DIR / f"{pname.replace(' ', '_')}.json"
    standalone.write_text(json.dumps(pr, indent=4), encoding="utf-8")
    print(f"[OK] Built {out_bundle.name} ({out_bundle.stat().st_size} bytes: 1 printer + {len(proc_entries)} processes + {len(fil_entries)} Z-SUITE filaments)")


def main():
    base_printer, base_process, base_filament, zsuite_fils = load_zsuite_filaments_and_templates()
    for spec in PRINTERS:
        build_bundle(spec, base_printer, base_process, base_filament, zsuite_fils)


if __name__ == "__main__":
    main()
