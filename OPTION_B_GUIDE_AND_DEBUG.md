# Zortrax M300 Plus → Klipper (Opțiunea B: 100% Hardware Original)
## Ghid Tehnic Complet & Playbook de Debugging

Acest pachet adaptează și **corectează (debug)** conversia completă la Klipper pe hardware-ul 100% original al imprimantei **Zortrax M300 Plus**:
- **Placa Host (UI):** Allwinner A33 (`A33-Core3`) → **Armbian Linux + Klipper + Moonraker + Mainsail + KlipperScreen** pe ecranul original 3.97" MIPI (`MTF0397SWI-06XBL` / `OTM8019A`) + touch `FT6236`.
- **Placa MCU (Mișcare):** `STM32F103VET6` (512 KB Flash, 8 MHz) → **Katapult Bootloader + Klipper MCU** via `USART2` (`PA2`/`PA3` ↔ `/dev/ttyS2`).

---

## 1. Audit & Debug: 8 Bug-uri Critice Identificate și Corectate (vs. `klipper4m200`)

Înainte să atingi hardware-ul, iată erorile reale găsite în proiectul de referință `klipper4m200` (scris pentru M200 Plus) și cum le-am rezolvat în acest proiect pentru **M300 Plus**:

| # | Bug găsit în `klipper4m200` | Risc / Efect pe M300 Plus | Corecția aplicată în acest proiect |
| :-: | :--- | :--- | :--- |
| **1** | `Z_MS1_PIN=A15`, `Z_MS2_PIN=C10`, `Z_MS3_PIN=C11` în `zortraxm200plus_mcu.cfg` | Eroare de parsare Klipper (`Pin A15 is not valid`) | Corectat la `PA15`, `PC10`, `PC11` în `board_pins.cfg` |
| **2** | Curba NTC inversată în `heater_bed.cfg` (`25°C=55kΩ`, `50°C=191kΩ`) | Temperatură pat complet falsă / risc thermal runaway | Corectat la datele din datasheet **Vishay `NTCS0603E3104FXT`**: `R25 = 100000`, `beta = 4100` |
| **3** | Pinii `MS1/MS2/MS3` ai driverelor `LV8729V` lăsați necontrolați | `rotation_distance` ciudat (`5.0` pe X/Y, `32` pe Z) din cauza microstepping-ului flotant | Adăugat `[static_digital_output lv8729_microsteps]` (X/Y = 1/32, Z = 1/16) → `rotation_distance` standard (`40.0` pe X/Y, `4.0` pe Z) |
| **4** | Geometrie M200 (`200×200×185`, `position_max: 190`) | Pierzi 100 mm pe fiecare axă și lovești patul la Z homing | Adaptat la **M300 Plus `300×300×300`** + `bed_mesh` `25..275` |
| **5** | `install_u-boot-mainline.sh` scrie doar `count=2` (2 KB) din `sunxi_env.img` (4 KB) și fără verificare SHA256 | **Brick eMMC** (autorul a brick-uit 4 plăci!) | Creat `scripts/install_u-boot-mainline-safe.sh` (backup complet, verificare SHA256, scriere integrală) |
| **6** | `zm200_uboot_env_with_chainloader.txt` are `bootdelay=0` | Nu poți întrerupe U-Boot din consolă dacă chainload-ul eșuează | Recomandat `bootdelay=3` la generarea `sunxi_env.img` |
| **7** | Ecranul MIPI `MTF0397SWI` rămâne negru după chainloading U-Boot | KlipperScreen pornește pe ecran negru sau rotit greșit | Inclus `scripts/klipperscreen_lcd_fix.sh` (`modprobe -r/modprobe panel-mtf0397swi`) + `01-armbian-defaults.conf` (`Rotate left`) |
| **8** | Diferență revizii endstop-uri (`PE12/PC6` vs `PA4/PA6`) și senzor filament (`PE15` vs `PD15`) | Homing-ul lovește capătul de cursă | Creat macro-ul `DEBUG_CHECK_SENSORS` pentru verificare fără mișcare |

---

## 2. Echipament necesar (Hardware Prerequisites)

