@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Сначала запусти install.bat
  pause
  exit /b 1
)
echo Самопроверка распознавания всех предметов. Займёт несколько минут...
.venv\Scripts\python selftest.py
echo.
echo Отчёт сохранён в selftest_report.txt
pause
