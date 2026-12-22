"""Экспедиция: окно «Uncharted Waters» на атласе (логбук). Читает слухи острова («Cold as ice…»)
и подсказывает по таблице, что там: тип карты, что даёт, оценка (S+ … D).

Таблица по умолчанию — RUMOURS ниже (по шпаргалке Expedition Cheatsheet, автор Jestra1220).
Свою можно положить в rumours.json рядом с настройками — она заменит строки с теми же слухами.
"""
import difflib
import json
import re

import cv2
import numpy as np

ANCHOR = "anchor_rumours.png"     # кнопка «Island Rumours»
REF_H = 1080
FOUND_MIN = 0.8                   # на окне слухов 0.98–1.0, на остальном экране не выше ~0.55

# слух → (тип карты, что даёт, оценка, раздел). Оценки — из шпаргалки Jestra1220; названия карт и что внутри
# сверены с гайдами (conquestcapped.com, декабрь 2026). Как слух написан в игре — в ALIASES.
RUMOURS = {
    "fallen stars":       ("Moor of Fallen Skies", "Runestones, 10-rune Remnant", "S+", "rumour"),
    "cold as ice":        ("Frigid Bluffs", "Old Expedition", "A+", "rumour"),
    "nothing to drink":   ("Stagnant Basin", "Oil", "A", "rumour"),
    "endless cliffs":     ("Craggy Peninsula", "Rarity / Rogue Exiles", "A", "rumour"),
    "sulphite":           ("Scorched Cay", "Increased Rarity", "A", "rumour"),
    "unknown ruins":      ("Exhumed Ruins", "Precursor Leylines, free region", "B", "rumour"),
    "something fishy":    ("Bleached Shoals", "Gold, clam chests", "B", "rumour"),
    "it's warm":          ("Grazed Prairie", "Exp / Beyond / Hoards", "B", "rumour"),
    "bleak and awful":    ("Barren Atoll", "Strongbox", "B", "rumour"),
    "it's dry at least":  ("Sloughed Gully", "Monster effectiveness", "D", "rumour"),
    "wild, roaming free": ("Lush Isle", "Exp, Azmeri / Karui", "D", "rumour"),
    "reflective waters":  ("The Fractured Lake", "Ring Bases", "A", "unique"),
    "all that glitters":  ("Castaway", "Gold", "A", "unique"),
    "almost paradise":    ("Untainted Paradise", "Exp, no items", "C", "unique"),
    "a good fellow":      ("Moment of Zen", "Seer: random unique", "C", "unique"),
    "crazed chieftain":   ("The Jade Isles", "Boss, Rakiata's Flow", "A", "unique"),   # нет в шпаргалке — оценка по гайду
    "origin of the fall": ("Obscure Island", "Boss: Olroth", "A", "boss"),
    "stardrinker":        ("Secluded Temple", "Boss: Uhtred", "A", "boss"),
    "last to fall":       ("Mournful Cliffside", "Boss: Vorana", "B", "boss"),
    "end of the circle":  ("Sprawling Jungle", "Boss: Medved", "B", "boss"),
}
# как слух написан в игре, если отличается от таблицы
ALIASES = {
    "somethin' fishy": "something fishy",
    "nothin' to drink": "nothing to drink",
    "warm but risky": "it's warm",          # в шпаргалке «It's Warm»; в игре — «Warm but risky…» (Grazed Prairie)
    "wild roaming free": "wild, roaming free",
    "the last to fall": "last to fall",
}
RANK = ["S+", "S", "A+", "A", "B+", "B", "C", "D"]

# Заметки по гайду Fubgun (Mobalytics, Expedition 1.0). Боссы из гайда — стоит брать; из уникальных карт
# хороша только Fallen Skies (гарантирован Perfect Flux), остальные автор не советует.
FUBGUN = {
    "fallen stars":       ("гарантирован Perfect Flux", 0),
    "stardrinker":        ("стоит брать · Uhtred — Runeseeker's Call", 0),
    "origin of the fall": ("стоит брать", 0),
    "last to fall":       ("стоит брать", 0),
    "end of the circle":  ("стоит брать", 0),
    "reflective waters":  ("не стоит", 1),
    "all that glitters":  ("не стоит", 1),
    "almost paradise":    ("не стоит", 1),
    "a good fellow":      ("не стоит", 1),
}


def note(key):
    """Заметка (по гайду Fubgun) к слуху → (текст, «не советует»: 1/0) или (None, 0)."""
    return FUBGUN.get(key, (None, 0))

_tpl = None


def _anchor():
    global _tpl
    if _tpl is None:
        from paths import RES_DIR
        img = cv2.imread(str(RES_DIR / ANCHOR))
        _tpl = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img is not None else False
    return _tpl if _tpl is not False else None


def table():
    """Таблица слухов: встроенная + правки пользователя из rumours.json (если есть)."""
    t = {k: list(v) for k, v in RUMOURS.items()}
    try:
        from paths import APP_DIR
        f = APP_DIR / "rumours.json"
        if f.exists():
            for k, v in json.loads(f.read_text("utf-8")).items():
                if isinstance(v, (list, tuple)) and len(v) >= 3:
                    t[norm(k)] = list(v) + ["rumour"] * (4 - len(v))
    except Exception:
        pass
    return t