1. **Adaptor USB-UART 3.3V** (ex. FT232RL / CP2102 — **NU 5V!**) pentru consola serială `UART0` (conector `J5` pe placa Allwinner A33).
2. **Cablu USB-A ↔ USB-A fără firul de +5V** (doar `D+`, `D-`, `GND` conectate!) pentru modul **FEL** al procesorului Allwinner A33.
3. **Programator ST-Link V2** (clonă sau original) + 4 fire Dupont mamă-mamă (`SWCLK`, `SWDIO`, `GND`, `NRST`) pentru conectorul `DEBUG` al plăcii MCU `STM32F103VE`.
4. **Stick USB rapid** (16–32 GB, formatat cu imaginea Armbian pentru `Lime-A33`).
5. Un PC Linux (sau VM/WSL cu USB passthrough) pentru `sunxi-tools`, `openocd`, `stlink-tools`.

---

## 3. Faza 1 — Pregătirea plăcii Allwinner A33 (Linux Armbian)

> **REGULA DE AUR ANTI-BRICK:** Nu scrie **nimic** pe eMMC-ul plăcii A33 până nu ai boot-at Armbian complet de pe USB prin modul FEL și nu ai făcut **dump complet al eMMC-ului original** pe stick-ul USB!

### Pasul 1.1: Identifică revizia plăcii A33
- **Rev 2.1 / 2.2** (2 porturi USB, hub USB 2.0 `FE1.1s` + Ethernet Realtek pe USB): funcționează direct fără modificări hardware!
- **Rev 1.1** (1 singur port USB frontal): necesită tăierea traseului USB0 / lipirea unui port USB sau hub extern (vezi `mandraga/klipper4m200/documentation/devdiary/usb_zortrax.md`).

### Pasul 1.2: Conectare UART0 & intrare în modul FEL (sau ADB via USB fără demontare!)
- **Shortcut fără demontare (descoperit de `lulek2007` pe EEVblog, Nov 2026):** Pune un fișier gol numit **`networkDebug2-1-3-7.pd`** în root-ul unui stick USB și introdu-l în imprimantă → pornește automat **ADB pe TCP port `5555`** (`adb connect <IP>:5555`, apoi `adb reboot efex` pentru modul FEL!).
- **Metoda clasică UART0:**
1. Conectează adaptorul USB-UART 3.3V la conectorul `J5` (UART0) al plăcii A33 (`115200 8N1`).
2. Conectează cablul USB-A↔USB-A (fără 5V) între PC și portul OTG al plăcii A33.
3. Pornește imprimanta și apasă rapid tasta **`2`** în terminalul serial UART0 la boot (sau din U-Boot mainline: `mw.l 0x01f00108 0x5aa5a55a 1; reset`).
4. **Truc de Unbrick eMMC (`Patrick Areny`):** dacă vreodată `BOOT0` se corupe și placa nu mai intră în FEL, conectează un condensator de **`140 nF`** între rezistența de `33 Ω` de pe linia `EMMC_CLK` și `GND` → A33 ratează eMMC-ul și intră automat în FEL fără să ardă pinul!
4. Pe PC-ul Linux verifică în `dmesg -w`:
   ```text
   ID 1f3a:efe8 Allwinner Technology sunxi SoC OTG connector in FEL/flashing mode
   ```
5. Încarcă U-Boot mainline în RAM via `sunxi-fel` (nu modifică eMMC-ul!):
   ```bash
   sudo ./sunxi-fel uboot ./u-boot-sunxi-with-spl.bin
   ```

### Pasul 1.3: Boot Armbian de pe USB & Backup complet eMMC
1. Din promptul U-Boot pe UART0, bootează kernel-ul Armbian + `sun8i-a33-zortrax-m200plus.dtb` de pe stick-ul USB.
2. Odată intrat în Armbian Linux, fă **backup complet** al eMMC-ului înainte de orice scriere:
   ```bash
   lsblk   # verifică dacă eMMC este /dev/mmcblk2
   sudo dd if=/dev/mmcblk2 of=/mnt/usb_backup/zortrax_m300p_emmc_full.img bs=4M status=progress
   sync
   ```
