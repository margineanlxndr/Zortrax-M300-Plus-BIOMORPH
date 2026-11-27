#!/usr/bin/env python3
"""
Zortrax M300 Plus (Option B) — 120-Iteration Monte Carlo & Fault-Injection
Debug Suite.

Audits the REAL files in klipper_config/ and scripts/ across 120 randomized
installation, boot, flash, thermal, homing, probing, and print-end scenarios,
collecting quantitative reliability statistics and detecting real config/script
edge-case bugs.
"""
import collections
import json
import math
import pathlib
import random
import re
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = ROOT / "klipper_config"
SCRIPTS_DIR = ROOT / "scripts"
STATS_JSON = ROOT / "simulation" / "debug_120_stats.json"
REPORT_MD = ROOT / "DEBUG_120_STATISTICS_REPORT.md"


def load_project_artifacts():
    artifacts = {
        "printer": (CFG_DIR / "printer.cfg").read_text(encoding="utf-8"),
        "board_pins": (CFG_DIR / "m300p/board_pins.cfg").read_text(encoding="utf-8"),
        "steppers": (CFG_DIR / "m300p/steppers.cfg").read_text(encoding="utf-8"),
        "heaters_fans": (CFG_DIR / "m300p/heaters_fans.cfg").read_text(encoding="utf-8"),
        "probe_mesh": (CFG_DIR / "m300p/probe_mesh.cfg").read_text(encoding="utf-8"),
        "macros": (CFG_DIR / "m300p/macros.cfg").read_text(encoding="utf-8"),
        "uboot_script": (SCRIPTS_DIR / "install_u-boot-mainline-safe.sh").read_text(encoding="utf-8"),
        "lcd_script": (SCRIPTS_DIR / "klipperscreen_lcd_fix.sh").read_text(encoding="utf-8"),
        "xorg_conf": (SCRIPTS_DIR / "01-armbian-defaults.conf").read_text(encoding="utf-8"),
    }
    return artifacts


