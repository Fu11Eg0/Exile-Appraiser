@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Создаю окружение Python...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Не найден Python. Поставь Python 3.11 - 3.13 с python.org, галочка Add Python to PATH.
  pause
  exit /b 1
)

.venv\Scripts\python -c "import requests, numpy, cv2, mss, pystray, PIL" 2>nul
if errorlevel 1 (
  echo Ставлю зависимости, это займёт минуту...
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
  .venv\Scripts\python -c "import requests, numpy, cv2, mss, pystray, PIL"
  if errorlevel 1 (
    echo.
    echo Зависимости не установились. Сделай скриншот этого окна и пришли его.
    .venv\Scripts\python --version
    pause
    exit /b 1
  )
)

.venv\Scripts\python main.py
pause