3. Instalează chainloader-ul U-Boot folosind scriptul nostru securizat:
   ```bash
   sudo bash scripts/install_u-boot-mainline-safe.sh /boot /root/zortrax_emmc_backup
   ```

### Pasul 1.4: Instalare Klipper, Moonraker, Mainsail & KlipperScreen
1. Instalează prin KIAUH:
   ```bash
   git clone https://github.com/dw-0/kiauh.git
   ./kiauh/kiauh.sh
   ```
   Selectează: **Klipper**, **Moonraker**, **Mainsail**, **KlipperScreen**.
2. Configurează ecranul MIPI original (`MTF0397SWI-06XBL`):
   - Copiază `scripts/01-armbian-defaults.conf` în `/etc/X11/xorg.conf.d/01-armbian-defaults.conf`.
   - Adaugă apelul `scripts/klipperscreen_lcd_fix.sh` (sau comenzile `modprobe -r panel-mtf0397swi && modprobe panel-mtf0397swi && sleep 0.5`) la începutul `/home/<user>/KlipperScreen/scripts/KlipperScreen-start.sh`.

---

## 4. Faza 2 — Flash Katapult & Klipper pe placa MCU (`STM32F103VE`)

> **ATENȚIE IREVERSIBILĂ:** STM32F103VE are **Read-Out Protection (RDP)** activată din fabrică. Comanda `stm32f1x unlock 0` efectuează **Mass Erase** — șterge definitiv bootloader-ul Zortrax, serial number-ul și lifetimer-ul. Nu te mai poți întoarce la firmware-ul oficial Zortrax pe această placă MCU!

### Pasul 2.1: Conexiuni ST-Link V2 → Conector `DEBUG` (placa MCU)

| Pin DEBUG (MCU) | Semnal MCU | Conectare la ST-Link V2 |
| :---: | :--- | :--- |
| 1 | `3.3V` (pin pătrat) | **NU conecta** (alimentează placa din sursa imprimantei sau folosește doar ca Vref) |
| 2 | `BOOT0` | Neconectat |
| 3 | `PA9` (`USART1_TX`) | Neconectat |
| 4 | `PA10` (`USART1_RX`) | Neconectat |
| 5 | `PA14` (`SWCLK`) | → **`SWCLK`** |
| 6 | `PA13` (`SWDIO`) | → **`SWDIO`** |
| 7 | `GND` | → **`GND`** |
| 8 | `NRST` | → **`NRST`** |

### Pasul 2.2: Compilare Katapult Bootloader
```bash
git clone https://github.com/Arksine/katapult
cd katapult && make menuconfig
```
Setări exacte `make menuconfig` pentru **Katapult**:
- **Micro-controller Architecture:** `STMicroelectronics STM32`
- **Processor model:** `STM32F103`
- **Build Katapult deployment application:** `Do not build`
- **Clock Reference:** `8 MHz crystal`
- **Communication interface:** `Serial (on USART2 PA3/PA2)`
- **Application start offset:** `8KiB offset`
- **Baud rate for serial port:** `250000`

Compilează: `make` → rezultă `out/katapult.bin`.

### Pasul 2.3: Deblocare RDP & Scriere Katapult via ST-Link
```bash
# Terminal 1:
openocd -f interface/stlink.cfg -f target/stm32f1x.cfg

# Terminal 2:
telnet localhost 4444
> reset halt
> stm32f1x unlock 0
> shutdown
```
Repornește alimentarea plăcii MCU, apoi scrie Katapult:
```bash
st-info --probe
# Verifică: chipid: 0x414, flash: 524288 (STM32F103VE = 512 KB)
st-flash erase
st-flash write ./out/katapult.bin 0x8000000
```

### Pasul 2.4: Compilare & Flash Klipper (direct de pe placa A33 via `/dev/ttyS2`)
```bash
cd ~/klipper && make menuconfig
```
Setări exacte `make menuconfig` pentru **Klipper**:
- **Enable extra low-level configuration options:** `[X]`
- **Micro-controller Architecture:** `STMicroelectronics STM32`
- **Processor model:** `STM32F103`
- **Bootloader offset:** `8KiB bootloader`
- **Clock Reference:** `8 MHz crystal`
- **Communication interface:** `Serial (on USART2 PA3/PA2)`
- **Baud rate:** `250000`