def norm(s):
    s = s.replace("’", "'").replace("`", "'").lower()
    s = re.sub(r"[^a-z' ,!]+", " ", s)
    s = re.sub(r"[.!]+", "", s)
    return re.sub(r"\s+", " ", s).strip(" ,")


_SKEL = str.maketrans({"w": "n", "m": "n", "u": "n", "v": "n", "l": "i", "t": "i", "1": "i", "f": "i",
                       "'": None, ",": None, " ": None})


def _skel(s):
    return s.translate(_SKEL)


def find_popup(screen_bgr):
    """Окно слухов: {'cx','top','s','score'} — центр кнопки «Island Rumours» по x, её низ, масштаб."""
    tpl = _anchor()
    if tpl is None:
        return None
    H = screen_bgr.shape[0]
    f = 0.5
    gray = cv2.cvtColor(cv2.resize(screen_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    s0 = H / REF_H
    best = (0.0, None, None, None)
    for k in (0.9, 0.95, 1.0, 1.05, 1.1):
        s = s0 * k
        t = cv2.resize(tpl, None, fx=s * f, fy=s * f, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= gray.shape[0] or t.shape[1] >= gray.shape[1] or t.shape[0] < 6:
            continue
        _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED))
        if v > best[0]:
            best = (v, loc, s, t.shape)
    if best[0] < 0.6:                                   # грубый поиск на уменьшенном экране
        return None
    # уточняем в полном размере рядом с находкой
    (x, y), s = best[1], best[2]
    t = cv2.resize(tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    th, tw = t.shape
    pad = int(12 * s)
    X0, Y0 = max(0, int(x / f) - pad), max(0, int(y / f) - pad)
    roi = cv2.cvtColor(screen_bgr[Y0:Y0 + th + 2 * pad, X0:X0 + tw + 2 * pad], cv2.COLOR_BGR2GRAY)
    if roi.shape[0] < th or roi.shape[1] < tw:
        return None
    _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))
    if v < FOUND_MIN:
        return None
    x, y, f = (X0 + loc[0]), (Y0 + loc[1]), 1.0
    best = (v, None, s, None)
    return {"cx": (x + tw / 2) / f, "top": (y + th) / f, "s": s, "score": best[0]}


def row_boxes(popup, screen_shape, n=3):
    """Строки слухов под кнопкой: [(x0, y0, x1, y1)] на экране."""
    s = popup["s"]
    H, W = screen_shape[:2]
    out = []
    for i in range(n):
        cy = popup["top"] + 22 * s + 41 * s * i
        y0, y1 = int(cy - 17 * s), int(cy + 17 * s)
        x0, x1 = int(popup["cx"] - 135 * s), int(popup["cx"] + 135 * s)   # без рамки пергамента
        if y1 < H and x0 >= 0 and x1 <= W:
            out.append((x0, y0, x1, y1))
    return out


def match(text, tbl=None):
    """OCR-строка → (ключ таблицы, похожесть) или (None, 0)."""
    tbl = tbl or table()
    t = norm(text)
    if len(t) < 4:
        return None, 0.0
    names = list(tbl) + list(ALIASES)
    best, score = None, 0.0
    ts = _skel(t)
    for n in names:
        # рукописный шрифт: распознавание путает n/w/m/u/v и i/l/t — сравниваем ещё и «скелеты» слов
        r = max(difflib.SequenceMatcher(None, t, n).ratio(),
                difflib.SequenceMatcher(None, ts, _skel(n)).ratio() - 0.04)
        if r > score:
            best, score = n, r
    if score < 0.6:
        return None, score
    return ALIASES.get(best, best), score


def read_rumours(screen_bgr, popup, ocr=None):
    """[{'key','text','y','x0','x1','map','mods','rating','kind'}] — слухи в окне с оценками."""
    from expedition import win_ocr_lines
    reader = ocr or win_ocr_lines
    tbl = table()
    out = []
    for x0, y0, x1, y1 in row_boxes(popup, screen_bgr.shape):
        g = cv2.cvtColor(screen_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        if g.size == 0 or g.std() < 12:                    # пустая строка пергамента
            continue
        g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        g = np.ascontiguousarray(cv2.copyMakeBorder(g, 12, 12, 12, 12, cv2.BORDER_REPLICATE))
        text = " ".join(L["text"] for L in reader(g))
        key, sc = match(text, tbl)
        if not key:
            continue
        mp, mods, rating, kind = (tbl[key] + ["rumour"])[:4]
        out.append({"key": key, "text": text, "score": sc, "y": (y0 + y1) / 2, "x0": x0, "x1": x1,
                    "map": mp, "mods": mods, "rating": rating, "kind": kind})
    return out


def rank(rating):
    r = (rating or "").strip().upper()
    return RANK.index(r) if r in RANK else len(RANK)
