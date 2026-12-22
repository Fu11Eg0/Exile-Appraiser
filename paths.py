"""Где лежат файлы программы.

RES_DIR  — файлы, которые идут с программой (картинки-образцы, VERSION). Только чтение.
DATA_DIR — настройки, кэш цен, лог, отладка. В обычной версии это папка программы,
           в версии-.exe — %APPDATA%\\ExileAppraiser (папка Program Files недоступна для записи).
           До переименования (1.8.0) папка называлась PoE2RitualPricer — её содержимое копируется один раз.
"""
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
SRC_DIR = Path(__file__).resolve().parent
RES_DIR = Path(getattr(sys, "_MEIPASS", SRC_DIR))
if FROZEN:
    _base = Path(os.environ.get("APPDATA") or Path.home())
    DATA_DIR = _base / "ExileAppraiser"
    _old = _base / "PoE2RitualPricer"
    if not DATA_DIR.exists() and _old.is_dir():          # программа переименована: забираем настройки и кэш
        try:
            import shutil
            shutil.copytree(_old, DATA_DIR)              # копия: старая папка остаётся как резерв
        except OSError:
            pass
    DATA_DIR.mkdir(parents=True, exist_ok=True)
else:
    DATA_DIR = SRC_DIR
