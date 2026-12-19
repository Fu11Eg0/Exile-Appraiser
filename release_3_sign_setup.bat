@echo off
cd /d "%~dp0"
rem --- Python for release tools (ASCII only above chcp: cmd mis-jumps in UTF-8 batch files) ---
set "PY="
if exist "..\poe2_ritual_pricer\.venv\Scripts\python.exe" set "PY=..\poe2_ritual_pricer\.venv\Scripts\python.exe"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY (
  echo Preparing Python for release tools...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not defined PY if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pip install -q cryptography
  set "PY=.venv\Scripts\python.exe"
)
if not defined PY (
  echo Python not found. Install Python 3.11-3.13 from python.org
  pause
  exit /b 1
)
"%PY%" -c "import cryptography" 2>nul || "%PY%" -m pip install -q cryptography
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul

echo === Подпись установщика (версия-.exe) ===
echo Запускай ПОСЛЕ того, как опубликовал релиз и GitHub собрал установщик (~5 минут, вкладка Actions).
echo.
pause
"%PY%" make_release.py sign-setup
if exist dist\PoE2RitualPricer-Setup-*.exe.sig (start "" explorer dist)
pause
exit /b 0
