# Zortrax M300 Plus → Klipper (Option B: 100% Stock Hardware)

Complete, debugged Klipper conversion kit for **Zortrax M300 Plus** retaining 100% of the original hardware:
- **Host SBC:** Stock Allwinner A33 (`A33-Core3`) running Armbian + Klipper + Moonraker + Mainsail + KlipperScreen on the original 3.97" MIPI LCD (`MTF0397SWI-06XBL` / `OTM8019A`) + `FT6236` touchscreen.
- **Motion MCU:** Stock `STM32F103VET6` (512 KB Flash, 8 MHz crystal) running **Katapult** + **Klipper** via `USART2` (`PA2`/`PA3` ↔ `/dev/ttyS2`).

## Repository Contents

- [`OPTION_B_GUIDE_AND_DEBUG.md`](OPTION_B_GUIDE_AND_DEBUG.md) — Step-by-step conversion guide, 8-bug audit vs. `klipper4m200`, and live hardware bring-up playbook (Romanian).
- [`SIMULATION_10_RUNS_REPORT.md`](SIMULATION_10_RUNS_REPORT.md) — Full output from 10 emulated installation & fault-injection runs.
- `klipper_config/` — Modular, validated Klipper configs (`300×300×300`, fixed `PA15/PC10/PC11` Z-MS pins, fixed Vishay `NTCS0603E3104FXT` thermistor curve, explicit `LV8729V` microstepping, contact Z-probe, OrcaSlicer & debug macros).
- `scripts/` — Anti-brick U-Boot chainloader installer (`install_u-boot-mainline-safe.sh`), MIPI LCD re-init script (`klipperscreen_lcd_fix.sh`), and Xorg rotation config.
- `simulation/run_10_simulations.py` — Executable validator & 10-scenario hardware bring-up emulator.

## Quick Verification
```bash
python3 simulation/run_10_simulations.py
```
