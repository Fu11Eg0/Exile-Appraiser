"""Карты (вейстоуны): навёл курсор на карту в тайнике или инвентаре — рядом плашка с ценой и оценкой
«годится ли для Экспедиции».

Читаем тултип встроенным распознаванием Windows (как у табличек): тир, сводку карты
(Item Rarity, Pack Size, Monster Rarity, Monster Effectiveness, Waystone Drop Chance, Revives) и число модов.

Цена — по лотам с трейда (тот же скрипт, что и для табличек, собирает и карты): сравниваем только с картами
того же тира, у которых каждая из четырёх главных характеристик не слабее твоей (с допуском); цена —
второй по дешевизне такой лот (один заниженный — не рынок), до — середина первых шести.

Экспедиция — по гайду Fubgun (Mobalytics, лига 1.0): лучше всего карты с 8 модами; важнее всего
эффективность монстров (Monster Effectiveness), потом редкость монстров; редкость предметов — «нормально»,
размер групп — «плохо». Т16 не обязателен: Grand Expedition — 81 уровень области.
"""
import re
import statistics

# что собирает скрипт: для каждого тира — дешёвые лоты без условий и с порогами главных характеристик
TIERS = (14, 15, 16)
FLOORS = [({}, 20),
          ({"map_magic_monsters": 15}, 10), ({"map_magic_monsters": 25}, 10), ({"map_magic_monsters": 35}, 10),
          ({"map_rare_monsters": 15}, 10), ({"map_rare_monsters": 25}, 10), ({"map_rare_monsters": 35}, 10),
          ({"map_iir": 40}, 10), ({"map_iir": 70}, 10),
          ({"map_packsize": 15}, 10), ({"map_packsize": 25}, 10),
          ({"map_magic_monsters": 25, "map_rare_monsters": 25}, 10)]
# порядок полей в строке лота (после цены, валюты и тира)
STATS = ("iir", "pack", "mrar", "meff", "drop", "revives")
MAIN = ("meff", "mrar", "iir", "pack")          # по ним сравниваем «не слабее»

# Экспедиция (Fubgun): 8 модов — лучшее; эффективность монстров важнее всего, затем редкость монстров
EXP_MODS = 8
EXP_MEFF = 15          # эффективность монстров «есть и заметная»
EXP_MRAR = 20          # редкость монстров «заметная»


PAIRED = [("criticalhitchance", "criticaldamagebonus"), ("ailmentthreshold", "stunthreshold")]
ELEMENTS = {"fire": "огонь", "cold": "холод", "lightning": "молния", "chaos": "хаос", "physical": "физ."}


# опасные моды карт: (шаблон строки тултипа, ключ). Доп. урон стихией считается отдельно (выше).
DANGER = [
    (r"penetrates\s*(\d+)\s*%", "pen"),                                   # Monster Damage Penetrates X% Elemental Res
    (r"(\d+)\s*%\s*increased\s*critical\s*hit\s*chance", "crit"),          # Monsters have X% increased Critical Hit Chance
    (r"critical\s*damage\s*bonus", "crit"),                                 # (+X% Critical Damage Bonus — тот же мод)
    (r"(\d+)\s*%\s*maximum\s*player\s*resist", "maxres"),                   # -X% maximum Player Resistances
    (r"(\d+)\s*%\s*less\s*recovery\s*rate", "recovery"),                    # Players have X% less Recovery Rate of Life and ES
    (r"cursed\s*with\s*(elemental\s*weakness|enfeeble|temporal\s*chains)", "curse"),
    (r"fire\s*(\d+)\s*additional\s*projectile", "proj"),                     # Monsters fire X additional Projectiles
    (r"(\d+)\s*%\s*increased\s*attack,?\s*cast\s*and\s*movement", "speed"),  # Monsters have X% increased Attack, Cast and Movement Speed
    (r"(\d+)\s*%\s*increased\s*monster\s*damage", "damage"),                # X% increased Monster Damage
]
DANGER_TEXT = {"pen": "пробитие сопр. {v}%", "crit": "крит монстров +{v}%", "maxres": "макс. сопр. −{v}%",
               "recovery": "восстановление −{v}%", "curse": "проклятие {v}", "proj": "+{v} снаряда",
               "speed": "скорость монстров +{v}%", "damage": "урон монстров +{v}%"}


