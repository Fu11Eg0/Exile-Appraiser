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

rem --- автосборка установщика на GitHub: свежая копия настроек в .github\workflows ---
if exist "workflow\windows-installer.yml" (
  mkdir ".github\workflows" 2>nul
  copy /y "workflow\windows-installer.yml" ".github\workflows\windows-installer.yml" >nul
)
if exist "workflow\market-daily.yml" copy /y "workflow\market-daily.yml" ".github\workflows\market-daily.yml" >nul
echo ================================================================
echo   Выпуск новой версии Exile Appraiser — всё в одном окне
echo ================================================================
echo  Тебе нужно будет: ввести номер версии, сделать Commit + Push в GitHub Desktop,
echo  ввести пароль ключа подписи. Остальное (zip, релиз, установщик, подпись) — само.
echo  Не кликай мышкой внутри этого окна, пока оно работает (Windows ставит его на паузу).
echo.
"%PY%" make_release.py publish
echo.
pause
exit /b 0