Compilează și flash-uiește prin Katapult:
```bash
make
sudo service klipper stop
# Apasă scurt RESET (pin 8 NRST la GND pe DEBUG) ca să intre în Katapult
sudo python3 ~/katapult/scripts/flashtool.py -d /dev/ttyS2 -b 250000 -f ~/klipper/out/klipper.bin
sudo service klipper start
```

---

## 5. Faza 3 — Playbook de Debugging Hardware (Pas cu Pas, Fără Crash-uri!)

Copiază tot folderul `klipper_config/` în `~/printer_data/config/` pe placa A33, repornește Klipper și execută **STRICT în această ordine** din consola Mainsail:

### Test 1: Conexiune MCU & Temperaturi (fără încălzire!)
1. Verifică că Klipper raportează `Printer is ready`.
2. Rulează: `DEBUG_CHECK_SENSORS`
3. Verifică temperaturile la rece:
   - `extruder` (`AD8495`): trebuie să arate **18–30°C** (temperatura camerei). Dacă arată negativ sau >100°C la rece, verifică `adc_voltage` (`3.3` vs `3.0`) sau `voltage_offset`.
   - `heater_bed` (`NTCS0603E3104FXT`): trebuie să arate **18–30°C**. Dacă diferă semnificativ, verifică rezistorul pull-up de pe placă (`pullup_resistor: 4700` implicit).

### Test 2: Endstop-uri, Z-Probe și Senzor Filament (fără mișcare!)
1. Cu capul de printare și patul la mijlocul cursei, rulează `QUERY_ENDSTOPS`:
   - Toate (`x`, `y`, `z`) trebuie să fie **`open`**.
   - Dacă X sau Y apare `TRIGGERED` când nu e atins → inversează `!` pe `endstop_pin` (`^X_MIN` ↔ `^!X_MIN`) **sau** schimbă din `PA4`/`PA6` (REV2 optic) în `PE12`/`PC6` (REV1 mecanic) în `board_pins.cfg`!
2. Blochează manual senzorii optici X, Y, Z_MAX (cu un carton) unul câte unul și rulează `QUERY_ENDSTOPS` — fiecare trebuie să treacă în **`TRIGGERED`**.
3. Atinge cu un fir/șurubelniță duza (GND) de un pad metalic al patului și rulează `QUERY_PROBE` → trebuie să treacă din `open` în **`TRIGGERED`**.
4. Introdu/scoate filamentul și rulează `QUERY_FILAMENT_SENSOR SENSOR=filament_sensor`. Dacă nu reacționează pe `PD15`, schimbă în `board_pins.cfg` pe `PE15`.

### Test 3: Direcție motoare & Microstepping (`LV8729V`)
1. Mută manual capul în centrul patului și patul la jumătatea cursei.
2. Rulează `DEBUG_BUZZ_ALL`.
   - Fiecare motor trebuie să oscileze lin ~1 mm înainte-înapoi.
   - Verifică direcția: la `STEPPER_BUZZ`, prima mișcare este spre **+** (X spre dreapta, Y spre spate, Z în jos spre `Z_MAX`, E extrudare). Dacă un motor merge invers, adaugă/scoate `!` la `dir_pin`.
3. Testează IO auxiliare: `DEBUG_TEST_IO` (LED-uri R→G→B→Alb, beep, ventilator 50% timp de 2s).

### Test 4: Homing & Calibrare `rotation_distance`
1. Ține degetul pe butonul **Emergency Stop** din Mainsail!
2. Rulează pe rând: `G28 X`, apoi `G28 Y`, apoi `G28 Z` (patul trebuie să coboare spre senzorul optic `Z_MAX` de jos!).
3. **Verificare cursă reală (test microstepping):**
   - Comandă `G91` → `G1 X50 F1800` și măsoară cu rigla!
   - Dacă s-a deplasat exact **50 mm** → `lv8729_microsteps` + `rotation_distance: 40.0` sunt perfecte!
   - Dacă s-a deplasat 25 mm sau 100 mm → ajustează `rotation_distance` proporțional (sau verifică starea pinilor `MS1/MS2/MS3`).
   - Repetă pentru Y (50 mm) și Z (20 mm — cu șurub cu bile pas 4 mm trebuie să fie exact 20 mm).