# что можно отключить в «Карты → Опасные моды» (ключ, подпись)
DANGER_KEYS = [("extra_fire", "доп. урон огнём"), ("extra_cold", "доп. урон холодом"),
               ("extra_lightning", "доп. урон молнией"), ("extra_chaos", "доп. урон хаосом"),
               ("extra_physical", "доп. физ. урон"), ("pen", "пробитие сопротивлений"),
               ("crit", "крит монстров"), ("maxres", "минус к макс. сопротивлениям"),
               ("recovery", "меньше восстановления жизни и ES"),
               ("curse", "проклятия на игроке"),
               ("proj", "доп. снаряды"), ("speed", "скорость монстров"), ("damage", "урон монстров")]


def danger_check(info, off=()):
    """Опасная карта → (True, «⚠ ОПАСНО · доп. урон: огонь 19%, хаос 18% · пробитие сопр. 12%»).
    off — ключи модов, которые игрок не считает опасными для своего билда."""
    from i18n import tr
    off = set(off or ())
    parts = []
    ex = [(e, v) for e, v in info.get("extra") or [] if "extra_" + e not in off]
    if ex:
        parts.append(tr("доп. урон: {p}").format(p=", ".join(f"{tr(ELEMENTS.get(e, e))} {v}%" for e, v in ex)))
    for key, v in info.get("danger") or []:
        if key in off:
            continue
        t = tr(DANGER_TEXT[key])
        parts.append(t.format(v=v) if v else t.replace(" +{v}%", "").replace(" −{v}%", "").replace(" {v}%", "")
                     .replace(" {v}", "").replace("+{v} ", ""))
    if not parts:
        return False, ""
    more = len(parts) - 3
    text = tr("⚠ ОПАСНО") + " · " + " · ".join(parts[:3]) + (f" · +{more}" if more > 0 else "")
    return True, text


def queries():
    out = []
    for t in TIERS:
        for mins, n in FLOORS:
            tag = "+".join(f"{k.replace('map_', '')}{v}" for k, v in mins.items()) or "any"
            out.append({"id": f"T{t}|{tag}", "tier": t, "min": mins, "n": n})
    return out


def letters(s):
    return re.sub(r"[^a-z]+", "", s.lower())


_PROPS = [("iir", r"item\s*rarity"), ("pack", r"pack\s*size"), ("mrar", r"monster\s*rarity"),
          ("meff", r"monster\s*effective\w*"), ("drop", r"waystone\s*drop\s*chance"),
          ("revives", r"revives\s*available")]


# Больше этого в сводке карты не бывает; если вышло больше — распознавание прочитало «%» как цифру
# («+44%» → «444», «+16%» → «160», «+89%» → «894»).
_PROP_MAX = {"iir": 250, "pack": 150, "mrar": 200, "meff": 100, "drop": 300, "revives": 10}


def _prop_value(k, digits, has_pct):
    v = int(digits)
    if k in ("iir", "pack", "mrar", "meff", "drop") and not has_pct and len(digits) >= 2 \
            and (len(digits) >= 3 or v > _PROP_MAX[k]):
        v = int(digits[:-1])               # знака «%» нет — значит, он и прочитался последней цифрой
    while v > _PROP_MAX.get(k, 10 ** 6) and v >= 10:
        v //= 10
    return v


