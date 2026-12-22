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

echo === Установщик под старым именем (для версий 1.7.x и раньше) ===
echo Добавляет в релиз копию ExileAppraiser-Setup под именем PoE2RitualPricer-Setup с той же подписью.
echo Тогда старые версии программы найдут обновление и поставят его сами.
echo.
set /p VER=Версия релиза [Enter - из файла VERSION]: 
"%PY%" make_release.py legacy %VER%
pause
exit /b 0
