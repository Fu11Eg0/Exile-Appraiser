@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Сборка ExileAppraiser.exe ===
python -m pip install -q -r requirements.txt pyinstaller
python -c "from tray import save_ico; from pathlib import Path; save_ico(Path('icon.ico'))"
python -m PyInstaller --noconfirm --clean --windowed --name ExileAppraiser --icon icon.ico ^
  --add-data "anchor_defer.png;." --add-data "anchor_skull.png;." ^
  --add-data "anchor_reroll.png;." --add-data "anchor_deferred.png;." --add-data "anchor_runeshape.png;." --add-data "anchor_rumours.png;." --add-data "selftest_bg.png;." --add-data "VERSION;." ^
  --add-data "update_repo.txt;." --add-data "update_key.pub;." --add-data "icon.ico;." --add-data "tablets_market_default.json;." --add-data "lang_*.json;." --add-data "bosses.json;." --add-data "THIRD_PARTY_NOTICES.txt;." ^
  --hidden-import pystray._win32 --hidden-import PIL._tkinter_finder --collect-submodules winrt main.py
if errorlevel 1 exit /b 1
echo Готово: dist\ExileAppraiser\ExileAppraiser.exe
if "%CI%"=="" pause