def parse(lines):
    """Строки тултипа → {'tier', 'iir', 'pack', 'mrar', 'meff', 'drop', 'revives', 'mods', 'corrupted', 'rarity'}
    или None, если это не карта."""
    joined = " ".join(lines)
    comp = letters(joined)
    if "waystone" not in comp or not ("mapdevice" in comp or "monsterlevel" in comp or "waystonedrop" in comp):
        return None
    if "tablet" in comp:                       # табличка тоже упоминает «Waystones» в модах
        return None
    m = re.search(r"tier\W{0,3}(\d{1,2})", joined, re.I)
    if not m:
        return None
    info = {"tier": int(m.group(1)), "corrupted": "corrupted" in comp}
    for k, rx in _PROPS:
        info[k] = 0
        for L in lines:
            mm = re.search(rx + r"\W{0,4}\+?(\d+)(\s*%)?", L, re.I)
            if mm:
                info[k] = _prop_value(k, mm.group(1), bool(mm.group(2)))
                break
    # моды — синие строки после сводки (последняя строка с «:» — Waystone Drop Chance и т.п.)
    # и до «Can be used in a Map Device» / «Corrupted». Item Level игра без Alt не показывает.
    last_prop = -1
    for k, L in enumerate(lines):
        if ":" in L and any(re.search(rx, L, re.I) for _, rx in _PROPS + [("lvl", r"monster\s*level|item\s*level")]):
            last_prop = k
    mods = []
    for L in lines[last_prop + 1:]:
        ll = letters(L)
        if ll.startswith("corrupted") or "canbeused" in ll or "mapdevice" in ll or "unidentified" in ll:
            break
        if len(ll) >= 10:
            mods.append(L)
    info["mod_lines"] = mods
    # один мод игры иногда пишется двумя строками (Destructive: шанс и урон крита; Unwavering: два порога)
    joined_mods = letters(" ".join(mods))
    n = len(mods) - sum(1 for a, b in PAIRED if a in joined_mods and b in joined_mods)
    info["mods"] = max(0, n)
    # опасные моды (доп. урон стихией, пробитие, крит, −макс. сопротивления…) — какие бы ни были остальные
    info["extra"], info["danger"] = [], []
    for L in mods:
        m = re.search(r"(\d+)\s*%.*?extra\s+(fire|cold|lightning|chaos|physical)", L, re.I)
        if m:
            info["extra"].append((m.group(2).lower(), int(m.group(1))))
            continue
        for rx, key in DANGER:
            m = re.search(rx, L, re.I)
            if m:
                v = next((g for g in m.groups() if g), "") if m.groups() else ""
                if key not in (k for k, _ in info["danger"]):
                    info["danger"].append((key, v))
                break
    info["rarity"] = "rare" if n >= 3 else "magic" if n >= 1 else "normal"
    return info


def _tol(v):
    return v - max(3, 0.1 * v)


def evaluate(info, db, app_dir):
    """→ {'lo', 'hi', 'n', 'from', 'date'} по лотам с трейда или None (данных нет)."""
    import tablet_market as M
    d = M.load(app_dir)
    if not d or not db or not d.get("waystones"):
        return None
    seen, rows = set(), []
    rates = M.trade_rates(d, db)
    for r in d["waystones"].values():
        for row in M.fresh(r.get("rows") or [], d, 11):
            if row[2] != info["tier"]:
                continue
            k = tuple(row)                   # один и тот же лот попадает в несколько поисков
            if k in seen:
                continue
            seen.add(k)
            p = M.to_div(row[0], row[1], db, rates)
            if p:
                rows.append((p, dict(zip(STATS, row[3:9]))))
    if not rows:
        return None
    rows.sort(key=lambda x: x[0])
    need = {k: info[k] for k in MAIN if info.get(k)}
    comp = [x for x in rows if all(x[1][k] >= _tol(v) for k, v in need.items())]
    floor = False
    if not comp:                     # все найденные карты слабее твоей — дешевле самой дорогой из них не продать
        comp, floor = [rows[-1]], True
    comp = M.drop_bait(comp)
    prices = [p for p, _ in comp]
    lo = prices[1] if len(prices) >= 6 else prices[0]
    hi = statistics.median(prices[:6]) if len(prices) >= 3 else lo
    return {"lo": lo, "hi": max(lo, min(hi, lo * 3)), "n": len(comp), "from": floor, "date": d["date"][:10]}