4. **Calibrare Extruder:**
   - Încălzește la 210°C, marchează 120 mm pe filament, comandă `G1 E100 F60`, măsoară cât a rămas și calculează:
     `rotation_distance_nou = rotation_distance_vechi * (lungime_extrudata_real / 100)`.

### Test 5: Calibrare PID, Vref `LV8729V` & Z-Offset
1. **PID Hotend (IMPORTANT — cu ventilatorul la 40–50%):** `M106 S115` apoi `PID_CALIBRATE HEATER=extruder TARGET=240` → `SAVE_CONFIG` *(la 100% ventilator cartușul stock nu poate menține temperatura)*.
2. **PID Pat:** `PID_CALIBRATE HEATER=heater_bed TARGET=90` → `SAVE_CONFIG` *(pull-up verificat din schema `zmxxxp-re`: `pullup_resistor: 10000`)*.
3. **Reglaj curent `LV8729V` pentru M300 Plus (`I = 2 × Vpot`, shunt 200 mΩ):**
   - Stock: E = `0.4V` (`0.8A`), X/Y = `0.6V` (`1.2A`), Z = `1.0V` (`2.0A`).
   - Recomandat pe M300 Plus (testat >1.000h de `harryz` fără layer shifts): **E = `0.6V` (`1.2A`), X/Y = `0.8V` (`1.6A`), Z = `1.0V` (`2.0A`)**.
4. **Calibrare Z (Contact Probe / Z_MAX sau BLTouch opțional):**
   - Pentru BLTouch pe placa stock: `PC7` = servo, `PE15` = `Z_MIN` (pe conectorul roșu al patului; opțional `R33`/`R34` → jumper 0 Ω).
   - Curăță bine duza, rulează `G28`, poziționează deasupra centrului (`G1 X150 Y150 F3000`), rulează `PROBE` și folosește `Z_ENDSTOP_CALIBRATE` / `PROBE_CALIBRATE`, apoi `SAVE_CONFIG`.
5. **Bed Mesh:** `BED_MESH_CALIBRATE` → `SAVE_CONFIG`.

---

## 6. Depanare Rapidă (Troubleshooting Matrix)

| Simptom | Cauză probabilă | Soluție |
| :--- | :--- | :--- |
| `mcu 'mcu': Unable to connect` | Baud greșit, `/dev/ttyS2` ocupat de getty, sau Katapult încă activ | Verifică `sudo fuser /dev/ttyS2`; dezactivează `serial-getty@ttyS2`; re-flash `klipper.bin` cu `flashtool.py` |
| Ecranul rămâne negru după boot | MIPI DSI ne-reinițializat după U-Boot chainload | Rulează `sudo bash scripts/klipperscreen_lcd_fix.sh` și repornește `KlipperScreen` |
| Touch-ul răspunde invers / rotit 90° | Xorg `Rotate left` fără matrice de transformare touch | Adaugă `Option "TransformationMatrix" "0 -1 1 1 0 0 0 0 1"` pe `InputClass` `FT6236` în `/etc/X11/xorg.conf.d/` |
| `Verify heater extruder` timeout | `max_power: 0.85` prea mic sau ventilatorul de piesă bate pe duză | Crește `max_power: 1.0`, rulează `PID_CALIBRATE` cu ventilatorul la 30–50% |
| Motoarele bâzâie și nu se mișcă | `XYZE_ENABLE` (`PD14`) inversat | Schimbă `enable_pin: XYZE_ENABLE` ↔ `!XYZE_ENABLE` |
| Probe `PC7` nu detectează patul | Plastic întărit pe vârful duzei sau lipsă masă GND pe hotend | Încălzește duza la 180°C, curăță cu perie de alamă, verifică continuitatea duză↔GND cu multimetrul |
