"""Поиск в тайнике по клавише (F9): у курсора круговое меню — сектор на каждую механику лиги (Ritual,
Expedition, Abyss…) и «Карты». Навёл на сектор — рядом выезжают готовые поиски этой механики с ценой
с трейда (ежедневный файл цен), выбрал — программа сама вписывает строку в поиск тайника игры
(Ctrl+F → вставить → Enter). Одно нажатие игрока — одно действие, как «stash search» в Exiled Exchange 2.

Поиски табличек собраны по ценам трейда (01.01.2027): в меню только то, что стоит денег (от ~0.25 div).
Каждая часть строки проверена по всем текстам модов табличек клиента — совпадает только со своим модом.
В строке поиска игры: части в кавычках через пробел — нужны все; «|» внутри кавычек — любая.
Работает с английским клиентом (поиск в тайнике ищет по тексту на языке игры).
"""
import ctypes
import logging
import math
import sys
import time

log = logging.getLogger("poe2pricer")

# мод таблички → часть строки поиска (ключи — как в tablets.MODS / tablet_market.STAT_IDS)
TERMS = {
    "remnants": "additional verisium r", "undertaking": "additional random mod", "ancient_fiends": "runic mod",
    "brimming": "number of rare m", "challengers": "^monsters have [0-9]+% increased eff",
    "champions": "spawned from abysses", "crystal": "additional crystal",
    "abounding": "map has [0-9]+% increased monster rarity", "simulacrum": "simulacrum sp",
    "collectors": "rarity of items found in", "cartographer": "waystones found", "elevated": "experience gain",
    "omens": "favours in map have", "dogma": "rerolling favours at", "hoards": "quantity of items dropped by map b",
    "reroll": "allow rer", "defer_cost": "deferring", "sacrifice_tribute": "sacrificed", "unstable_rares": "when stab",
    "hiveblood": "hiveblood", "wombgifts": "wombgifts", "beacon_unique": "vaal beacon unique",
    "depths": "abyssal d", "pit_effect": "closed pit", "fracturing": "fracturing m", "delirium_boss": "unique bosses",
    "mirror_shards": "mirror shards", "vaal_relic": "vaal relic", "unique_rare_mod": "unique monsters have",
    "boss_rarity": "rarity of items dropped by", "boss_waystones": "waystones dropped by", "pack_size": "pack size",
}

# Механика → (подпись, цвет сектора, ценные моды для «всё ценное», [(сочетание модов, подпись)])
# Сочетания — по ценам трейда 01.01.2027 (от ~0.25 div), дорогие первыми.
TABLETS = [
    ("Ritual", "Ritual", "#b03a2e", ["reroll", "omens", "undertaking"], [
        (("reroll", "omens"), "доп. реролл + омены"), (("reroll",), "доп. реролл"),
        (("omens", "defer_cost"), "омены + дешёвый отклад"), (("omens", "undertaking"), "омены + доп. мод карты"),
        (("omens", "dogma"), "омены + дешёвый реролл"), (("omens", "sacrifice_tribute"), "омены + жертвы"),
        (("omens",), "омены"), (("defer_cost", "dogma"), "дешёвый отклад + реролл"),
        (("undertaking",), "доп. мод карты")]),
    ("Expedition", "Expedition", "#2e86c1", ["remnants", "undertaking"], [
        (("remnants", "undertaking"), "доп. Remnant + доп. мод"), (("remnants", "ancient_fiends"), "доп. Remnant + руны"),
        (("remnants", "brimming"), "доп. Remnant + рарки"), (("remnants", "vaal_relic"), "доп. Remnant + Vaal Relic"),
        (("remnants",), "доп. Verisium Remnant"), (("undertaking",), "доп. мод карты")]),
    ("Abyss", "Abyss", "#1e8449", ["undertaking", "depths"], [
        (("undertaking", "challengers"), "доп. мод + эффективность"), (("undertaking", "champions"), "доп. мод + рарки из Abyss"),
        (("undertaking",), "доп. мод карты"), (("depths", "brimming", "abounding"), "Depths + рарки + редкость"),
        (("pit_effect", "brimming", "abounding"), "ямы + рарки + редкость"), (("depths",), "Abyssal Depths")]),
    ("Delirium", "Delirium", "#7d8a94", ["undertaking", "mirror_shards"], [
        (("collectors", "undertaking"), "доп. мод + редкость предметов"), (("simulacrum", "undertaking"), "доп. мод + симулякр"),
        (("undertaking",), "доп. мод карты"), (("mirror_shards",), "осколки зеркал"),
        (("simulacrum", "fracturing"), "симулякр + зеркала")]),
    ("Breach", "Breach", "#8e44ad", ["undertaking", "hiveblood"], [
        (("hiveblood", "wombgifts"), "Hiveblood + Wombgifts"), (("undertaking", "challengers"), "доп. мод + эффективность"),
        (("undertaking",), "доп. мод карты")]),
    ("Temple", "Temple", "#ca6f1e", ["crystal", "undertaking"], [
        (("crystal", "unique_rare_mod"), "кристалл + уник с рарным модом"), (("crystal", "undertaking"), "кристалл + доп. мод"),
        (("crystal", "beacon_unique"), "кристалл + уник бикона"), (("crystal", "challengers"), "кристалл + эффективность"),
        (("crystal", "cartographer"), "кристалл + вэйстоуны"), (("crystal", "abounding"), "кристалл + редкость монстров"),
        (("crystal",), "доп. кристалл"), (("undertaking",), "доп. мод карты")]),
    ("Irradiated", "Irradiated", "#b7950b", ["undertaking"], [
        (("undertaking", "cartographer"), "доп. мод + вэйстоуны"), (("undertaking", "elevated"), "доп. мод + опыт"),
        (("undertaking",), "доп. мод карты")]),
    ("Overseer", "Overseer", "#5d6d7e", ["undertaking"], [
        (("hoards", "boss_rarity"), "добыча + редкость босса"), (("undertaking", "hoards"), "доп. мод + добыча босса"),
        (("undertaking", "challengers"), "доп. мод + эффективность"), (("undertaking",), "доп. мод карты")]),
]

