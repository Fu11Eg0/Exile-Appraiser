"""Что падает с боссов: пинаклы (Arbiter, Xesht, Kulemak…) и аномалии с линейными гемами поддержки
(Manoki → Rakiata's Flow и т. п.). Наводишь на фрагмент, ключ хранилища или линейный гем — рядом плашка:
кто это, где найти и что там дороже всего по текущим ценам. Шансов выпадения нет нигде (GGG их не публикует),
поэтому показываем только список и цены.

Данные bosses.json — из проекта Exiled Exchange 2 (MIT, github.com/Kvan7/Exiled-Exchange-2), make_bosses.py."""
import difflib
import json
import logging
import re
from pathlib import Path

log = logging.getLogger("poe2pricer")
_data = None


def letters(s):
    return re.sub(r"[^a-z]+", "", (s or "").lower())


def load():
    global _data
    if _data is not None:
        return _data
    _data = {"bosses": [], "entry": {}}
    try:
        from paths import RES_DIR
        d = json.loads((Path(RES_DIR) / "bosses.json").read_text("utf-8"))
    except Exception as e:
        log.info("Список добычи боссов не загрузился (%s)", e)
        return _data
    _data["bosses"] = d.get("bosses", [])
    for b in _data["bosses"]:
        for n in b.get("entry", []):
            k = letters(n)
            if len(k) >= 5:
                _data["entry"].setdefault(k, b)
    _data["keys"] = list(_data["entry"])
    return _data


def where(b):
    import i18n
    return b.get("where_en") if getattr(i18n, "LANG", "ru") == "en" else b.get("where_ru")


def priced(b, db):
    """Добыча босса с ценами, дорогое сверху: [(название, цена в div или None, цена надёжна)].
    Цена ненадёжна, если на poe.ninja мало лотов (меньше 20) — у таких рядом ставим «?»."""
    by = getattr(db, "_by_letters", None)
    if by is None or getattr(db, "_by_letters_ts", None) != db.timestamp:
        by = {}
        for e in db.entries:
            k = letters(e["name"])
            old = by.get(k)
            if old is None or (e.get("listings") or 0) > (old.get("listings") or 0):
                by[k] = e
        db._by_letters, db._by_letters_ts = by, db.timestamp
    out, seen = [], set()
    for n in b.get("drops", []):
        e = by.get(letters(n))
        key = letters(n)
        if key in seen:
            continue
        if e is None and any(letters(m) != key and difflib.SequenceMatcher(None, letters(m), key).ratio() > 0.92
                             for m in b.get("drops", []) if letters(m) in by):
            continue                                   # опечатка в данных («Techrod» / «Tecrod») — дубль
        seen.add(key)
        sure = not e or e.get("listings") is None or e["listings"] >= 20
        out.append((n, e["value"] if e else None, sure))
    out.sort(key=lambda t: (t[1] is not None and t[2], t[1] or -1), reverse=True)   # сомнительные цены — ниже
    return out


def fmt_item(n, v, sure, fmt):
    return f"{n} {fmt(v)}" + ("" if sure else "?")


def match_name(text):
    d = load()
    k = letters(text)
    if len(k) < 5:
        return None
    if k in d["entry"]:
        return d["entry"][k]
    if len(k) >= 8:
        m = difflib.get_close_matches(k, d["keys"], n=1, cutoff=0.9)
        if m:
            return d["entry"][m[0]]
    return None


def read_lines(lines):
    """Строки тултипа → (босс, box) или None. Название предмета — одна из верхних строк тултипа."""
    if not lines:
        return None
    lines = sorted(lines, key=lambda L: min(w["y"] for w in L["words"]))
    for L in lines[:3]:
        b = match_name(L["text"])
        if b:
            xs0 = [w["x"] for L2 in lines for w in L2["words"]]
            ys0 = [w["y"] for L2 in lines for w in L2["words"]]
            xs1 = [w["x"] + w["w"] for L2 in lines for w in L2["words"]]
            ys1 = [w["y"] + w["h"] for L2 in lines for w in L2["words"]]
            return b, (min(xs0), min(ys0), max(xs1), max(ys1))
    return None


def label(b, db, fmt, top=3):
    """Плашка: [(tier, текст)] — кто это и что там дороже всего."""
    from i18n import tr
    items = [(n, v, ok) for n, v, ok in priced(b, db) if v is not None]
    head = f"{b['name']} · {where(b)}"
    if not items:
        return [("mid", head)]
    best = items[0][1]
    items = [items[0]] + [t for t in items[1:] if t[1] >= min(best * 0.05, 0.5)]     # мелочь рядом с дорогим не нужна
    if not items[0][2]:
        best = max((t[1] for t in items if t[2]), default=best)
    tier = "jackpot" if best >= 20 else "good" if best >= 2 else "mid"
    shown = []                                     # плашка не шире ~75 знаков, но хотя бы одна вещь
    for n, v, ok in items[:top]:
        t = fmt_item(n, v, ok, fmt)
        if shown and len(" · ".join(shown + [t])) > 75:
            break
        shown.append(t)
    parts = " · ".join(shown)
    return [("mid", head), (tier, tr("дороже всего: {p}").format(p=parts))]
