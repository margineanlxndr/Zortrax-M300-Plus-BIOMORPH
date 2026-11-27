# Zortrax M300 Plus — Nivel 0 (0% Invaziv: OrcaSlicer → `.zcodex`)

**Zero șuruburi desfăcute. Zero lipituri. Zero flash de firmware. 100% reversibil.**

Acest pachet îți permite să folosești **OrcaSlicer** în locul lui Z-SUITE, păstrând firmware-ul original Zortrax M300 Plus (`2.6.17`) complet neatins.

---

## Pasul 1 — Calibrare unică (10 secunde) cu 1 fișier real din Z-SUITE

Pentru ca imprimanta M300 Plus să accepte 100% header-ul `.zcodex` (exact `DEVICE_ID`, `FW_TRIPLET` și structura ZIP a versiunii tale de firmware), exportă un cub simplu de 20×20 mm din Z-SUITE ca `cub_test.zcodex` și rulează o singură dată:

```powershell
py -3 zcodex_inspector.py cub_test.zcodex --save-profile m300p_zcodex_profile.json
```

Fișierul `m300p_zcodex_profile.json` generat va fi încărcat automat de launcher-ul OrcaSlicer la fiecare export!

---

## Pasul 2 — Configurare în OrcaSlicer (Windows)

1. Copiază folderul `level0_orcaslicer_zcodex` într-o cale fără spații, de ex.:
   ```text
   C:\OrcaZortrax\
   ```
2. Importă profilul de imprimantă din `orca_presets/Zortrax_M300_Plus_0.4_nozzle.json` (sau setează manual în OrcaSlicer: `300 × 300 × 300 mm`, duză `0.4 mm`, G-code flavor `Marlin`).
3. În **OrcaSlicer → Process Settings → Others → Post-processing Scripts**, pune calea completă către launcher:
   ```text
   C:\OrcaZortrax\run_orca_m300p_postprocess.bat
   ```
4. Dă **Slice plate → Export G-code file** → convertorul generează automat fișierul **`.zcodex`** pregătit pentru stick-ul USB al Zortrax M300 Plus!

---

## Pasul 3 — Primul test sigur pe imprimantă
* Începe cu un model mic (cub 20×20×10 mm) cu un singur perete / 10% infill.
* Pune `.zcodex`-ul în root-ul stick-ului USB FAT32 și verifică pe ecranul imprimantei că recunoaște materialul, timpul estimat și pornește homing-ul curat.
* Dacă vrei să păstrezi și thumbnail-ul / fișierele auxiliare UI dintr-un `.zcodex` de referință, rulează manual cu `--reference-zcodex cub_test.zcodex`.