def expedition_check(info):
    """Годится ли для Экспедиции (по Fubgun) → (уровень 2/1/0, текст)."""
    from i18n import tr
    meff, mrar, n = info.get("meff", 0), info.get("mrar", 0), info.get("mods", 0)
    parts = []
    if n >= EXP_MODS:
        parts.append(tr("8 модов"))
    if meff:
        parts.append(tr("эффект +{v}%").format(v=meff))
    if mrar:
        parts.append(tr("редк. монстров +{v}%").format(v=mrar))
    if n >= EXP_MODS and meff >= EXP_MEFF:
        return 2, tr("★ ДЛЯ ЭКСПЕДИЦИИ") + " · " + " · ".join(parts)
    if meff >= EXP_MEFF or mrar >= EXP_MRAR or n >= EXP_MODS:
        return 1, tr("✓ для экспедиции") + " · " + " · ".join(parts)
    return 0, ""


def label(info, ev, fmt):
    """«Карта T15 · эффект +28% · редк. монстров +25%» (цены трейда больше не собираем — только сводка)."""
    from i18n import tr
    head = tr("Карта T{t}").format(t=info["tier"])
    stats = []                                    # по важности для цены: эффективность и редкость монстров
    for k, word in (("meff", tr("эффект +{v}%")), ("mrar", tr("редк. монстров +{v}%")),
                    ("iir", tr("предметы +{v}%")), ("pack", tr("группы +{v}%"))):
        if info.get(k):
            stats.append(word.format(v=info[k]))
    tail = (" · " + " · ".join(stats[:2])) if stats else ""
    if not ev:
        return head + tail
    if ev.get("from"):
        price = tr("от {p}").format(p=fmt(ev["lo"]))
    elif fmt(ev["lo"]) == fmt(ev["hi"]):
        price = fmt(ev["lo"])
    else:
        price = f"{fmt(ev['lo'])}–{fmt(ev['hi'])}"
    return f"{head} · ~{price}{tail} · " + tr("{n} лот.").format(n=ev["n"])


def tier_of(ev):
    import tablets as T
    if not ev:
        return "trash"
    return T.tier_of(ev["lo"], ev["hi"], ev.get("from"))


def read(region_bgr, ocr=None, scale=1.5, db=None):
    """Тултип карты на снимке вокруг курсора → (info, ev, box) или None. box — рамка текста тултипа."""
    import cv2
    import numpy as np
    if ocr is None:
        from expedition import win_ocr_lines as ocr
    g = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY)
    if scale != 1:
        g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    lines = ocr(np.ascontiguousarray(g))
    return read_lines(lines, scale, db)


def read_lines(lines, scale, db):
    info = parse([L["text"] for L in lines])
    if not info:
        return None
    ev = None
    if db is not None:
        try:
            from paths import DATA_DIR
            ev = evaluate(info, db, DATA_DIR)
        except Exception:
            import logging
            logging.getLogger("poe2pricer").exception("Цены карт")
    keep, started = [], False
    lines = sorted((L for L in lines if len(letters(L["text"])) >= 5), key=lambda L: min(w["y"] for w in L["words"]))
    for L in lines:
        t = letters(L["text"])
        if not started and "waystone" in t:
            started = True
        if started:
            keep.append(L)
            if "mapdevice" in t:
                break
    keep = keep or lines
    xs0 = [w["x"] for L in keep for w in L["words"]]
    ys0 = [w["y"] for L in keep for w in L["words"]]
    xs1 = [w["x"] + w["w"] for L in keep for w in L["words"]]
    ys1 = [w["y"] + w["h"] for L in keep for w in L["words"]]
    box = tuple(int(v / scale) for v in (min(xs0), min(ys0), max(xs1), max(ys1)))
    return info, ev, box
