@echo off
REM Zortrax M300 Plus — Level 0 (0% Invasive) OrcaSlicer Post-Processing Launcher (Windows)
setlocal
set SCRIPT_DIR=%~dp0
if exist "%SCRIPT_DIR%m300p_zcodex_profile.json" (
    py -3 -u "%SCRIPT_DIR%orca_to_zcodex_m300p.py" --profile "%SCRIPT_DIR%m300p_zcodex_profile.json" %*
) else (
    py -3 -u "%SCRIPT_DIR%orca_to_zcodex_m300p.py" %*
)
if errorlevel 1 pause
exit /b %errorlevel%
