"""Язык интерфейса: русский или английский.

tr("Русский текст") возвращает английский перевод из en.py, если выбран английский.
Язык выбирается в панели («Сервис» → «Язык»); «auto» — по языку Windows.
"""
import ctypes
import sys

LANG = "ru"


def detect() -> str:
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return "ru" if lang_id in (0x19, 0x22, 0x23, 0x3F) else "en"  # ru, uk, be, kk → русский
        except Exception:
            pass
    return "ru"


def set_language(choice: str):
    global LANG
    LANG = detect() if choice in (None, "", "auto") else ("en" if choice == "en" else "ru")


def tr(text: str) -> str:
    if LANG == "ru":
        return text
    from en import EN
    return EN.get(text, text)
