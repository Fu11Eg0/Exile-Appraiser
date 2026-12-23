"""Дополнительная клавиша «точная проверка»: программа один раз нажимает в игре Ctrl+C — игра сама кладёт
в буфер обмена полный текст предмета под курсором (название, моды, стопка). Читаем его и сразу возвращаем
в буфер то, что там было. Так работают Exiled Exchange 2 и Awakened Trade: одно нажатие — одно действие.
По умолчанию клавиша не назначена — главный режим программы работает без нажатий, по наведению."""
import ctypes
import logging
import re
import sys
import time

log = logging.getLogger("poe2pricer")

CF_UNICODETEXT = 13
VK_CONTROL, VK_C, VK_MENU, VK_SHIFT, VK_LWIN = 0x11, 0x43, 0x12, 0x10, 0x5B
KEYEVENTF_KEYUP = 0x0002
GMEM_MOVEABLE = 0x0002


def _api():
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetClipboardData.restype = ctypes.c_void_p
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u.SetClipboardData.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    k.GlobalAlloc.restype = ctypes.c_void_p
    return u, k


def _open(u):
    for _ in range(20):
        if u.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def get_text():
    u, k = _api()
    if not _open(u):
        return None
    try:
        h = u.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = k.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else None
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def set_text(text):
    u, k = _api()
    if not _open(u):
        return False
    try:
        u.EmptyClipboard()
        if text is None:
            return True
        data = ctypes.create_unicode_buffer(text)
        size = ctypes.sizeof(data)
        h = k.GlobalAlloc(GMEM_MOVEABLE, size)
        p = k.GlobalLock(h)
        ctypes.memmove(p, data, size)
        k.GlobalUnlock(h)
        u.SetClipboardData(CF_UNICODETEXT, h)
        return True
    finally:
        u.CloseClipboard()


def _held(vk):
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def copy_item(timeout=0.4):
    """Ctrl+C в игре → текст предмета (или None). Буфер обмена потом возвращаем как был."""
    if sys.platform != "win32":
        return None
    u = ctypes.windll.user32
    t0 = time.time()                                # клавишу проверки могли назначить с Alt/Shift —
    while time.time() - t0 < 0.6 and any(_held(v) for v in (VK_MENU, VK_SHIFT, VK_LWIN)):
        time.sleep(0.02)                            # ждём, пока их отпустят (Ctrl+Alt+C — другой текст)
    old = get_text()
    set_text(None)
    u.keybd_event(VK_CONTROL, 0, 0, 0)
    u.keybd_event(VK_C, 0, 0, 0)
    u.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    u.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
    text, t0 = None, time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.03)
        text = get_text()
        if text:
            break
    if old is not None:
        set_text(old)
    return text


def item_lines(text):
    """Текст предмета из игры → строки (без разделителей «--------»), переведённые на английский."""
    import gamelang
    out = []
    for L in (text or "").replace("\r", "").split("\n"):
        L = L.strip()
        if not L or set(L) <= {"-"}:
            continue
        L = re.sub(r"\s*\((?:implicit|enchant|rune|crafted|fractured|desecrated)\)$", "", L, flags=re.I)
        out.append(gamelang.to_en(L))
    return out


def stack_size(lines):
    for L in lines:
        m = re.search(r"stack\s*size\s*:\s*([\d\s,.]+)\s*/", L, re.I)
        if m:
            try:
                return int(re.sub(r"\D", "", m.group(1)))
            except ValueError:
                return None
    return None


def name_lines(lines):
    """Название предмета: строки после «Item Class:» и «Rarity:» до первого свойства."""
    out = []
    for L in lines[:5]:
        if re.match(r"(item class|rarity)\s*:", L, re.I):
            continue
        if ":" in L and out:
            break
        out.append(L)
    return out[:2]
