"""Поиск табличек в тайнике по клавише: нажал клавишу — у курсора меню с готовыми поисками, выбрал —
программа сама вписывает строку в поиск тайника игры (Ctrl+F → вставить → Enter), подсвечиваются
подходящие таблички. Одно нажатие игрока — одно действие, как «stash search» в Exiled Exchange 2.

Строки — по таблице «Таблички: моды, регексы, цены» (декабрь 2026), но переписаны так, чтобы каждая
часть совпадала только со своим модом: короткие «ead» / «wh» из таблицы цепляли и чужие моды
(например «ead» — подпись любой Irradiated). Проверено по всем текстам модов клиента.
В строке поиска игры: части в кавычках через пробел — нужны все; «|» внутри кавычек — любая.
Работает с английским клиентом (поиск в тайнике ищет по тексту на языке игры).
"""
import ctypes
import logging
import sys
import time

log = logging.getLogger("poe2pricer")

# (ключ, название, примерная цена из таблицы, строка поиска)
PRESETS = [
    ("all", "Все ценные (по одному моду)", "",
     '"allow rer|when stab|abyssal d|additional crystal|additional random mod|additional verisium r"'),
    ("rit_reroll", "Ritual · доп. рероллы", "6–15 div", '"allow rer"'),
    ("rit_defer", "Ritual · омены + дешёвый отклад", "1–4 div", '"favours in map have" "deferring"'),
    ("rit_sac", "Ritual · омены + жертвы", "~0.8 div", '"favours in map have" "sacrificed"'),
    ("breach", "Breach · рарки из Unstable", "0–9 div", '"when stab"'),
    ("abyss", "Abyss · Abyssal Depths", "0.5–2 div", '"abyssal d"'),
    ("deli", "Delirium · зеркала + симулякр", "2–8 div", '"fracturing m" "simulacrum sp"'),
    ("temple_crystal", "Temple · доп. кристалл", "0.5–3 div", '"additional crystal"'),
    ("temple_unique", "Temple · уник с рарным модом + бикон", "3–4 div",
     '"unique monsters have" "vaal beacon unique"'),
    ("irr", "Irradiated · доп. мод карты", "0.5–20 div", '"additional random mod"'),
    ("irr_plus", "Irradiated · доп. мод + полезный", "дороже",
     '"additional random mod" "of rare monsters|monster rarity|rarity of items found in|^monsters have [0-9]+% increased eff"'),
    ("exp", "Expedition · доп. Verisium Remnant", "1–20 div", '"additional verisium r"'),
    ("farm", "Фарм табличек (Maxroll)", "", None),       # строки берём из tablets.py
    ("farm_exp", "Фарм Экспедиции (Fubgun)", "", None),
    ("clear", "Очистить поиск", "", ""),
]


def text_for(key):
    import tablets as TB
    for k, _n, _p, s in PRESETS:
        if k == key:
            if k == "farm":
                return TB.FARM_SEARCH
            if k == "farm_exp":
                return TB.EXP_SEARCH
            return s
    return None


VK_CONTROL, VK_RETURN, VK_F, VK_A, VK_V, VK_BACK = 0x11, 0x0D, 0x46, 0x41, 0x56, 0x08
VK_MENU, VK_SHIFT, VK_LWIN = 0x12, 0x10, 0x5B
KEYUP = 0x0002


def _key(vk, up=False):
    ctypes.windll.user32.keybd_event(vk, 0, KEYUP if up else 0, 0)


def _combo(vk):
    _key(VK_CONTROL)
    _key(vk)
    _key(vk, True)
    _key(VK_CONTROL, True)


def game_window():
    if sys.platform != "win32":
        return None
    return ctypes.windll.user32.FindWindowW("POEWindowClass", None) or None


def type_search(text):
    """Вписать строку в поиск тайника игры. Буфер обмена потом возвращаем как был. → True/False."""
    if sys.platform != "win32":
        return False
    import clipcheck
    u = ctypes.windll.user32
    hwnd = game_window()
    if not hwnd:
        return False
    if u.GetForegroundWindow() != hwnd:
        u.SetForegroundWindow(hwnd)
        for _ in range(25):
            time.sleep(0.02)
            if u.GetForegroundWindow() == hwnd:
                break
        else:
            log.warning("Поиск в тайнике: игра не вышла на передний план")
            return False
        time.sleep(0.08)
    t0 = time.time()                       # ждём, пока отпустят Alt/Shift/Win, иначе выйдет другая комбинация
    while time.time() - t0 < 0.6 and any(clipcheck._held(v) for v in (VK_MENU, VK_SHIFT, VK_LWIN, VK_CONTROL)):
        time.sleep(0.02)
    old = clipcheck.get_text()
    try:
        _combo(VK_F)                       # открыть / выделить поиск тайника
        time.sleep(0.06)
        _combo(VK_A)
        time.sleep(0.02)
        if text:
            clipcheck.set_text(text)
            time.sleep(0.03)
            _combo(VK_V)
        else:
            _key(VK_BACK)
            _key(VK_BACK, True)
        time.sleep(0.04)
        _key(VK_RETURN)
        _key(VK_RETURN, True)
        time.sleep(0.1)                    # игра должна успеть прочитать буфер до того, как вернём старый
    finally:
        if old is not None:
            clipcheck.set_text(old)
    return True


