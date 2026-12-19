@echo off
chcp 65001 >nul
cd /d "%~dp0"
call :findpy || exit /b 1
echo === Подпись установщика (версия-.exe) ===
echo Запускай ПОСЛЕ того, как опубликовал релиз и GitHub собрал установщик (~5 минут, вкладка Actions).
echo.
pause
"%PY%" make_release.py sign-setup
if exist dist\PoE2RitualPricer-Setup-*.exe.sig (start "" explorer dist)
pause
exit /b 0

:findpy
if exist "..\poe2_ritual_pricer\.venv\Scripts\python.exe" (set "PY=..\poe2_ritual_pricer\.venv\Scripts\python.exe" & exit /b 0)
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe" & exit /b 0)
echo Готовлю Python для релиза...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (echo Не найден Python. Поставь Python 3.11-3.13 с python.org & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install -q cryptography
set "PY=.venv\Scripts\python.exe"
exit /b 0