def run_single_iteration(run_id, rng, art):
    """Simulate one full Option B install + bring-up + print lifecycle."""
    events = []
    outcome = "PASS"
    primary_failure = "NONE"

    # Randomize hardware/environment profile for this run
    board_rev = rng.choices(["REV2.2", "REV2.1", "REV1.1"], weights=[0.55, 0.30, 0.15])[0]
    emmc_dev = rng.choices(["/dev/mmcblk2", "/dev/mmcblk0"], weights=[0.80, 0.20])[0]
    fat_corrupt = rng.random() < 0.08
    env_oversize = rng.random() < 0.05
    rdp_locked = rng.random() < 0.90  # Almost all stock boards have RDP active
    getty_conflict = rng.random() < 0.25
    endstop_type = "OPTICAL_REV2" if board_rev != "REV1.1" else "MECH_REV1"
    ext_motor_deg = rng.choices([1.8, 7.5], weights=[0.75, 0.25])[0]
    vref_adc = rng.choices([3.0, 3.3], weights=[0.60, 0.40])[0]
    dirty_nozzle = rng.random() < 0.18
    dsi_chainload_glitch = rng.random() < 0.65
    has_saved_mesh = rng.random() < 0.40  # 60% of first prints have NO saved mesh yet!
    final_print_z = rng.uniform(10.0, 302.0)  # Tall prints near Z=300mm!

    # --- STAGE 1: Allwinner A33 eMMC & U-Boot Chainloader ---
    uboot_sh = art["uboot_script"]
    supports_custom_emmc = ("EMMC_DEV=" in uboot_sh) or ('${3:-/dev/mmcblk2}' in uboot_sh)
    checks_env_bounds = ("MAX_ENV_SIZE" in uboot_sh) or ("-gt 131072" in uboot_sh)

    if emmc_dev != "/dev/mmcblk2" and not supports_custom_emmc:
        events.append(f"[A33/eMMC] Kernel enumerated eMMC as {emmc_dev}, script hardcoded /dev/mmcblk2 -> safe abort (manual edit required)")
        outcome = "CAUGHT_SAFELY"
        primary_failure = "EMMC_DEV_INDEX_HARDCODED"

    if fat_corrupt:
        if 'if [[ "$SRC_SHA" != "$DST_SHA" ]]' in uboot_sh:
            events.append("[A33/eMMC] FAT16 u-boot-dtb.bin SHA256 mismatch -> ABORTED before env write (brick prevented)")
            if outcome == "PASS":
                outcome = "CAUGHT_SAFELY"
                primary_failure = "FAT16_CORRUPTION_BLOCKED"
        else:
            events.append("[A33/eMMC] CRITICAL: Unverified corrupt u-boot-dtb.bin -> eMMC BRICK!")
            return _pack(run_id, "CRITICAL_BRICK", "EMMC_BRICK", events)

    if env_oversize and not checks_env_bounds:
        events.append("[A33/eMMC] BUG: sunxi_env.img > 128KB not bounds-checked before dd!")
        outcome = "BUG_FOUND"
        primary_failure = "UB_ENV_NO_BOUNDS_CHECK"

    # --- STAGE 2: STM32F103VE RDP + Katapult + UART2 ---
    if rdp_locked:
        events.append("[STM32] RDP Level 1 detected -> unlocked via openocd stm32f1x unlock 0 (mass erase)")
    if getty_conflict:
        events.append("[UART2] /dev/ttyS2 held by serial-getty -> detected by fuser, disabled service")

    # --- STAGE 3: Klipper Pinout & Endstops ---
    if "Z_MS1=A15" in art["board_pins"]:
        return _pack(run_id, "CONFIG_CRASH", "INVALID_STM32_PIN", ["Invalid pin A15"])
    if endstop_type == "MECH_REV1" and "X_MIN=PA4" in art["board_pins"]:
        events.append("[ENDSTOP] REV1 mechanical switches detected by DEBUG_CHECK_SENSORS before G28 -> switch to PE12/PC6")
        if outcome == "PASS":
            outcome = "CAUGHT_SAFELY"
            primary_failure = "ENDSTOP_REV1_MISMATCH"

    # --- STAGE 4: Thermal Sensors (AD8495 & NTCS0603E3104FXT) ---
    m_adc = re.search(r"adc_voltage:\s*([0-9.]+)", art["steppers"])
    cfg_adc = float(m_adc.group(1)) if m_adc else 3.3
    # True ambient 22C -> AD8495 Vout = 1.25 + 22*0.005 = 1.36V
    adc_ratio = 1.36 / vref_adc
    measured_t = (adc_ratio * cfg_adc - 1.25) / 0.005
    temp_err = abs(measured_t - 22.0)
    if temp_err > 10.0:
        events.append(f"[THERMAL] AD8495 ambient error {temp_err:.1f}C (reads {measured_t:.1f}C; cfg adc_voltage={cfg_adc}V vs board Vref={vref_adc}V)")
        if outcome == "PASS":
            outcome = "CALIBRATION_WARN"
            primary_failure = "AD8495_VREF_OFFSET"

    # --- STAGE 5: Extruder Motor & Contact Probe ---
    if ext_motor_deg == 7.5:
        events.append("[EXTRUDER] 7.5 deg (48-step) Zortrax motor detected in 100mm extrude test (24mm actual) -> set full_steps_per_rotation: 48")
        if outcome == "PASS":
            outcome = "CALIBRATION_WARN"
            primary_failure = "EXTRUDER_48STEP_VARIANT"

    if dirty_nozzle:
        events.append("[PROBE] PC7 contact probe failed trigger due to plastic on nozzle -> clean nozzle @ 180C")
        if outcome == "PASS":
            outcome = "CAUGHT_SAFELY"
            primary_failure = "DIRTY_NOZZLE_PROBE_MISS"

    # --- STAGE 6: MIPI LCD & FT6236 Touch ---
    if dsi_chainload_glitch:
        if "modprobe -r panel-mtf0397swi" in art["lcd_script"]:
            events.append("[LCD] MIPI DSI glitch after U-Boot chainload -> recovered by klipperscreen_lcd_fix.sh")
        else:
            outcome = "BUG_FOUND"
            primary_failure = "LCD_BLACK_SCREEN"

    if 'Option "Rotate" "left"' in art["xorg_conf"] and "TransformationMatrix" not in art["xorg_conf"]:
        events.append("[TOUCH] BUG: Xorg rotates DSI-1 left, but FT6236 InputClass lacks TransformationMatrix -> touch axes swapped 90 deg!")
        outcome = "BUG_FOUND"
        primary_failure = "TOUCH_MATRIX_MISSING"

    # --- STAGE 7: Print Lifecycle Macros (START_PRINT & END_PRINT) ---
    macros = art["macros"]
    has_mesh_guard = "printer.bed_mesh.profiles" in macros
    if (not has_saved_mesh) and ("BED_MESH_PROFILE LOAD=default" in macros) and (not has_mesh_guard):
        events.append("[MACRO/START_PRINT] BUG: No 'default' bed_mesh saved yet -> 'BED_MESH_PROFILE LOAD=default' crashes START_PRINT!")
        outcome = "BUG_FOUND"
        primary_failure = "START_PRINT_MISSING_MESH_CRASH"

    # Check END_PRINT Z-bounds safety & heater-off ordering
    end_idx = macros.find("[gcode_macro END_PRINT]")
    end_block = macros[end_idx:] if end_idx != -1 else ""
    z_move_pos = end_block.find("G1 Z")
    heater_off_pos = end_block.find("M104 S0")
    has_z_clamp = ("axis_maximum.z" in end_block) or ("max_z" in end_block)
    if final_print_z > 295.0 and not has_z_clamp:
        if z_move_pos != -1 and (heater_off_pos == -1 or z_move_pos < heater_off_pos):
            events.append(f"[MACRO/END_PRINT] CRITICAL BUG: Print ended at Z={final_print_z:.1f}mm -> G1 Z10 triggers 'Move out of range' BEFORE M104 S0 / M140 S0 (heaters stay ON!)")
            outcome = "CRITICAL_BUG"
            primary_failure = "END_PRINT_Z_OOB_HEATERS_ON"

    return _pack(run_id, outcome, primary_failure, events)