class Menu:
    """Меню у курсора: список поисков. Закрывается выбором, Esc, повторной клавишей или уходом курсора."""

    def __init__(self, root, on_pick, warn=None):
        self.root, self.on_pick, self.warn = root, on_pick, warn
        self.win = None

    @property
    def shown(self):
        return self.win is not None

    def close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None

    def toggle(self):
        if self.shown:
            self.close()
        else:
            self.open()

    def open(self):
        import tkinter as tk
        import theme as T
        from i18n import tr
        self.close()
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=T.GOLD_DIM or "#6b5a2a")
        box = tk.Frame(w, bg=T.PANEL or "#1b1d22", padx=4, pady=4)
        box.pack(padx=1, pady=1)
        tk.Label(box, text=tr("Поиск в тайнике"), bg=box["bg"], fg=T.GOLD or "#FFC832",
                 font=T.FONT_B, anchor="w").pack(fill="x", padx=8, pady=(2, 0))
        if self.warn:
            tk.Label(box, text=self.warn, bg=box["bg"], fg=T.ORANGE or "#FFA040", font=T.FONT_SMALL,
                     anchor="w", justify="left", wraplength=330).pack(fill="x", padx=8)
        tk.Label(box, text=tr("открой тайник с табличками и выбери"), bg=box["bg"], fg=T.MUTED or "#999",
                 font=T.FONT_SMALL, anchor="w").pack(fill="x", padx=8, pady=(0, 4))
        hover = T.HOVER or "#2a2d35"
        for key, name, price, _s in PRESETS:
            if key in ("farm", "clear"):
                tk.Frame(box, bg=T.BORDER or "#333", height=1).pack(fill="x", padx=6, pady=3)
            row = tk.Frame(box, bg=box["bg"], cursor="hand2")
            row.pack(fill="x")
            a = tk.Label(row, text=tr(name), bg=box["bg"], fg=T.TEXT or "#eee", font=T.FONT, anchor="w",
                         padx=8, pady=3)
            a.pack(side="left", fill="x", expand=True)
            b = tk.Label(row, text=tr(price) if price else "", bg=box["bg"], fg=T.GREEN or "#35E07A",
                         font=T.FONT_SMALL, padx=8)
            b.pack(side="right")
            parts = (row, a, b)

            def enter(_e, ps=parts):
                for p in ps:
                    p.configure(bg=hover)

            def leave(_e, ps=parts, bg=box["bg"]):
                for p in ps:
                    p.configure(bg=bg)

            for p in parts:
                p.bind("<Enter>", enter)
                p.bind("<Leave>", leave)
                p.bind("<Button-1>", lambda _e, k=key: self._pick(k))
        w.bind("<Escape>", lambda _e: self.close())
        w.update_idletasks()
        x, y = w.winfo_pointerx() + 12, w.winfo_pointery() - 20
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        x = min(x, sw - w.winfo_reqwidth() - 8)
        y = max(8, min(y, sh - w.winfo_reqheight() - 8))
        w.geometry(f"+{x}+{y}")
        self.win = w
        self._watch(time.time(), False)

    def _watch(self, t0, was_inside):
        """Закрыть, если курсор ушёл от меню (после того как в нём побывал) или прошло 20 с."""
        if self.win is None:
            return
        try:
            px, py = self.win.winfo_pointerx(), self.win.winfo_pointery()
            x, y = self.win.winfo_rootx(), self.win.winfo_rooty()
            inside = x - 40 <= px <= x + self.win.winfo_width() + 40 and y - 40 <= py <= y + self.win.winfo_height() + 40
        except Exception:
            return
        if (was_inside and not inside) or time.time() - t0 > 20:
            self.close()
            return
        self.win.after(150, lambda: self._watch(t0, was_inside or inside))

    def _pick(self, key):
        self.close()
        self.on_pick(key)
