@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Установка Exile Appraiser ===

if not exist ".venv\Scripts\python.exe" (
  echo Создаю окружение Python...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Не найден Python. Поставь Python 3.11 - 3.13 с python.org, галочка Add Python to PATH.
  pause
  exit /b 1
)

echo Ставлю зависимости...
.venv\Scripts\python -m pip install --upgrade pip -q
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -c "import requests, numpy, cv2, mss, pystray, PIL"
if errorlevel 1 (
  echo.
  echo Зависимости не установились. Сделай скриншот этого окна и пришли его.
  pause
  exit /b 1
)

.venv\Scripts\python -c "from tray import save_ico; from pathlib import Path; save_ico(Path('icon.ico'))"

echo Создаю ярлыки на рабочем столе и в меню Пуск...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {" ^
  "  $s = $ws.CreateShortcut((Join-Path $dir 'Exile Appraiser.lnk'));" ^
  "  $s.TargetPath = (Join-Path (Get-Location) '.venv\Scripts\pythonw.exe');" ^
  "  $s.Arguments = 'main.py';" ^
  "  $s.WorkingDirectory = (Get-Location).Path;" ^
  "  $s.IconLocation = (Join-Path (Get-Location) 'icon.ico');" ^
  "  $s.Description = 'Exile Appraiser — price overlay for Path of Exile 2';" ^
  "  $s.Save() }"

echo.
echo Готово! Запускай через ярлык "Exile Appraiser" на рабочем столе.
echo Программа работает без окна: её иконка появится возле часов.
pause