# Карты (вэйстоуны) — по свойствам из сводки тултипа («Monster Effectiveness: +31%»). Пороги — по гайдам
# фарма (см. waystones.py) с допуском MAP_SLACK пунктов вниз: карта на 5% слабее гайда — тоже годится.
MAP_SLACK = 5


def ge_regex(n):
    """Регекс «число ≥ n» для чисел до 999 (без \\d — поиск игры его может не понимать)."""
    n = max(0, int(n))
    parts = []
    if n < 10:
        parts.append(f"[{n}-9]" if n > 0 else "[0-9]")
        n = 10
    if n < 100:
        t, u = divmod(n, 10)
        parts.append(f"{t}[{u}-9]" if u else f"{t}[0-9]")
        if t < 9:
            parts.append(f"[{t + 1}-9][0-9]")
        parts.append("[1-9][0-9][0-9]")
    else:
        h, r = divmod(n, 100)
        t, u = divmod(r, 10)
        parts.append(f"{h}{t}[{u}-9]")
        if t < 9:
            parts.append(f"{h}[{t + 1}-9][0-9]")
        if h < 9:
            parts.append(f"[{h + 1}-9][0-9][0-9]")
    return "(" + "|".join(parts) + ")"


def _prop(name, n):
    return f'"{name}: .{ge_regex(n - MAP_SLACK)}%"'


MAPS = [
    ("map_tablets", "фарм табличек", f"T15+ · карты {100 - MAP_SLACK}%+ · эфф. {29 - MAP_SLACK}%+",
     '"tier 1[56]" ' + _prop("drop chance", 100) + " " + _prop("effectiveness", 29)),
    ("map_exp", "фарм Экспедиции", f"эфф. {15 - MAP_SLACK}%+ · монстры {20 - MAP_SLACK}%+",
     _prop("effectiveness", 15) + " " + _prop("monster rarity", 20)),
    ("map_eff", "эффективность монстров", f"{30 - MAP_SLACK}%+", _prop("effectiveness", 30)),
    ("map_rarity", "редкость монстров", f"{50 - MAP_SLACK}%+", _prop("monster rarity", 50)),
]
# Irradiated для фарма (гайды из tablets.py) — в секторе Irradiated, ниже ценных сочетаний
EXTRA_IRR = [("farm", "для фарма табличек (Maxroll)"), ("farm_exp", "для фарма Экспедиции (Fubgun)")]


def _q(term):
    return f'"{term}"'


def tablet_search(ttype, combo):
    return " ".join([_q(f"{ttype.lower()} tab")] + [_q(TERMS[k]) for k in combo])


