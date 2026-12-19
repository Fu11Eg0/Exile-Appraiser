"""Прайсчек Экспедиции (Runes of Aldur): окно «Runeshape Combinations» у Verisium Remnant.

Каждый рецепт — строка с рунами слева и наградой текстом справа: «1x The Greatwolf's Rune of Claws»,
«3x Exalted Orb», «Unique Sword», «Skill Level 20: Rain of Blades». Окно находим по заголовку,
текст читаем встроенным распознаванием Windows (как числа в стопках) и ищем название в ценах poe.ninja.

К строке может прилипнуть мусор от рунических значков слева, поэтому название ищем «с хвоста»:
берём последние слова строки и подбираем самое похожее название из базы.
"""
import difflib
import logging
import re
import sys

import cv2
import numpy as np

log = logging.getLogger("expedition")

ANCHOR = "anchor_runeshape.png"     # заголовок «Runeshape Combinations», снят на экране высотой ~1080
REF_H = 1080
FOUND_MIN = 0.6                     # на окнах рецептов 0.71–0.87, на других окнах и в мире не выше ~0.43

_tpl = None


def _anchor():
    global _tpl
    if _tpl is None:
        from paths import RES_DIR
        img = cv2.imread(str(RES_DIR / ANCHOR))
        _tpl = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img is not None else False
    return _tpl if _tpl is not False else None


def find_panel(screen_bgr):
    """Где окно рецептов: {'hx','hy','s'} — левый верх заголовка на экране и масштаб, или None."""
    tpl = _anchor()
    if tpl is None:
        return None
    H, W = screen_bgr.shape[:2]
    # окно открывается слева: ищем в левой половине верхней части экрана, на уменьшенной копии
    area = screen_bgr[:int(H * 0.45), :int(W * 0.5)]
    f = 0.5
    gray = cv2.cvtColor(cv2.resize(area, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    s0 = H / REF_H
    best = (0.0, None, None)
    for k in (0.9, 0.95, 1.0, 1.05, 1.1):
        s = s0 * k
        t = cv2.resize(tpl, None, fx=s * f, fy=s * f, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= gray.shape[0] or t.shape[1] >= gray.shape[1] or t.shape[0] < 6:
            continue
        _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED))
        if v > best[0]:
            best = (v, loc, s)
    if best[0] < FOUND_MIN:
        return None
    return {"hx": best[1][0] / f, "hy": best[1][1] / f, "s": best[2], "score": best[0]}


def list_rect(panel, screen_shape):
    """Область списка рецептов на экране (x, y, w, h) и правый край текста (там кончаются награды)."""
    s = panel["s"]
    H, W = screen_shape[:2]
    x = int(max(0, panel["hx"] - 160 * s))
    y = int(max(0, panel["hy"] + 28 * s))
    w = int(min(W - x, 505 * s))
    h = int(min(H - y, 600 * s))
    return x, y, w, h


# ---------- распознавание текста ----------
_engine = None
_engine_failed = False


def _win_engine():
    """Распознавание Windows. Награды написаны по-английски — сначала пробуем английский движок."""
    global _engine, _engine_failed
    if _engine is not None or _engine_failed:
        return _engine
    if sys.platform != "win32":
        _engine_failed = True
        return None
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        _engine = OcrEngine.try_create_from_language(Language("en-US")) \
            or OcrEngine.try_create_from_user_profile_languages()
    except Exception as e:
        log.info("Распознавание текста Windows недоступно (%s)", e)
        _engine = None
    _engine_failed = _engine is None
    return _engine


def win_ocr_lines(gray):
    """Строки текста с рамками слов: [{'text', 'words': [{'text','x','y','w','h'}]}] (координаты картинки)."""
    import asyncio
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    engine = _win_engine()
    if engine is None:
        return []
    bgra = np.ascontiguousarray(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGRA))
    h, w = bgra.shape[:2]
    try:
        bmp = SoftwareBitmap.create_copy_from_buffer(bgra.tobytes(), BitmapPixelFormat.BGRA8, w, h,
                                                     BitmapAlphaMode.PREMULTIPLIED)
    except TypeError:
        from winrt.windows.storage.streams import DataWriter
        dw = DataWriter()
        dw.write_bytes(bgra.tobytes())
        bmp = SoftwareBitmap.create_copy_from_buffer(dw.detach_buffer(), BitmapPixelFormat.BGRA8, w, h,
                                                     BitmapAlphaMode.PREMULTIPLIED)

    async def run():
        return await engine.recognize_async(bmp)

    res = asyncio.run(run())
    out = []
    for line in res.lines:
        words = []
        for wd in line.words:
            r = wd.bounding_rect
            words.append({"text": wd.text, "x": r.x, "y": r.y, "w": r.width, "h": r.height})
        if words:
            out.append({"text": line.text, "words": words})
    return out


