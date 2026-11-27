# Zortrax M300 Plus → Klipper (Option B: 100% Stock Hardware)

Complete, debugged Klipper conversion kit for **Zortrax M300 Plus** retaining 100% of the original hardware:
- **Host SBC:** Stock Allwinner A33 (`A33-Core3`) running Armbian + Klipper + Moonraker + Mainsail + KlipperScreen on the original 3.97" MIPI LCD (`MTF0397SWI-06XBL` / `OTM8019A`) + `FT6236` touchscreen.
- **Motion MCU:** Stock `STM32F103VET6` (512 KB Flash, 8 MHz crystal) running **Katapult** + **Klipper** via `USART2` (`PA2`/`PA3` ↔ `/dev/ttyS2`).

## Repository Contents

- [`level0_orcaslicer_zcodex/`](level0_orcaslicer_zcodex/LEVEL_0_GUIDE.md) — **Level 0 (0% Invasive, Stock Firmware):** Pure-Python OrcaSlicer → `.zcodex` converter (`orca_to_zcodex_m300p.py`), real Z-SUITE `.zcodex` calibration inspector (`zcodex_inspector.py`), OrcaSlicer M300 Plus machine preset, Windows/Linux launchers, and automated tests. Zero screws, zero soldering, 100% reversible!
- [`OPTION_B_GUIDE_AND_DEBUG.md`](OPTION_B_GUIDE_AND_DEBUG.md) — **Level 2 / Option B (Full Klipper):** Step-by-step conversion guide, 8-bug audit vs. `klipper4m200`, and live hardware bring-up playbook (Romanian).
- [`SIMULATION_10_RUNS_REPORT.md`](SIMULATION_10_RUNS_REPORT.md) — Full output from 10 emulated installation & fault-injection runs.
- [`DEBUG_120_STATISTICS_REPORT.md`](DEBUG_120_STATISTICS_REPORT.md) — 240-run (120 Baseline vs. 120 Post-Fix) debug & safety audit statistics.
- [`DEBUG_500_STATISTICS_REPORT.md`](DEBUG_500_STATISTICS_REPORT.md) — 1,000-run (500 Baseline vs. 500 Post-Fix) adversarial stress-test statistics (**1,250 total runs**, 0 remaining config/script bugs).
- `klipper_config/` — Modular, validated Klipper configs (`300×300×300`, fixed `PA15/PC10/PC11` Z-MS pins, fixed Vishay `NTCS0603E3104FXT` thermistor curve, explicit `LV8729V` microstepping, `adc_voltage: 3.0` for `AD8495`, contact Z-probe, hardened OrcaSlicer & debug macros).
- `scripts/` — Anti-brick U-Boot chainloader installer (`install_u-boot-mainline-safe.sh` with configurable `EMMC_DEV`, SHA256 & env size bounds checks), MIPI LCD re-init script (`klipperscreen_lcd_fix.sh`), and Xorg rotation + `FT6236` touch `TransformationMatrix` config.
- `simulation/` — Executable validators & emulators (`run_10_simulations.py`, `stress_debug_120.py`, `stress_debug_500.py`) + JSON stats.

## Quick Verification
```bash
python3 simulation/run_10_simulations.py
python3 simulation/stress_debug_120.py POST_FIX
python3 simulation/stress_debug_500.py POST_FIX_500
```
