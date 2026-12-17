"""Где лежат файлы программы.

RES_DIR  — файлы, которые идут с программой (картинки-образцы, VERSION). Только чтение.
DATA_DIR — настройки, кэш цен, лог, отладка. В обычной версии это папка программы,
           в версии-.exe — %APPDATA%\\PoE2RitualPricer (папка Program Files недоступна для записи).
"""
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
SRC_DIR = Path(__file__).resolve().parent
RES_DIR = Path(getattr(sys, "_MEIPASS", SRC_DIR))
if FROZEN:
    DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "PoE2RitualPricer"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
else:
    DATA_DIR = SRC_DIR
