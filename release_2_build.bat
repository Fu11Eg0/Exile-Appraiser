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


rem --- автосборка установщика на GitHub: файл должен лежать в .github\workflows ---
if exist "workflow\windows-installer.yml" (
  mkdir ".github\workflows" 2>nul
  copy /y "workflow\windows-installer.yml" ".github\workflows\windows-installer.yml" >nul
)
echo === Сборка релиза ===
echo Сейчас в файле VERSION стоит:
type VERSION
echo Если это новая версия - сначала увеличь число в VERSION (например 1.1.0 -^> 1.2.0) и сохрани.
echo.
pause
"%PY%" make_release.py build
if exist dist\poe2_ritual_pricer.zip.sig (start "" explorer dist) else (echo. & echo Подпись не создана - прочитай сообщение выше.)
pause
exit /b 0
