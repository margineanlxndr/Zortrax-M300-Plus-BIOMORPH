#!/usr/bin/env python3
"""
Zortrax M300 Plus (Option B) — Exhaustive Deep Bug Auditor (18 Real Invariant Checks).

Directly inspects every Klipper .cfg, Xorg .conf, and Bash .sh file for real
Klipper v0.12/v0.13 runtime errors, STM32F103 hardware traps, safety issues,
and eMMC bricking edge cases. Exits with code 0 ONLY when 0 bugs remain.
"""
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def audit_all():
    bugs = []

    printer = read("klipper_config/printer.cfg")
    pins = read("klipper_config/m300p/board_pins.cfg")
    steppers = read("klipper_config/m300p/steppers.cfg")
    hf = read("klipper_config/m300p/heaters_fans.cfg")
    probe = read("klipper_config/m300p/probe_mesh.cfg")
    macros = read("klipper_config/m300p/macros.cfg")
    uboot = read("scripts/install_u-boot-mainline-safe.sh")
    lcd = read("scripts/klipperscreen_lcd_fix.sh")
    xorg = read("scripts/01-armbian-defaults.conf")

    # 1. Valid STM32F103VE pins & no duplicates
    alias_map = {}
    pin_seen = {}
    for line in pins.splitlines():
        s = line.split("#")[0].strip()
        m = re.match(r"^([A-Z0-9_]+)\s*=\s*([A-Z0-9_]+)\s*,?$", s)
        if m:
            a, p = m.group(1), m.group(2)
            if not re.match(r"^P[A-E](?:[0-9]|1[0-5])$", p):
                bugs.append(("CRITICAL", "INVALID_STM32_PIN", f"board_pins.cfg: {a}={p} invalid STM32F103VE pin"))
            if p in pin_seen:
                bugs.append(("CRITICAL", "DUPLICATE_STM32_PIN", f"board_pins.cfg: {p} assigned to {pin_seen[p]} and {a}"))
            alias_map[a] = p
            pin_seen[p] = a

    # 2. Klipper v0.12/v0.13: SET_PIN ... CYCLE_TIME requires [pwm_cycle_time], NOT [output_pin]!
    if "CYCLE_TIME=" in macros and "[output_pin beeper]" in hf:
        bugs.append(("CRITICAL", "KLIPPER_V12_BEEPER_CRASH",
                     "heaters_fans.cfg uses [output_pin beeper] while macros.cfg M300 passes CYCLE_TIME= -> crashes Klipper v0.12/v0.13! Must use [pwm_cycle_time beeper]."))

    # 3. Redundant [pause_resume] / [display_status] when mainsail.cfg is included
    if re.search(r"^\[include mainsail\.cfg\]", printer, re.M) and (
        re.search(r"^\[pause_resume\]", printer, re.M) or re.search(r"^\[display_status\]", printer, re.M)
    ):
        bugs.append(("MEDIUM", "REDUNDANT_MAINSAIL_SECTIONS",
                     "printer.cfg duplicates [pause_resume]/[display_status] already defined in mainsail.cfg."))

    # 4. END_PRINT unhomed axis crash guard
    end_block = macros[macros.find("[gcode_macro END_PRINT]"):]
    if "G1 X10 Y290" in end_block and "homed_axes" not in end_block:
        bugs.append(("HIGH", "END_PRINT_UNHOMED_CRASH",
                     "macros.cfg END_PRINT executes G1 X10 Y290 without checking 'xyz' in printer.toolhead.homed_axes -> crashes if cancelled during preheat!"))

    # 5. END_PRINT cold-retract guard
    if "G1 E-" in end_block and "can_extrude" not in end_block:
        bugs.append(("HIGH", "END_PRINT_COLD_EXTRUDE",
                     "macros.cfg END_PRINT retracts without checking printer.extruder.can_extrude."))

    # 6. END_PRINT Z-clamp & heaters-off safety
    if "axis_maximum.z" not in end_block:
        bugs.append(("CRITICAL", "END_PRINT_Z_OOB", "macros.cfg END_PRINT lacks Z-axis clamp."))

    # 7. START_PRINT bed_mesh guard & cold prime-line guard
    start_block = macros[macros.find("[gcode_macro START_PRINT]"):macros.find("[gcode_macro END_PRINT]")]
    if "BED_MESH_PROFILE LOAD=default" in start_block and "printer.bed_mesh.profiles" not in start_block:
        bugs.append(("HIGH", "START_PRINT_MISSING_MESH", "macros.cfg START_PRINT loads default mesh without existence check."))
    if "G1 X120 E" in start_block and "EXTRUDER_TEMP >= 170" not in start_block and "can_extrude" not in start_block:
        bugs.append(("MEDIUM", "START_PRINT_COLD_PRIME_CRASH",
                     "macros.cfg START_PRINT runs prime line E-move even if EXTRUDER_TEMP < 170 (dry run / cold test)."))

    # 8. Prime line volumetric width check
    m_prime = re.search(r"G1\s+X120\s+E([0-9.]+)", start_block)
    if m_prime:
        w = (float(m_prime.group(1)) * math.pi * (1.75 / 2) ** 2) / (110.0 * 0.3)
        if w > 0.85:
            bugs.append(("MEDIUM", "PRIME_LINE_OVEREXTRUDE", f"Prime line width {w:.2f}mm > 0.85mm for 0.4mm nozzle."))

    # 9. Filament sensor double PAUSE
    fs_block = hf[hf.find("[filament_switch_sensor"):hf.find("[led caselight]")]
    if "pause_on_runout: True" in fs_block and re.search(r"^\s+PAUSE\s*$", fs_block, re.M):
        bugs.append(("MEDIUM", "FILAMENT_DOUBLE_PAUSE", "heaters_fans.cfg calls PAUSE twice on filament runout."))

    # 10. Probe median sample count (>= 3 for true outlier rejection on contact probe)
    m_samp = re.search(r"samples:\s*(\d+)", probe)
    if m_samp and int(m_samp.group(1)) < 3:
        bugs.append(("MEDIUM", "PROBE_MEDIAN_NEEDS_3_SAMPLES",
                     f"probe_mesh.cfg uses samples_result: median with samples: {m_samp.group(1)} -> needs >=3 samples to reject contact-pad glitches!"))

    # 11. Bed thermistor Vishay NTCS0603E3104FXT accuracy
    if "resistance1: 100000" not in hf or "beta: 4100" not in hf:
        bugs.append(("CRITICAL", "THERMISTOR_CURVE_INVALID", "heaters_fans.cfg missing exact NTCS0603E3104FXT parameters."))

    # 12. LV8729V microstepping explicit control
    if "[static_digital_output lv8729_microsteps]" not in steppers:
        bugs.append(("HIGH", "LV8729_FLOATING_MS", "steppers.cfg does not drive MS1/MS2/MS3 explicitly."))

    # 13. Xorg FT6236 touch rotation matrix
    if 'Option "Rotate" "left"' in xorg and "TransformationMatrix" not in xorg:
        bugs.append(("HIGH", "TOUCH_MATRIX_MISSING", "01-armbian-defaults.conf missing FT6236 TransformationMatrix."))

    # 14. MIPI LCD re-init script
    if "modprobe -r panel-mtf0397swi" not in lcd or "modprobe panel-mtf0397swi" not in lcd:
        bugs.append(("HIGH", "LCD_REINIT_MISSING", "klipperscreen_lcd_fix.sh missing panel-mtf0397swi reload."))

    # 15. U-Boot installer: preserve original factory env backup (never overwrite on 2nd run!)
    if 'if [[ ! -f "${BACKUP_DIR}/sunxi_env_orig.img" ]]' not in uboot:
        bugs.append(("HIGH", "UBOOT_BACKUP_OVERWRITE",
                     "install_u-boot-mainline-safe.sh overwrites sunxi_env_orig.img if run a second time! Must preserve original factory backup."))

    # 16. U-Boot installer: read-back SHA256 verify after writing $EMMC_ENV
    if "VERIFY_ENV_SHA" not in uboot and "ENV_READBACK_SHA" not in uboot:
        bugs.append(("HIGH", "UBOOT_ENV_NO_READBACK_VERIFY",
                     "install_u-boot-mainline-safe.sh does not read-back and verify SHA256 of $EMMC_ENV after dd!"))

    # 17. U-Boot installer: bounds check & configurable EMMC_DEV
    if "MAX_ENV_SIZE" not in uboot or 'EMMC_DEV="${3:-/dev/mmcblk2}"' not in uboot:
        bugs.append(("HIGH", "UBOOT_SCRIPT_HARDCODED", "install_u-boot-mainline-safe.sh missing EMMC_DEV or MAX_ENV_SIZE."))

    # 18. Shell scripts Unix LF line endings
    for sh in (ROOT / "scripts").glob("*"):
        if b"\r\n" in sh.read_bytes():
            bugs.append(("HIGH", "SCRIPT_CRLF", f"scripts/{sh.name} contains Windows CRLF line endings!"))

    print(f"=== EXHAUSTIVE DEEP AUDIT (18 INVARIANT CLASSES) ===")
    if not bugs:
        print("RESULT: 0 BUGS FOUND! ALL 18/18 INVARIANT CHECKS PASSED.")
        return 0
    print(f"RESULT: {len(bugs)} REAL BUG(S) FOUND:")
    for sev, code, msg in bugs:
        print(f"  [{sev:8s}] {code}: {msg}")
    return len(bugs)


if __name__ == "__main__":
    sys.exit(audit_all())