def available():
    try:
        return _win_engine() is not None
    except Exception:
        return False


def prepare(region_bgr):
    """Тёмный текст на пергаменте → крупная серая картинка, удобная для распознавания."""
    g = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY)
    k = 2.0 if region_bgr.shape[0] < 900 else 1.4
    g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
    return g, k


# ---------- разбор строк ----------
def norm(s):
    s = s.replace("’", "'").replace("`", "'").replace("‘", "'").lower()
    s = re.sub(r"[^a-z0-9' :]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class Index:
    """Названия из цен poe.ninja для быстрого нечёткого поиска."""

    def __init__(self, entries):
        self.by_name = {}
        for e in entries:
            n = norm(e.get("name", ""))
            if n and (n not in self.by_name or (e.get("value") or 0) > (self.by_name[n].get("value") or 0)):
                self.by_name[n] = e
        self.names = list(self.by_name)

    def lookup(self, text, cutoff=0.86):
        m = difflib.get_close_matches(text, self.names, n=1, cutoff=cutoff)
        return (self.by_name[m[0]], difflib.SequenceMatcher(None, text, m[0]).ratio()) if m else (None, 0.0)


COUNT_RE = re.compile(r"(\d{1,3})\s*[x×х]\s+(.+)$", re.I)
GENERIC_RE = re.compile(r"\b(?:u?n[il1]q?u?e|un[il1]gue)\s+[a-z ]+$", re.I)
GEM_RE = re.compile(r"(skill level\s*\d+|support)\s*:\s*(.+)$", re.I)
GEM_HINT_RE = re.compile(r"\b(sk[il1]{2,3}|level|support|uncut)\b", re.I)   # «Uncut Spirit Gem» — уровень не указан


def parse_line(text, index):
    """Строка награды → {'kind': 'item'|'generic'|'gem'|'unknown', 'name', 'count', 'entry'}."""
    t = norm(text)
    if not t:
        return None
    words = t.split()
    # «Nx Название» — ищем количество ближе к концу строки (слева может быть мусор от значков)
    m = None
    for i in range(len(words) - 1, -1, -1):
        mm = COUNT_RE.match(" ".join(words[i:]))
        if mm:
            m = mm
            break
    if m:
        count, rest = int(m.group(1)), m.group(2)
        entry, score = _tail_lookup(rest, index)
        return {"kind": "item" if entry else "unknown", "name": entry["name"] if entry else rest.title(),
                "count": count, "entry": entry, "score": score}
    if re.search(r"\buncut\b", t) and not COUNT_RE.search(t):
        return {"kind": "gem", "name": t.title(), "count": 1, "entry": None, "score": 1.0}
    g = GEM_RE.search(t)
    if g:
        return {"kind": "gem", "name": g.group(2).title(), "count": 1, "entry": None, "score": 1.0}
    if GEM_HINT_RE.search(t):                       # «Skill Level 20: …» с ошибками распознавания
        return {"kind": "gem", "name": t.split(":")[-1].strip().title(), "count": 1, "entry": None, "score": 0.5}
    if GENERIC_RE.search(t):
        return {"kind": "generic", "name": GENERIC_RE.search(t).group(0).title(), "count": 1, "entry": None,
                "score": 1.0}
    entry, score = _tail_lookup(t, index)
    if entry:
        return {"kind": "item", "name": entry["name"], "count": 1, "entry": entry, "score": score}
    return None                                  # непонятная строка без «Nx» — не награда (обрывки, чат)


def _tail_lookup(text, index):
    """Самое похожее название среди «хвостов» строки (последние 1…8 слов)."""
    words = text.split()
    best = (None, 0.0)
    for k in range(1, min(8, len(words)) + 1):
        cand = " ".join(words[-k:])
        if len(cand) < 4:
            continue
        e, sc = index.lookup(cand)
        if e and sc >= best[1] - 0.02:          # при равной похожести — более длинное название
            best = (e, max(sc, best[1]))        # («Lesser Adept Rune», а не «Adept Rune»)
    return best


def text_bands(screen_bgr, panel, rect):
    """Строки текста в колонке наград: [(y0, y1)] на экране. Буквы — тёмные «рваные» полосы на
    пергаменте; разделители рецептов тоже тёмные, но сплошные — их отбрасываем."""
    s = panel["s"]
    x, y, w, h = rect
    c0, c1 = int(panel["hx"] + 150 * s), int(panel["hx"] + 340 * s)
    g = cv2.cvtColor(screen_bgr[y:y + h, c0:c1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    if g.size == 0:
        return []
    paper = np.percentile(g, 75)
    dark = g < paper - 55
    frac = np.convolve(dark.mean(1), np.ones(3) / 3, mode="same")
    on = (frac > 0.03) & (frac < 0.55)
    bands, start = [], None
    for i, v in enumerate(np.append(on, False)):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if bands and start - bands[-1][1] <= 3:          # разрыв внутри строки
                bands[-1] = (bands[-1][0], i)
            else:
                bands.append((start, i))
            start = None
    out = []
    for a, b in bands:
        if 7 * s <= b - a <= 30 * s:
            out.append((y + a, y + b))
    return out


def read_rewards(screen_bgr, panel, index, ocr=None):
    """Награды в окне: [{'name','count','entry','kind','y','h','x1'}] — координаты строки на экране."""
    x, y, w, h = list_rect(panel, screen_bgr.shape)
    region = screen_bgr[y:y + h, x:x + w]
    if region.size == 0:
        return []
    gray, k = prepare(region)
    reader = ocr or win_ocr_lines
    lines = [(L, 0) for L in reader(gray)]
    # второй проход — только правая колонка, где награды: значки рун слева сбивают распознавание,
    # и без них строки читаются надёжнее (дубли ниже склеиваются)
    cx0 = int(max(0, (panel["hx"] + 40 * panel["s"] - x) * k))
    lines += [(L, cx0) for L in reader(np.ascontiguousarray(gray[:, cx0:]))]
    # третий проход — каждая строка текста отдельно (так читается надёжнее всего)
    for y0, y1 in text_bands(screen_bgr, panel, (x, y, w, h)):
        a, b = int(max(0, (y0 - y - 5) * k)), int(min(gray.shape[0], (y1 - y + 5) * k))
        strip = np.ascontiguousarray(gray[a:b, cx0:])
        if strip.shape[0] >= 10:
            lines += [({"text": L["text"], "words": [{**wd, "y": wd["y"] + a} for wd in L["words"]]}, cx0)
                      for L in reader(strip)]
    out = []
    for L, dx in lines:
        L = {"text": L["text"], "words": [{**wd, "x": wd["x"] + dx} for wd in L["words"]]}
        ws = L["words"]
        # награда прижата к правому краю строки: берём слова правее середины, если строка длинная
        r = parse_line(L["text"], index)
        if not r:
            continue
        x1 = max(wd["x"] + wd["w"] for wd in ws) / k + x
        y0 = min(wd["y"] for wd in ws) / k + y
        y1 = max(wd["y"] + wd["h"] for wd in ws) / k + y
        # награды выровнены по правому краю колонки (~337 px от заголовка); чат и обрывки — нет
        right = panel["hx"] + 337 * panel["s"]
        if abs(x1 - right) > 22 * panel["s"]:
            continue
        r.update(y=(y0 + y1) / 2, h=y1 - y0, x1=x1)
        out.append(r)
    out.sort(key=lambda r: r["y"])
    # одна строка награды могла распасться на две — склеиваем близкие по высоте
    merged = []
    for r in out:
        if merged and abs(r["y"] - merged[-1]["y"]) < 20 * panel["s"]:   # строки рецептов не ближе ~47 px
            m = merged[-1]
            rank = lambda q: (q["kind"] == "item", q["kind"] in ("gem", "generic"), q.get("score", 0), q["count"])
            if rank(r) > rank(m):
                merged[-1] = r
            continue
        merged.append(r)
    return merged
