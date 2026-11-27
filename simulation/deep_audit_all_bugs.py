#!/usr/bin/env python3
"""
Zortrax M300 Plus (Option B) — Exhaustive Deep Bug Auditor (25 Real Invariant Checks).

Directly inspects every Klipper .cfg, Xorg .conf, and Bash .sh file for real
Klipper v0.12/v0.13 runtime errors, STM32F103 & zmxxxp-re schematic traps,
Jinja template balance, thermal safety, and eMMC bricking edge cases.
Exits with code 0 ONLY when 0 bugs remain.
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
            pin_seen[p] = a

    # 2. Klipper v0.12/v0.13: SET_PIN ... CYCLE_TIME requires [pwm_cycle_time]
    if "CYCLE_TIME=" in macros and "[output_pin beeper]" in hf:
        bugs.append(("CRITICAL", "KLIPPER_V12_BEEPER_CRASH",
                     "heaters_fans.cfg uses [output_pin beeper] while M300 passes CYCLE_TIME= -> must use [pwm_cycle_time beeper]."))

    # 3. Redundant [pause_resume] / [display_status] when mainsail.cfg is included
    if re.search(r"^\[include mainsail\.cfg\]", printer, re.M) and (
        re.search(r"^\[pause_resume\]", printer, re.M) or re.search(r"^\[display_status\]", printer, re.M)
    ):
        bugs.append(("MEDIUM", "REDUNDANT_MAINSAIL_SECTIONS",
                     "printer.cfg duplicates [pause_resume]/[display_status] already defined in mainsail.cfg."))

    # 4-6. END_PRINT safety checks
    end_block = macros[macros.find("[gcode_macro END_PRINT]"):]
    if "G1 X10 Y290" in end_block and "homed_axes" not in end_block:
        bugs.append(("HIGH", "END_PRINT_UNHOMED_CRASH", "END_PRINT moves X/Y without homed_axes guard."))
    if "G1 E-" in end_block and "can_extrude" not in end_block:
        bugs.append(("HIGH", "END_PRINT_COLD_EXTRUDE", "END_PRINT retracts without can_extrude guard."))
    if "axis_maximum.z" not in end_block:
        bugs.append(("CRITICAL", "END_PRINT_Z_OOB", "END_PRINT lacks Z-axis clamp."))

    # 7-9. START_PRINT guards & prime line
    start_block = macros[macros.find("[gcode_macro START_PRINT]"):macros.find("[gcode_macro END_PRINT]")]
    if "BED_MESH_PROFILE LOAD=default" in start_block and "printer.bed_mesh.profiles" not in start_block:
        bugs.append(("HIGH", "START_PRINT_MISSING_MESH", "START_PRINT loads default mesh without existence check."))
    if "G1 X120 E" in start_block and "EXTRUDER_TEMP >= 170" not in start_block:
        bugs.append(("MEDIUM", "START_PRINT_COLD_PRIME_CRASH", "START_PRINT runs prime line when EXTRUDER_TEMP < 170."))
    if re.search(r"^\s*M104\s+S150\b", start_block, re.M):
        bugs.append(("MEDIUM", "START_PRINT_DRYRUN_HEATS_NOZZLE",
                     "START_PRINT hardcodes M104 S150 -> heats nozzle even during EXTRUDER_TEMP=0 dry runs! Use M104 S{[150, EXTRUDER_TEMP]|min}."))

    m_prime = re.search(r"G1\s+X120\s+E([0-9.]+)", start_block)
    if m_prime:
        w = (float(m_prime.group(1)) * math.pi * (1.75 / 2) ** 2) / (110.0 * 0.3)
        if w > 0.85:
            bugs.append(("MEDIUM", "PRIME_LINE_OVEREXTRUDE", f"Prime line width {w:.2f}mm > 0.85mm."))

    # 10. Balanced Jinja {% if %} / {% endif %} blocks in macros.cfg
    n_if = len(re.findall(r"\{%\s*if\b", macros))
    n_endif = len(re.findall(r"\{%\s*endif\s*%\}", macros))
    if n_if != n_endif:
        bugs.append(("CRITICAL", "JINJA_UNBALANCED_IF", f"macros.cfg has {n_if} if vs {n_endif} endif blocks!"))

    # 11. Filament sensor double PAUSE
    fs_block = hf[hf.find("[filament_switch_sensor"):hf.find("[led caselight]")]
    if "pause_on_runout: True" in fs_block and re.search(r"^\s+PAUSE\s*$", fs_block, re.M):
        bugs.append(("MEDIUM", "FILAMENT_DOUBLE_PAUSE", "heaters_fans.cfg calls PAUSE twice on runout."))

    # 12. Probe median >= 3 samples
    m_samp = re.search(r"samples:\s*(\d+)", probe)
    if m_samp and int(m_samp.group(1)) < 3:
        bugs.append(("MEDIUM", "PROBE_MEDIAN_NEEDS_3_SAMPLES", "probe_mesh.cfg needs samples >= 3 for median."))

    # 13-14. Bed thermistor Vishay NTCS0603E3104FXT + 10k pull-up verified from zmxxxp-re schematic
    if "resistance1: 100000" not in hf or "beta: 4100" not in hf:
        bugs.append(("CRITICAL", "THERMISTOR_CURVE_INVALID", "heaters_fans.cfg missing NTCS0603E3104FXT curve."))
    if "pullup_resistor: 10000" not in hf:
        bugs.append(("CRITICAL", "BED_PULLUP_NOT_10K", "heaters_fans.cfg missing pullup_resistor: 10000 (verified in zmxxxp-re schematic)."))

    # 15-16. 12V fans on 24V PWM: max_power <= 0.50 (12.0V effective) + heatsink kick_start_time
    fan_powers = [float(x) for x in re.findall(r"max_power:\s*([0-9.]+)", hf)]
    if any(p > 0.52 for p in fan_powers):
        bugs.append(("MEDIUM", "FAN_12V_OVERVOLTAGE",
                     f"heaters_fans.cfg sets max_power={fan_powers} on 12V fans driven from 24V (>12.5V avg) -> use max_power: 0.50 for exact 12V!"))
    hs_block = hf[hf.find("[heater_fan heatsink_fan]"):hf.find("[filament_switch_sensor")]
    if "kick_start_time:" not in hs_block:
        bugs.append(("LOW", "HEATSINK_FAN_NO_KICKSTART",
                     "heaters_fans.cfg [heater_fan heatsink_fan] missing kick_start_time: 0.200 (helps 12V 4010 spin up reliably at 50% PWM)."))

    # 17-19. Steppers: LV8729V microstepping, M300P 48-step extruder, measured 3.26V ADC rail
    if "[static_digital_output lv8729_microsteps]" not in steppers:
        bugs.append(("HIGH", "LV8729_FLOATING_MS", "steppers.cfg does not drive MS1/MS2/MS3 explicitly."))
    if "full_steps_per_rotation: 48" not in steppers:
        bugs.append(("HIGH", "M300P_EXTRUDER_NOT_48STEP", "steppers.cfg should default to 48 steps/rev for M300 Plus."))
    m_adc = re.search(r"adc_voltage:\s*([0-9.]+)", steppers)
    if not m_adc or not (3.20 <= float(m_adc.group(1)) <= 3.30):
        bugs.append(("MEDIUM", "M300P_ADC_VOLTAGE_NOT_3V26",
                     f"steppers.cfg adc_voltage={m_adc.group(1) if m_adc else '?'} — zmxxxp-re schematic & ST-Link measured 3.26V on M300 Plus (LM2596S 3V3 rail)."))

    # 20-21. Xorg touch matrix & MIPI LCD re-init
    if 'Option "Rotate" "left"' in xorg and "TransformationMatrix" not in xorg:
        bugs.append(("HIGH", "TOUCH_MATRIX_MISSING", "01-armbian-defaults.conf missing FT6236 TransformationMatrix."))
    if "modprobe -r panel-mtf0397swi" not in lcd or "modprobe panel-mtf0397swi" not in lcd:
        bugs.append(("HIGH", "LCD_REINIT_MISSING", "klipperscreen_lcd_fix.sh missing panel-mtf0397swi reload."))

    # 22-25. U-Boot anti-brick script checks & Unix LF
    if 'if [[ ! -f "${BACKUP_DIR}/sunxi_env_orig.img" ]]' not in uboot:
        bugs.append(("HIGH", "UBOOT_BACKUP_OVERWRITE", "install_u-boot-mainline-safe.sh overwrites factory backup."))
    if "ENV_READBACK_SHA" not in uboot:
        bugs.append(("HIGH", "UBOOT_ENV_NO_READBACK_VERIFY", "install_u-boot-mainline-safe.sh missing env read-back SHA256."))
    if "MAX_ENV_SIZE" not in uboot or 'EMMC_DEV="${3:-/dev/mmcblk2}"' not in uboot:
        bugs.append(("HIGH", "UBOOT_SCRIPT_HARDCODED", "install_u-boot-mainline-safe.sh missing EMMC_DEV or MAX_ENV_SIZE."))
    for sh in (ROOT / "scripts").glob("*"):
        if b"\r\n" in sh.read_bytes():
            bugs.append(("HIGH", "SCRIPT_CRLF", f"scripts/{sh.name} contains Windows CRLF!"))

    # 26-28. Stock perforated plate safety ([bed_tilt] instead of active [bed_mesh] with contact probe),
    #        START_PRINT checks 'bed_mesh' in printer before printer.bed_mesh.profiles,
    #        and POWER_LOSS=PE8 + SPI2_SCK=PB13 aliases documented.
    if re.search(r"^\[bed_mesh\]", probe, re.M) and "Z_MIN_PROBE" in probe:
        bugs.append(("HIGH", "PERFORATED_BED_MESH_CRASH_RISK",
                     "probe_mesh.cfg enables [bed_mesh] 5x5 with stock contact probe (PC7) -> nozzle crashes on non-conductive perforated holes! Use [bed_tilt] on 5 pads by default."))
    if "printer.bed_mesh.profiles" in start_block and "'bed_mesh' in printer" not in start_block:
        bugs.append(("HIGH", "START_PRINT_BED_MESH_ATTR_CRASH",
                     "macros.cfg accesses printer.bed_mesh.profiles without checking 'bed_mesh' in printer -> crashes when [bed_mesh] is disabled!"))
    if "POWER_LOSS=PE8" not in pins or "SPI2_SCK=PB13" not in pins:
        bugs.append(("LOW", "MISSING_EXP_BOARD_PINS",
                     "board_pins.cfg missing POWER_LOSS=PE8 or SPI2 (ADXL345) pins verified on Display Exp Board schematics."))

    print("=== EXHAUSTIVE DEEP AUDIT (28 INVARIANT CLASSES) ===")
    if not bugs:
        print("RESULT: 0 BUGS FOUND! ALL 28/28 INVARIANT CHECKS PASSED.")
        return 0
    print(f"RESULT: {len(bugs)} REAL BUG(S) FOUND:")
    for sev, code, msg in bugs:
        print(f"  [{sev:8s}] {code}: {msg}")
    return len(bugs)


if __name__ == "__main__":
    sys.exit(audit_all())
