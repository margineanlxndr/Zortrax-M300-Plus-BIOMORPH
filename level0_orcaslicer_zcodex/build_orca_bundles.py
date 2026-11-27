#!/usr/bin/env python3
"""
Generate 1-click importable OrcaSlicer .orca_printer bundles for:
  1. Zortrax M300 Plus (300 x 300 x 300 mm, 0.4 mm nozzle)
  2. Zortrax M200 Plus (200 x 200 x 180 mm, 0.4 mm nozzle)

Each .orca_printer bundle contains:
  - printer/<name>.json
  - process/0.14mm Fine, 0.19mm Standard, 0.29mm Draft
  - filament/Z-ABS, Z-ULTRAT, Z-PETG, Z-PLA, Z-HIPS, Z-ASA Pro, Z-GLASS, External PLA
  - bundle_structure.json (native OrcaSlicer 'Import Configs' format)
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
        "preset_name": "Zortrax M300 Plus 0.4 nozzle",
        "bed_x": 300,
        "bed_y": 300,
        "bed_z": 300,
        "max_speed_xy": 150,
        "max_accel_xy": 1200,
        "retract_len": "2.5",
        "prime_x_end": 120,
    },
    {
        "model": "Zortrax M200 Plus",
        "preset_name": "Zortrax M200 Plus 0.4 nozzle",
        "bed_x": 200,
        "bed_y": 200,
        "bed_z": 180,
        "max_speed_xy": 150,
        "max_accel_xy": 1500,
        "retract_len": "2.2",
        "prime_x_end": 100,
    },
]

PROCESS_SPECS = [
    ("0.14mm Fine", "0.14", "0.20", "4", "4", "40", "65", "800"),
    ("0.19mm Standard", "0.19", "0.24", "3", "4", "55", "90", "1000"),
    ("0.29mm Draft", "0.29", "0.30", "3", "3", "65", "110", "1200"),
]

# Tuned for Zortrax M200 Plus / M300 Plus stock hotend & 12V cooling fans (max 50% fan on ABS/PETG!)
FILAMENT_SPECS = [
    # (name, type, nozzle, nozzle_first, bed, bed_first, fan_min, fan_max, close_layers, flow, vol_speed)
    ("Z-ABS",        "ABS",  270, 275,  80,  85,  0, 20, 4, 0.98, 10),
    ("Z-ULTRAT",     "ABS",  270, 275,  80,  85,  0, 20, 4, 0.98, 10),
    ("Z-HIPS",       "HIPS", 255, 260,  80,  85,  0, 25, 4, 0.98, 10),
    ("Z-ASA Pro",    "ASA",  270, 275,  90,  95,  0, 20, 4, 0.98, 10),
    ("Z-PETG",       "PETG", 240, 245,  70,  75, 15, 40, 3, 0.98, 11),
    ("Z-GLASS",      "PETG", 245, 250,  70,  75, 15, 40, 3, 0.98, 10),
    ("Z-PLA",        "PLA",  210, 215,  55,  60, 30, 55, 2, 0.98, 12),
    ("External PLA", "PLA",  205, 210,  55,  60, 30, 55, 2, 0.98, 12),
]


def load_reference_templates():
    with zipfile.ZipFile(REF_BUNDLE, "r") as zf:
        base_printer = json.loads(zf.read("printer/Zortrax Inventure 0.4 nozzle - single.json").decode("utf-8"))
        base_process = json.loads(zf.read("process/0.20mm Standard @Zortrax Inventure 0.4 nozzle - single.json").decode("utf-8"))
        base_filament = json.loads(zf.read("filament/Z-PETG.json").decode("utf-8"))
    return base_printer, base_process, base_filament


def build_bundle(spec, base_printer, base_process, base_filament):
    pname = spec["preset_name"]
    bx, by, bz = spec["bed_x"], spec["bed_y"], spec["bed_z"]
    default_proc = f"0.19mm Standard @{pname}"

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
    pr["default_filament_profile"] = ["Z-ABS"]
    pr["gcode_flavor"] = "marlin"
    pr["nozzle_diameter"] = ["0.4"]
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
        "G1 X10 Y10 Z0.3 F1800\n"
        f"G1 X{spec['prime_x_end']} E9.0 F1000\n"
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
    for label, lh, flh, walls, top_bot, outer_spd, inner_spd, accel in PROCESS_SPECS:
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
        proc_entries[f"process/{proc_name}.json"] = pc

    # 3. Filament JSONs
    fil_entries = {}
    compat_all = [p["preset_name"] for p in PRINTERS]
    for fname, ftype, noz, noz1, bed, bed1, fmin, fmax, clayers, flow, vspd in FILAMENT_SPECS:
        fl = copy.deepcopy(base_filament)
        fl["name"] = f"{fname} @Zortrax Plus"
        fl["filament_settings_id"] = [f"{fname} @Zortrax Plus"]
        fl["filament_type"] = [ftype]
        fl["compatible_printers"] = compat_all
        fl["nozzle_temperature"] = [str(noz)]
        fl["nozzle_temperature_initial_layer"] = [str(noz1)]
        fl["hot_plate_temp"] = [str(bed)]
        fl["hot_plate_temp_initial_layer"] = [str(bed1)]
        fl["textured_plate_temp"] = [str(bed)]
        fl["textured_plate_temp_initial_layer"] = [str(bed1)]
        fl["eng_plate_temp"] = [str(bed)]
        fl["eng_plate_temp_initial_layer"] = [str(bed1)]
        fl["fan_min_speed"] = [str(fmin)]
        fl["fan_max_speed"] = [str(fmax)]
        fl["close_fan_the_first_x_layers"] = [str(clayers)]
        fl["filament_flow_ratio"] = [str(flow)]
        fl["filament_max_volumetric_speed"] = [str(vspd)]
        fil_entries[f"filament/{fname} @Zortrax Plus.json"] = fl

    # 4. Write .orca_printer ZIP bundle
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    printer_path = f"printer/{pname}.json"
    bundle_meta = {
        "bundle_id": f"_{pname}_{ts}",
        "bundle_type": "printer config bundle",
        "printer_preset_name": pname,
        "printer_config": [printer_path],
        "process_config": list(proc_entries.keys()),
        "filament_config": list(fil_entries.keys()),
    }

    out_bundle = OUT_DIR / f"{pname}.orca_printer"
    with zipfile.ZipFile(out_bundle, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(printer_path, json.dumps(pr, indent=4))
        for k, v in proc_entries.items():
            zf.writestr(k, json.dumps(v, indent=4))
        for k, v in fil_entries.items():
            zf.writestr(k, json.dumps(v, indent=4))
        zf.writestr("bundle_structure.json", json.dumps(bundle_meta))

    # Also save standalone machine JSON
    standalone = OUT_DIR / f"{pname.replace(' ', '_')}.json"
    standalone.write_text(json.dumps(pr, indent=4), encoding="utf-8")
    print(f"[OK] Built {out_bundle.name} ({out_bundle.stat().st_size} bytes, {1 + len(proc_entries) + len(fil_entries)} presets)")


def main():
    base_printer, base_process, base_filament = load_reference_templates()
    for spec in PRINTERS:
        build_bundle(spec, base_printer, base_process, base_filament)


if __name__ == "__main__":
    main()