MIN_CHAOS = 10          # табличка дешевле 10 chaos не нужна (договорились 01.01.2027)
MENU_MIN = MIN_CHAOS * 0.9   # в меню — с запасом 10%: цена с трейда — самый дешёвый лот, а хороший ролл
                             # мода стоит дороже (Abyssal Depths: дешёвые лоты 9c при ролле 10–12%, 20% — от 10c)
_PRICES = {}            # последние цены трейда (ключ → (lo, hi) div) и курс — для «всё ценное»


def _valuable(ttype):
    """Моды для «всё ценное» типа: каждый главный мод, который по трейду стоит от 10 chaos сам по себе
    ИЛИ входит хотя бы в одно сочетание от 10 chaos (омены 8c, но «омены + отклад» 18c — омены берём).
    Моды-«множители» (эффективность, редкость…) не берём: они есть почти на каждой табличке."""
    from tablet_market import MULT
    keys = TABLETS_BY[ttype][3]
    pr, cpd = _PRICES.get("p") or {}, _PRICES.get("cpd")
    if not pr or not cpd:
        return list(keys)
    ok = []
    for qid, (lo, _hi) in pr.items():
        t, _, combo = qid.partition("|")
        if t != ttype or not combo or combo.startswith("@") or lo * cpd < MENU_MIN:
            continue
        for k in combo.split("+"):
            if k not in MULT and k in TERMS and k not in ok:
                ok.append(k)
    ok.sort(key=lambda k: (k not in keys, keys.index(k) if k in keys else 0))
    return ok or [keys[0]]


def all_search(ttype):
    return f'{_q(ttype.lower() + " tab")} "{"|".join(TERMS[k] for k in _valuable(ttype))}"'


def all_valuable():
    """Всё ценное по всем механикам одной строкой: моды по убыванию цены своего лучшего сочетания,
    пока строка влезает в поиск игры (в нём не больше 250 знаков)."""
    pr, cpd = _PRICES.get("p") or {}, _PRICES.get("cpd")
    best = {}
    for t in TABLETS:
        for k in _valuable(t[0]):
            v = max([lo for q, (lo, _h) in pr.items() if q.startswith(t[0] + "|") and k in
                     q.partition("|")[2].split("+")] or [0])
            best[TERMS[k]] = max(best.get(TERMS[k], 0), v)
    terms = sorted(best, key=lambda x: -best[x])
    out = []
    for term in terms:
        if len('"' + "|".join(out + [term]) + '"') > 250:
            break
        out.append(term)
    return '"' + "|".join(out) + '"'


TABLETS_BY = {t[0]: t for t in TABLETS}


def entries():
    """Все пункты меню: id → (название для журнала, строка поиска, ключ цены в файле трейда или None)."""
    import tablets as TB
    out = {"all": ("Все ценные таблички", all_valuable(), None), "clear": ("Очистить поиск", "", None)}
    for ttype, title, _c, _v, items in TABLETS:
        out[f"{ttype}|*"] = (f"{title} · всё ценное", all_search(ttype), None)
        for combo, label in items:
            out[f"{ttype}|{'+'.join(combo)}"] = (f"{title} · {label}", tablet_search(ttype, combo),
                                                  f"{ttype}|{'+'.join(combo)}")
    out["farm"] = ("Irradiated · для фарма табличек (Maxroll)", TB.FARM_SEARCH, None)
    out["farm_exp"] = ("Irradiated · для фарма Экспедиции (Fubgun)", TB.EXP_SEARCH, None)
    for k, label, hint, s in MAPS:
        out[k] = (f"Карты · {label} ({hint})", s, None)
    return out


def text_for(key):
    e = entries().get(key)
    return e[1] if e else None


def name_for(key):
    e = entries().get(key)
    return e[0] if e else key


def market_prices(db):
    """{ключ «Ritual|reroll+omens»: (lo, hi) в div} по ежедневному файлу трейда — для подписей в меню."""
    try:
        import statistics
        import tablet_market as M
        from paths import DATA_DIR
        d = M.load(DATA_DIR)
        if not d or not db:
            return {}
        rates = M.trade_rates(d, db)
        out = {}
        for k, r in d["results"].items():
            ps = sorted(p for p in (M.to_div(x[0], x[1], db, rates) for x in M.fresh(r.get("rows") or [], d, 4)) if p)
            ps = [p for p, _ in M.drop_bait([(p, None) for p in ps])]
            if ps:
                lo = ps[1] if len(ps) >= 6 else ps[0]
                hi = min(statistics.median(ps[:6]) if len(ps) >= 3 else lo, lo * 3)
                out[k] = (lo, max(lo, hi))
        return out
    except Exception:
        log.exception("Цены для меню поиска")
        return {}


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




