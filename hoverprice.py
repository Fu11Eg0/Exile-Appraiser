"""Цена по наведению в окне ритуала: предмет не распознался по картинке (или картинка одна на несколько
вещей) — наводишь на него курсор, игра показывает тултип, программа читает с экрана название и ставит цену
на эту клетку. Ничего не нажимаем — только читаем экран."""
import difflib
import re


def letters(s):
    return re.sub(r"[^a-z]+", "", s.lower())


class NameIndex:
    """Название предмета (буквы без пробелов и знаков) → запись цены."""

    def __init__(self, entries):
        self.by = {}
        for e in entries:
            k = letters(e["name"])
            if len(k) >= 4:
                old = self.by.get(k)
                # одинаковые названия (редко) — берём запись с большим числом лотов
                if old is None or (e.get("listings") or 0) > (old.get("listings") or 0):
                    self.by[k] = e
        self.keys = list(self.by)

    def match(self, text):
        k = letters(text)
        if len(k) < 4:
            return None
        if k in self.by:
            return self.by[k]
        if len(k) < 7:                                   # короткие — только точное совпадение
            return None
        m = difflib.get_close_matches(k, self.keys, n=1, cutoff=0.88)
        return self.by[m[0]] if m else None


TOOLTIP_WORDS = ("itemlevel", "requires", "stacksize", "quality", "rightclick", "placeintoanallocated",
                 "canbeusedin", "corrupted", "levelrequirement", "itemclass")


def read(lines, index):
    """Строки OCR тултипа → (запись, число в стопке, это_тултип) — запись None, если название не нашлось.
    Название — самая верхняя строка, совпавшая с базой (у уника ниже идёт базовый тип — его в базе нет)."""
    lines = sorted(lines, key=lambda L: min(w["y"] for w in L["words"]))
    joined = " ".join(L["text"] for L in lines)
    comp = letters(joined)
    is_tip = any(w in comp for w in TOOLTIP_WORDS)
    count = None
    m = re.search(r"stack\s*size\s*[:;]?\s*([\d][\d,.\s]*)\s*/", joined, re.I)
    if m:
        try:
            count = int(re.sub(r"\D", "", m.group(1)))
        except ValueError:
            count = None
    for L in lines:
        e = index.match(L["text"])
        if e:
            return e, count, True
    return None, count, is_tip


def guess_name(lines):
    """Название вещи, которой нет в ценах: верхняя строка тултипа над строкой «Cost … Tribute» / «Requires»."""
    if not lines:
        return None
    lines = sorted(lines, key=lambda L: min(w["y"] for w in L["words"]))
    anchor = next((L for L in lines if re.search(r"tribute|requires|item\s*level", L["text"], re.I)), None)
    if anchor is None:
        return None
    ax0 = min(w["x"] for w in anchor["words"])
    ax1 = max(w["x"] + w["w"] for w in anchor["words"])
    acx, ay = (ax0 + ax1) / 2, min(w["y"] for w in anchor["words"])
    col = [L for L in lines if min(w["y"] for w in L["words"]) < ay
           and abs((min(w["x"] for w in L["words"]) + max(w["x"] + w["w"] for w in L["words"])) / 2 - acx) < 220]
    # строки тултипа идут подряд — берём верхнюю из непрерывного блока над якорем
    top, last = None, ay
    for L in sorted(col, key=lambda L: -min(w["y"] for w in L["words"])):
        y = min(w["y"] for w in L["words"])
        if last - y > 90:
            break
        top, last = L, y
    t = (top or {}).get("text", "").strip()
    return t if 3 <= len(t) <= 40 and re.search(r"[A-Za-zА-Яа-я]{3}", t) else None
