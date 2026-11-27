# Raport Statistică Stress-Debug — 1.000 Rulări Adversariale (500 Baseline vs. 500 Post-Fix)

**Motor de test:** `simulation/stress_debug_500.py` (seed determinist `5002026`, 500 rulări înainte + 500 rulări după corecții)  
**Total cumulat în proiect:** 10 scenarii funcționale + 240 rulări (campania 1) + 1.000 rulări (campania 2) = **1.250 de simulări**.

---

## 1. Comparație 500 Baseline vs. 500 Post-Fix

| Categorie Rezultat | Baseline (500 rulări) | Post-Fix (500 rulări) | Evoluție |
| :--- | :---: | :---: | :---: |
| **`CRITICAL_BRICK`** | 0 (0.0%) | **0 (0.0%)** | 0 |
| **`CRITICAL_BUG`** | 0 (0.0%) | **0 (0.0%)** | 0 |
| **`BUG_FOUND`** | 87 (17.4%) | **0 (0.0%)** | **-87 (-100%)** |
| **`SUBTLE_BUG`** | 413 (82.6%) | **0 (0.0%)** | **-413 (-100%)** |
| **`PASS`** (zero-touch golden path) | 0 (0.0%) | **179 (35.8%)** | **+179** |
| **`CAUGHT_SAFELY`** (protecție automată) | 0 (0.0%) | **140 (28.0%)** | **+140** |
| **`CALIBRATION_WARN`** (calibrare fizică) | 0 (0.0%) | **181 (36.2%)** | **+181** |

---

## 2. Cele 3 Bug-uri Noi Descoperite în Campania de 500 Rulări & Corectate

1. **`END_PRINT_COLD_EXTRUDE_CRASH` (87/500 = 17.4%):** Dacă anulezi/termini un print cu duza rece (`< 170°C`), `G1 E-3.0` din `END_PRINT` arunca `Extrude below minimum temp` și oprea macro-ul înainte de parcarea capului!  
   **Fix:** Adăugat guard `{% if printer.extruder.can_extrude %}` în `klipper_config/m300p/macros.cfg`.
2. **`FILAMENT_DOUBLE_PAUSE` (82/500 = 16.4%):** `[filament_switch_sensor]` avea și `pause_on_runout: True` și `PAUSE` în `runout_gcode` → dublu `PAUSE` la lipsă filament!  
   **Fix:** Eliminat `PAUSE` redundant din `runout_gcode` în `klipper_config/m300p/heaters_fans.cfg` și adăugat alertă sonoră `M300 S1500 P300`.
3. **`PRIME_LINE_OVEREXTRUDE` (500/500 = 100%):** Linia de amorsare `G1 X120 E15` pe 110 mm producea o lățime de ~1.09 mm printr-o duză de 0.4 mm (suprapresiune / click extruder).  
   **Fix:** Ajustat la `E9.0` (~0.65 mm lățime curată la 0.3 mm înălțime) în `klipper_config/m300p/macros.cfg`.

---

## 3. Distribuția Finală pe Subsisteme (Post-Fix — 500 rulări)

| Eveniment / Subsistem | Apariții (din 500) | Rată | Comportament |
| :--- | :---: | :---: | :--- |
| `LCD_REINIT_OK` (reinițializare MIPI DSI) | 310 | 62.0% | Rezolvat automat de `klipperscreen_lcd_fix.sh` |
| `AD8495_VREF_MISMATCH` (3.3V vs 3.0V) | 149 | 29.8% | Vizibil instant în `M105` la rece |
| `EXTRUDER_48STEP` (motor 7.5° Zortrax) | 120 | 24.0% | Calibrat din testul `G1 E100` |
| `END_PRINT_COLD_SAFE` (cancel la rece) | 87 | 17.4% | Protejat de `can_extrude` (0 crash-uri) |
| `FILAMENT_RUNOUT_CLEAN` (runout curat) | 82 | 16.4% | Pause unic + beep `M300` |
| `ENDSTOP_REV1` (switch mecanic) | 69 | 13.8% | Prins de `DEBUG_CHECK_SENSORS` înainte de `G28` |
| `DIRTY_NOZZLE` (contact probe `PC7`) | 68 | 13.6% | Detectat înainte de mesh, curățare la 180°C |
| `FAT16_CORRUPT_BLOCKED` (SHA256) | 32 | 6.4% | Blocat înainte de scrierea env (0 brick-uri) |
| `UART2_RETRANSMIT_OK` (zgomot serial) | 19 | 3.8% | Recuperat nativ de protocolul Klipper |
| `ENV_OVERSIZE_BLOCKED` (>128 KB) | 17 | 3.4% | Blocat de `MAX_ENV_SIZE` (0 brick-uri) |