def fmt_price(lo, hi, cpd):
    def one(v):
        if v >= 1:
            return f"{v:.1f}".rstrip("0").rstrip(".")
        c = v * (cpd or 0)
        return f"{c:.0f}c" if c >= 1 else "<1c"
    if lo >= 1 or hi >= 1:
        a, b = one(lo), one(hi)
        return (a if a == b else f"{a}–{b}") + " div"
    a, b = one(lo), one(hi)
    return a if a == b else f"{a}–{b}"


class Menu:
    """Круговое меню у курсора. Кольцо — механики и «Карты», середина — «всё ценное» / «очистить».
    Навёл на сектор — он выдвигается и светится, сбоку выезжают поиски этой механики с ценой.
    Фигуры рисуются Pillow со сглаживанием (у Tk-холста на Windows края «лесенкой»), надписи — Tk (чётче).
    Закрывается выбором, Esc, повторной клавишей, уходом курсора далеко от меню или через 25 с."""

    R_OUT, R_IN = 158, 56          # радиусы кольца
    POP = 9                        # насколько выдвигается сектор под курсором
    PILL_W, PILL_H, PILL_GAP = 350, 30, 5
    SS = 3                         # сглаживание: рисуем в 3 раза крупнее и уменьшаем
    KEY = "#010203"                # цвет «прозрачности» окна (Windows -transparentcolor)
    KEY_RGB = (1, 2, 3)

    def __init__(self, root, on_pick, warn=None, db=None):
        self.root, self.on_pick, self.warn, self.db = root, on_pick, warn, db
        self.win = None
        self.sectors = [(t[0], t[1], t[2]) for t in TABLETS] + [("maps", "Карты", "#34495e")]
        self._img = {}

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
            self._img = {}

    def toggle(self):
        # повторное нажатие сразу после открытия не закрывает (дребезг / двойное срабатывание клавиши)
        if self.shown and time.time() - getattr(self, "_opened", 0) > 0.4:
            self.close()
            log.info("Меню поиска: закрыто клавишей")
        elif not self.shown:
            try:
                self.open()
                self._opened = time.time()
                log.info("Меню поиска: открыто")
            except Exception:
                log.exception("Меню поиска не открылось")
                self.close()

    def _force_top(self):
        """Поверх игры и оверлея: Tk-флаг «-topmost» у окна без рамки иногда не срабатывает,
        пока окно не показано, — тогда меню оказывается под игрой и «не открывается»."""
        if sys.platform != "win32" or self.win is None:
            return
        try:
            u = ctypes.windll.user32
            hwnd = u.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            # HWND_TOPMOST, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
            u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010 | 0x0040)
        except Exception:
            pass

    # --- содержимое секторов ---
    def _items(self, sec):
        from i18n import tr
        if sec == "maps":
            return [(k, tr(label), "~" + tr(hint)) for k, label, hint, _s in MAPS]
        _t, title, _c, _v, items = TABLETS_BY[sec]
        cpd = getattr(self.db, "chaos_per_div", None)
        out = [(f"{sec}|*", tr("всё ценное"), "")]
        for combo, label in items:
            k = f"{sec}|{'+'.join(combo)}"
            p = self.prices.get(k)
            if p and cpd and p[0] * cpd < MENU_MIN:       # дешевле ~10 chaos — не показываем
                continue
            out.append((k, tr(label), fmt_price(p[0], p[1], cpd) if p else ""))
        if sec == "Irradiated":
            out += [(k, tr(label), "") for k, label in EXTRA_IRR]
        return out

    def open(self):
        import tkinter as tk
        import theme as T
        self.close()
        self.prices = market_prices(self.db)
        _PRICES.update(p=self.prices, cpd=getattr(self.db, "chaos_per_div", None))
        longest = max(len(self._items(s[0])) for s in self.sectors)
        self.W = 2 * (self.R_OUT + self.POP + 26 + self.PILL_W) + 24
        self.H = max(2 * (self.R_OUT + self.POP) + 90, longest * (self.PILL_H + self.PILL_GAP) + 60)
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        try:
            w.attributes("-transparentcolor", self.KEY)
        except Exception:
            pass
        c = tk.Canvas(w, width=self.W, height=self.H, bg=self.KEY, highlightthickness=0)
        c.pack()
        self.c, self.cx, self.cy = c, self.W // 2, self.H // 2
        self.font, self.font_b, self.font_s = T.FONT, T.FONT_B, T.FONT_SMALL
        self.hover = None
        self.pills, self.pill_hot = [], None
        self._ring_item = c.create_image(self.cx, self.cy, anchor="center", tags="ringimg")
        self._draw_ring()
        if self.warn:
            c.create_text(self.cx, self.cy + self.R_OUT + self.POP + 26, text=self.warn, fill="#FFA040",
                          font=self.font_s, width=2 * self.R_OUT + 160)
        c.bind("<Motion>", self._motion)
        c.bind("<Button-1>", self._click)
        w.bind("<Escape>", lambda _e: self.close())
        px, py = w.winfo_pointerx(), w.winfo_pointery()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        x = min(max(0, px - self.cx), sw - self.W)
        y = min(max(0, py - self.cy), sh - self.H)
        w.geometry(f"{self.W}x{self.H}+{x}+{y}")
        self.win = w
        w.update_idletasks()
        w.deiconify()
        w.lift()
        self._force_top()
        self._watch(time.time())

    def _sector_angles(self, i):
        """→ (начальный угол для Tk, ширина): сектор 0 — сверху, дальше по часовой."""
        n = len(self.sectors)
        step = 360 / n
        return 90 - i * step - step / 2, step

    # --- рисование ---
    def _ring_image(self):
        from PIL import Image, ImageDraw, ImageFilter
        S, R, r, pop = self.SS, self.R_OUT, self.R_IN, self.POP
        size = 2 * (R + pop + 14)
        big = size * S
        c0 = big / 2
        img = Image.new("RGBA", (big, big), self.KEY_RGB + (0,))
        # тень под кольцом
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([c0 - (R + 6) * S, c0 - (R + 2) * S, c0 + (R + 6) * S, c0 + (R + 10) * S],
                                   fill=(0, 0, 0, 170))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6 * S)))
        d = ImageDraw.Draw(img)
        # подложка кольца и золотой обод
        d.ellipse([c0 - (R + 3) * S, c0 - (R + 3) * S, c0 + (R + 3) * S, c0 + (R + 3) * S], fill=(12, 13, 17, 255))
        for i, (key, _title, color) in enumerate(self.sectors):
            a0, step = self._sector_angles(i)
            hot = key == self.hover
            rad = R + (pop if hot else 0)
            base = _rgb(color)
            # радиальный градиент: к краю светлее; свой сектор ярче
            k_in, k_out = (0.55, 1.05) if hot else (0.28, 0.55)
            steps = 14
            # PIL: углы по часовой от «3 часов» → переводим из Tk (против часовой)
            start, end = -(a0 + step) + 0.6, -a0 - 0.6
            for j in range(steps):
                t = j / (steps - 1)
                rr = rad - (rad - r) * t
                kk = k_out + (k_in - k_out) * t
                col = tuple(min(255, int(ch * kk + 18 * (1 - t) * (1 if hot else 0.3))) for ch in base) + (255,)
                d.pieslice([c0 - rr * S, c0 - rr * S, c0 + rr * S, c0 + rr * S], start, end, fill=col)
            # светлая кромка по внешнему краю сектора
            edge = tuple(min(255, int(ch * (1.35 if hot else 0.8) + 30)) for ch in base) + (255,)
            d.arc([c0 - rad * S, c0 - rad * S, c0 + rad * S, c0 + rad * S], start, end, fill=edge, width=2 * S)
        if self.hover and self.hover not in ("all", "clear"):        # свечение вокруг выбранного сектора
            i = [s[0] for s in self.sectors].index(self.hover)
            a0, step = self._sector_angles(i)
            gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            rr = R + pop + 4
            ImageDraw.Draw(gl).pieslice([c0 - rr * S, c0 - rr * S, c0 + rr * S, c0 + rr * S], -(a0 + step), -a0,
                                        fill=_rgb(self.sectors[i][2]) + (150,))
            gl = gl.filter(ImageFilter.GaussianBlur(7 * S))
            under = Image.new("RGBA", (big, big), self.KEY_RGB + (0,))
            under.alpha_composite(gl)
            under.alpha_composite(img)
            img = under
            d = ImageDraw.Draw(img)
        # центр: тёмный диск с золотым кольцом и двумя половинами
        rc = r - 4
        d.ellipse([c0 - r * S, c0 - r * S, c0 + r * S, c0 + r * S], fill=(12, 13, 17, 255))
        d.ellipse([c0 - rc * S, c0 - rc * S, c0 + rc * S, c0 + rc * S], fill=(24, 26, 32, 255),
                  outline=(201, 162, 39, 255), width=2 * S)
        if self.hover in ("all", "clear"):
            top = self.hover == "all"
            d.pieslice([c0 - (rc - 2) * S, c0 - (rc - 2) * S, c0 + (rc - 2) * S, c0 + (rc - 2) * S],
                       180 if top else 0, 360 if top else 180,
                       fill=(92, 74, 24, 255) if top else (52, 56, 66, 255))
        d.line([c0 - (rc - 10) * S, c0, c0 + (rc - 10) * S, c0], fill=(70, 62, 40, 255), width=S)
        img = img.resize((size, size), Image.LANCZOS)
        return _on_key(img, self.KEY_RGB)

    def _draw_ring(self):
        from PIL import ImageTk
        c, cx, cy = self.c, self.cx, self.cy
        self._img["ring"] = ImageTk.PhotoImage(self._ring_image())
        c.itemconfigure(self._ring_item, image=self._img["ring"])
        c.delete("ringtxt")
        R, r = self.R_OUT, self.R_IN
        for i, (key, title, color) in enumerate(self.sectors):
            a0, step = self._sector_angles(i)
            hot = key == self.hover
            mid = math.radians(a0 + step / 2)
            tr_ = (R + r) / 2 + 8 + (self.POP / 2 if hot else 0)
            c.create_text(cx + tr_ * math.cos(mid), cy - tr_ * math.sin(mid), text=_tr(title),
                          fill="#ffffff" if hot else "#d7d9de", font=self.font_b if hot else self.font,
                          tags="ringtxt")
        top_hot, bot_hot = self.hover == "all", self.hover == "clear"
        c.create_text(cx, cy - 17, text=_tr("всё\nценное"), justify="center",
                      fill="#FFD75A" if top_hot else "#d9b84a", font=self.font_b if top_hot else self.font_s,
                      tags="ringtxt")
        c.create_text(cx, cy + 19, text=_tr("очистить"),
                      fill="#ffffff" if bot_hot else "#9aa0aa", font=self.font_b if bot_hot else self.font_s,
                      tags="ringtxt")

    def _pill_image(self, color, hot):
        from PIL import Image, ImageDraw
        key = ("pill", color, hot)
        if key in self._img:
            return self._img[key]
        from PIL import ImageTk
        S, w, h = self.SS, self.PILL_W, self.PILL_H
        img = Image.new("RGBA", (w * S, h * S), self.KEY_RGB + (0,))
        d = ImageDraw.Draw(img)
        base = _rgb(color)
        fill = tuple(int(ch * 0.32 + 30) for ch in base) if hot else (22, 24, 29)
        d.rounded_rectangle([S, S, (w - 1) * S, (h - 1) * S], radius=9 * S, fill=fill + (255,),
                            outline=tuple(min(255, int(ch * (1.2 if hot else 0.75) + 20)) for ch in base) + (255,),
                            width=(2 if hot else 1) * S)
        d.rounded_rectangle([4 * S, 6 * S, 8 * S, (h - 6) * S], radius=2 * S, fill=base + (255,))   # цветная метка
        ph = ImageTk.PhotoImage(_on_key(img.resize((w, h), Image.LANCZOS), self.KEY_RGB))
        self._img[key] = ph
        return ph

    def _show_pills(self, sec):
        c = self.c
        c.delete("pill")
        self.pills, self.pill_hot = [], None
        i = [s[0] for s in self.sectors].index(sec)
        a0, step = self._sector_angles(i)
        mid = math.radians(a0 + step / 2)
        right = math.cos(mid) >= -1e-6
        items = self._items(sec)
        h = self.PILL_H + self.PILL_GAP
        y_c = self.cy - math.sin(mid) * self.R_OUT * 0.7
        y0 = y_c - len(items) * h / 2
        y0 = max(6, min(y0, self.H - len(items) * h - 6))
        color = next(s[2] for s in self.sectors if s[0] == sec)
        ring = self.R_OUT + self.POP + 18
        for j, (key, label, price) in enumerate(items):
            y = y0 + j * h
            top, bot = y - self.cy, y + self.PILL_H - self.cy          # ближний к центру край пилюли
            dy = 0 if top <= 0 <= bot else min(abs(top), abs(bot))
            base = math.sqrt(max(0.0, ring ** 2 - dy ** 2)) if dy < ring else 0
            x = self.cx + base + 8 if right else self.cx - base - 8 - self.PILL_W
            img = c.create_image(x, y, anchor="nw", image=self._pill_image(color, False),
                                 tags=("pill", f"pillimg{j}"))
            allv = key.endswith("|*")
            c.create_text(x + 16, y + self.PILL_H / 2, text=label, anchor="w",
                          fill="#ffffff" if allv else "#e6e6e6", font=self.font_b if allv else self.font,
                          tags=("pill",))
            if price:                                  # «~…» — подсказка, а не цена
                hint = price.startswith("~")
                c.create_text(x + self.PILL_W - 10, y + self.PILL_H / 2, text=price.lstrip("~"), anchor="e",
                              fill="#8f96a3" if hint else "#4BE38A", font=self.font_s, tags=("pill",))
            self.pills.append((key, x, y, x + self.PILL_W, y + self.PILL_H, j, img))
        self.pill_sec, self.pill_color = sec, color

    def _where(self, x, y):
        dx, dy = x - self.cx, self.cy - y
        d = math.hypot(dx, dy)
        if d <= self.R_IN:
            return "all" if dy >= 0 else "clear"
        if d <= self.R_OUT + self.POP + 4:
            ang = (90 - math.degrees(math.atan2(dy, dx))) % 360      # 0 — вверх, по часовой
            step = 360 / len(self.sectors)
            return self.sectors[int(((ang + step / 2) % 360) // step)][0]
        return None

    def _pill_at(self, x, y):
        for key, x0, y0, x1, y1, j, _img in self.pills:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key, j
        return None, None

    def _motion(self, e):
        key, j = self._pill_at(e.x, e.y)
        if j != self.pill_hot:
            for _k, *_r, jj, img in self.pills:
                if jj in (j, self.pill_hot):
                    self.c.itemconfigure(img, image=self._pill_image(self.pill_color, jj == j))
            self.pill_hot = j
        if key:
            return
        where = self._where(e.x, e.y)
        if where != self.hover and where is not None:
            self.hover = where
            self._draw_ring()
            if where in ("all", "clear"):
                self.c.delete("pill")
                self.pills, self.pill_hot = [], None
            else:
                self._show_pills(where)

    def _click(self, e):
        key, _j = self._pill_at(e.x, e.y)
        if not key:
            where = self._where(e.x, e.y)
            if where in ("all", "clear"):
                key = where
            elif where and where != "maps":
                key = f"{where}|*"
        if key:
            self.close()
            self.on_pick(key)

    def _watch(self, t0):
        """Закрыть, если курсор ушёл далеко от меню или прошло 25 с."""
        if self.win is None:
            return
        try:
            px = self.win.winfo_pointerx() - self.win.winfo_rootx()
            py = self.win.winfo_pointery() - self.win.winfo_rooty()
        except Exception:
            return
        if not (-60 <= px <= self.W + 60 and -60 <= py <= self.H + 60) or time.time() - t0 > 25:
            self.close()
            log.info("Меню поиска: закрыто (курсор ушёл или прошло 25 с)")
            return
        if time.time() - t0 < 1.0:
            self._force_top()                  # первые полсекунды игра может перекрыть окно
        self.win.after(150, lambda: self._watch(t0))


def _rgb(hexcol):
    return tuple(int(hexcol[i:i + 2], 16) for i in (1, 3, 5))


def _on_key(img, key_rgb):
    """RGBA → RGB на цвете-ключе окна: полупрозрачные края сливаем с тёмной подложкой (#0c0d11), а
    полностью прозрачное — ровно в ключ, чтобы Windows сделала его прозрачным."""
    from PIL import Image
    bg = Image.new("RGBA", img.size, (12, 13, 17, 255))
    bg.alpha_composite(img)
    out = bg.convert("RGB")
    a = img.getchannel("A").point(lambda v: 255 if v < 8 else 0)
    out.paste(Image.new("RGB", img.size, key_rgb), mask=a)
    return out


def _dim(hexcol, k=0.55):
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (int(r * k), int(g * k), int(b * k))


def _tr(s):
    from i18n import tr
    return tr(s)