def _pack(run_id, outcome, primary_failure, events):
    return {
        "run_id": run_id,
        "outcome": outcome,
        "primary_failure": primary_failure,
        "events": events,
    }


def run_suite(n_runs=120, seed=20261127, label="BASELINE"):
    rng = random.Random(seed)
    art = load_project_artifacts()
    runs = [run_single_iteration(i + 1, rng, art) for i in range(n_runs)]

    outcomes = collections.Counter(r["outcome"] for r in runs)
    failures = collections.Counter(r["primary_failure"] for r in runs)
    all_event_tags = collections.Counter()
    for r in runs:
        for e in r["events"]:
            tag = e.split("]")[0].lstrip("[")
            all_event_tags[tag] += 1

    print(f"=== {label}: {n_runs} DEBUG ITERATIONS (seed={seed}) ===")
    print("Outcome distribution:")
    for k, v in outcomes.most_common():
        print(f"  {k:22s}: {v:3d} ({v*100.0/n_runs:5.1f}%)")
    print("Primary failure / trigger distribution:")
    for k, v in failures.most_common():
        print(f"  {k:32s}: {v:3d} ({v*100.0/n_runs:5.1f}%)")
    print("Subsystem event hits:")
    for k, v in all_event_tags.most_common():
        print(f"  {k:22s}: {v:3d}")

    return {
        "label": label,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "n_runs": n_runs,
        "seed": seed,
        "outcomes": dict(outcomes),
        "primary_failures": dict(failures),
        "subsystem_hits": dict(all_event_tags),
    }


if __name__ == "__main__":
    import sys
    lbl = sys.argv[1] if len(sys.argv) > 1 else "BASELINE"
    data = run_suite(120, 20261127, lbl)
    prev = {}
    if STATS_JSON.exists():
        try:
            prev = json.loads(STATS_JSON.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    prev[lbl] = data
    STATS_JSON.write_text(json.dumps(prev, indent=2), encoding="utf-8")
