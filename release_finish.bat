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

echo === Дописать релиз: подписать установщик ===
echo Нужен, если release.bat оборвался после «GitHub собирает установщик… готово».
echo Скачает установщик из релиза, подпишет и прикрепит подпись. Понадобится пароль ключа.
echo.
"%PY%" make_release.py finish
pause
exit /b 0
