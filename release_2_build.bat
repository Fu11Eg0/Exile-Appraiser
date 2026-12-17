@echo off
chcp 65001 >nul
cd /d "%~dp0"
call :findpy || exit /b 1

rem --- автосборка установщика на GitHub: файл должен лежать в .github\workflows ---
if not exist ".github\workflows\windows-installer.yml" if exist "workflow\windows-installer.yml" (
  mkdir ".github\workflows" 2>nul
  copy /y "workflow\windows-installer.yml" ".github\workflows\windows-installer.yml" >nul
  echo Настроена автосборка установщика на GitHub.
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

:findpy
if exist "..\poe2_ritual_pricer\.venv\Scripts\python.exe" (set "PY=..\poe2_ritual_pricer\.venv\Scripts\python.exe" & exit /b 0)
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe" & exit /b 0)
echo Готовлю Python для инструментов релиза...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (echo Не найден Python. Поставь Python 3.11-3.13 с python.org & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install -q cryptography
set "PY=.venv\Scripts\python.exe"
exit /b 0
