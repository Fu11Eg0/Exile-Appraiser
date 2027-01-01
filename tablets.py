"""Таблички (Precursor Tablets): по тултипу игры узнаём тип таблички и её моды и оцениваем цену
по таблице «тип → ценные сочетания модов». Таблица собрана с трейда (лига Conquerors of Wraeclast,
20.12.2026: самые дешёвые лоты с мгновенным выкупом). Свою можно положить в tablets.json в папке
настроек — она заменит встроенную.

Как работает в игре: курсор замер на предмете → снимаем область вокруг курсора, распознаём текст
тултипа; если это табличка — рядом с тултипом плашка «★ ДЖЕКПОТ ~20 div» / «обычная ~1 vaal».
Ничего не нажимаем за игрока — только смотрим на экран.
"""
import difflib
import json
import re

TYPES = ["Expedition", "Breach", "Delirium", "Ritual", "Abyss", "Temple", "Irradiated", "Overseer"]
# по строке-импликиту, если заголовок не прочитался
IMPLICIT_TYPE = [("kalguuran expedition", "Expedition"), ("otherworldy breach", "Breach"),
                 ("otherworldly breach", "Breach"), ("mirror of delirium", "Delirium"),
                 ("ritual altars", "Ritual"), ("abyss", "Abyss"), ("vaal beacon", "Temple"),
                 ("adds irradiated", "Irradiated"), ("map boss", "Overseer")]

# мод → ключевая фраза в тексте мода (сравниваем по буквам, без цифр и знаков)
MODS = {
    "remnants": "surpassing chance to contain an additional verisium remnant",
    "undertaking": "map has additional random modifier",
    "ancient_fiends": "verisium remnants have chance to add an additional runic modifier",
    "brimming": "increased number of rare monsters",
    "challengers": "monsters have increased effectiveness",
    "champions": "additional rare monsters are spawned from abysses",
    "crystal": "chance to gain an additional crystal from vaal beacons",
    "abounding": "map has increased monster rarity",
    "simulacrum": "increased stack size of simulacrum splinters",
    "collectors": "increased rarity of items found in map",
    "cartographer": "increased quantity of waystones found in map",
    "elevated": "increased experience gain in map",
    "omens": "ritual favours in map have increased chance to be omens",
    "dogma": "rerolling favours at ritual altars in map costs",
    "hoards": "increased quantity of items dropped by map bosses",
    "treasure": "buried strongbox",
    "preservation": "additional boss encased in ice",
    "knowledge": "quantity of expedition logbooks",
    "azmeri": "map contains additional azmeri spirit",
    # 1.0: моды из гайда BawLoch (Maxroll, «Tablet Farming Strategy», 20.12.2026) — ценные на своих табличках
    "reroll": "allow rerolling favours",
    "defer_cost": "deferring favours at ritual altars",
    "sacrifice_tribute": "monsters sacrificed at ritual altars",
    "unstable_rares": "unstable breaches in map spawn",
    "rare_breach_eff": "effectiveness of rare breach monsters",
    "hiveblood": "quantity of hiveblood",
    "wombgifts": "quantity of wombgifts",
    "beacon_unique": "add a vaal beacon unique monster",
    "depths": "lead to an abyssal depths",
    "pit_effect": "effectiveness for each closed pit",
    "fracturing": "spawns increased fracturing mirrors",
    "delirium_boss": "more likely to spawn unique bosses",
    "mirror_shards": "spawns increased mirror shards",
    "rogue_exile": "inhabited by additional rogue exile",
    # 21.12.2026: проверка на 240 настоящих лотах трейда — ещё моды, у которых есть своя цена
    "vaal_relic": "expeditions contain vaal relic",
    "unique_rare_mod": "unique monsters have additional rare modifier",
    "beacon_monsters": "vaal beacons summon additional monsters",
    "boss_rarity": "increased rarity of items dropped by map bosses",
    "boss_waystones": "increased quantity of waystones dropped by map bosses",
    "pack_size": "increased pack size in map",
}
# Моды, которые бывают на табличках, но цену не меняют. Нужны, чтобы похожая строка не засчиталась
# за отслеживаемый мод («Rarity of Items dropped by Map Bosses» ≠ «Quantity of Items dropped by Map Bosses»).
DECOYS = ["increased gold found in map", "empowers the map boss of a map", "map has increased magic monsters",
          "increased chance to contain shrines", "contains additional rare chests", "contains an additional strongbox",
          "increased chance to contain strongboxes", "summoning circle", "increased chance to contain essences",
          "delirium monsters in map have increased pack size", "increased chance to contain azmeri spirits",
          "contains an additional essence", "abysses in map spawn increased monsters",
          "increased pack size for monsters around vaal beacons", "map bosses grant increased experience",
          "monsters from verisium remnants drop increased verisium", "chance for abyssal monsters in map to have abyssal",
          "abyss pits in map are twice as likely", "contains an additional shrine",
          "increased chance to contain rogue exiles", "expedition explosive area of effect",
          "delirium fog in map dissipates", "desecrated currency from abysses", "extra pack of monsters around vaal beacons",
          "increased expedition monster rarity", "surpassing chance to duplicate runic monsters",
          "wombgifts have chance to drop one level higher", "breaches in map have increased pack size",
          "applies increased deliriousness", "revived monsters from ritual altars", "chance to contain vruun",
          "increased number of runic monster markers", "delirium fog in map lasts additional seconds"]
NAMES = {"remnants": "of Remnants", "undertaking": "of Undertaking", "ancient_fiends": "of Ancient Fiends",
         "brimming": "Brimming", "challengers": "Challenger's", "champions": "of Champions",
         "crystal": "Vaal Crystal", "abounding": "Abounding", "simulacrum": "of the Simulacrum",
         "collectors": "Collector's", "cartographer": "of the Cartographer", "elevated": "Elevated",
         "omens": "of Omens", "dogma": "of the Dogma", "hoards": "of Hoards", "treasure": "of Treasure",
         "preservation": "of Preservation", "knowledge": "of Knowledge", "azmeri": "Azmeri Spirit",
         "reroll": "Extra Reroll", "defer_cost": "Cheap Defer", "sacrifice_tribute": "Sacrifice Tribute",
         "unstable_rares": "Unstable Rares", "rare_breach_eff": "Rare Breach", "hiveblood": "Hiveblood",
         "wombgifts": "Wombgifts", "beacon_unique": "Beacon Unique", "depths": "Abyssal Depths",
         "pit_effect": "Pit Effect", "fracturing": "Fracturing Mirrors", "delirium_boss": "Unique Boss",
         "mirror_shards": "Mirror Shards", "rogue_exile": "Rogue Exile", "vaal_relic": "Vaal Relic",
         "unique_rare_mod": "Unique +Rare mod", "beacon_monsters": "Beacon Monsters", "boss_rarity": "Boss Rarity",
         "boss_waystones": "Boss Waystones", "pack_size": "Pack Size"}

# тип → [(нужные моды, цена от, цена до — в divine)]; берётся самое дорогое подходящее сочетание.
# Пустая запись () — цена таблички без ценных модов.
RULES = {
    "Expedition": [(("remnants", "undertaking"), 19, 25), (("remnants", "ancient_fiends"), 5, 7),
                   (("remnants", "brimming"), 0.6, 1.0), (("remnants",), 0.12, 0.3),
                   (("undertaking",), 0.12, 0.16), ((), 0.017, 0.035)],
    "Abyss": [(("undertaking", "challengers"), 1, 3), (("undertaking", "champions"), 0.6, 1.6),
              (("pit_effect", "brimming", "abounding"), 2.0, 2.0), (("depths", "brimming", "abounding"), 1.4, 2.0),
              (("brimming", "abounding"), 0.8, 1.2), (("depths",), 0.2, 0.3), (("pit_effect",), 0.12, 0.16),
              (("champions",), 0.12, 0.16), (("brimming",), 0.15, 0.16), ((), 0.4, 0.4)],
    # рарные 4 мода (Crystal + Waystones + Effectiveness + Rarity): 12 лотов, от 1 div, в основном 2 div;
    # Crystal + Waystones: 253 лота, 16c–32c, дальше 1 div (21.12.2026)
    "Temple": [(("crystal", "cartographer", "challengers", "abounding"), 1.0, 2.0),
               (("crystal", "undertaking"), 1.2, 2.4), (("crystal", "cartographer"), 0.65, 1.3),
               (("crystal", "challengers"), 0.5, 1.2), (("crystal", "abounding"), 0.6, 1.2),
               (("crystal", "beacon_unique"), 0.8, 1.0),
               (("crystal",), 0.4, 0.5), (("undertaking", "abounding"), 0.12, 0.2),
               (("beacon_unique",), 0.04, 0.04), ((), 0.05, 0.05)],
    "Delirium": [(("simulacrum", "undertaking"), 1.3, 2.0), (("collectors", "undertaking"), 1.3, 1.6),
                 (("simulacrum", "fracturing"), 1.0, 1.0), (("mirror_shards",), 0.5, 0.8),
                 (("fracturing",), 0.45, 0.55), (("delirium_boss",), 0.35, 0.4), ((), 0.45, 0.5)],
    "Irradiated": [(("undertaking", "cartographer"), 1.0, 1.5), (("undertaking", "elevated"), 0.8, 1.3),
                   (("undertaking",), 0.8, 1.3), (("rogue_exile",), 0.2, 0.2), ((), 0.17, 0.19)],
    # Azmeri Spirit: ~2000 лотов от 2–3c (отдельные лоты по 1–13 div — запрос продавца, а не рынок)
    "Overseer": [(("undertaking", "challengers"), 0.6, 1.0), (("undertaking", "hoards"), 0.4, 0.6),
                 (("azmeri",), 0.08, 0.12),
                 ((), 0.04, 0.04)],
    # «Ritual Altars allow rerolling Favours additional times» — джекпот-мод ритуальных табличек (21.12.2026)
    "Ritual": [(("reroll", "omens"), 5.0, 8.0), (("reroll",), 1.0, 2.0),
               (("omens", "defer_cost"), 0.4, 0.8), (("omens", "undertaking"), 0.4, 0.5),
               (("omens", "dogma"), 0.2, 0.3), (("omens", "sacrifice_tribute"), 0.2, 0.4), ((), 0.24, 0.25)],
    "Breach": [(("hiveblood", "wombgifts"), 0.4, 0.8), (("undertaking", "challengers"), 0.3, 0.4),
               (("unstable_rares", "rare_breach_eff"), 0.2, 0.25), (("undertaking",), 0.16, 0.2),
               (("unstable_rares", "challengers"), 0.12, 0.12), ((), 0.07, 0.1)],
}
# Общие моды, которые бывают на табличке любого типа и сами по себе стоят ~10–15c (21.12.2026: Delirium
# с Rarity — 7484 лота от 9c, с Waystones — 3676 от 13c). Цену каждого на каждом типе берём с трейда;
# если на табличке их несколько — оцениваем сочетание (см. tablet_market.evaluate).
GENERIC = ["collectors", "cartographer", "brimming", "abounding", "challengers", "elevated", "pack_size"]
for _t, _lst in RULES.items():
    _singles = {c[0] for c, _lo, _hi in _lst if len(c) == 1}
    for _g in GENERIC:
        if _g not in _singles:
            # перед пустой записью «без модов»; на Delirium общие моды ~12c, на остальных 1–3c
            _lst.insert(len(_lst) - 1, ((_g,), 0.45, 0.55) if _t == "Delirium" else ((_g,), 0.04, 0.1))
# свои моды каждого типа — по одному (нужны, чтобы оценивать рарки с сочетаниями, которых нет в таблице)
TYPE_MODS = {"Expedition": ["ancient_fiends", "knowledge", "treasure", "preservation", "vaal_relic"],
             "Breach": ["rare_breach_eff"], "Delirium": ["simulacrum", "undertaking"],
             "Ritual": ["omens", "dogma", "defer_cost", "sacrifice_tribute", "undertaking"],
             "Abyss": ["undertaking"], "Temple": ["undertaking", "unique_rare_mod", "beacon_monsters"],
             "Overseer": ["hoards", "undertaking", "boss_rarity", "boss_waystones"]}
for _t, _ks in TYPE_MODS.items():
    _singles = {c[0] for c, _lo, _hi in RULES[_t] if len(c) == 1}
    for _g in _ks:
        if _g not in _singles:
            RULES[_t].insert(len(RULES[_t]) - 1, ((_g,), 0.04, 0.1))
RULES["Expedition"][0:0] = [(("remnants", "vaal_relic"), 0.5, 1.0)]
RULES["Temple"][0:0] = [(("crystal", "unique_rare_mod"), 0.5, 1.0)]
RULES["Overseer"][0:0] = [(("hoards", "boss_rarity"), 0.04, 0.1)]
RULES["Ritual"][0:0] = [(("defer_cost", "dogma"), 0.45, 0.6), (("dogma", "sacrifice_tribute"), 0.2, 0.4),
                        (("defer_cost", "sacrifice_tribute"), 0.2, 0.4)]
RULES["Delirium"][0:0] = [(("collectors", "cartographer", "brimming"), 0.75, 1.0),
                          (("collectors", "brimming"), 0.6, 0.9), (("collectors", "cartographer"), 0.55, 0.6)]
DATA_DATE = "21.12.2026"
# пороги оценки (в divine) — для цвета плашки
POTENTIAL_MIN = 0.5                  # div: синяя — «основа для крафта», если рарка с её модом стоит от этого
MIN_CHAOS = 10                       # табличка дешевле — «обычная», в меню поиска её не показываем
JACKPOT, GOOD, MID = 1.0, 0.3, 0.1   # div: джекпот от 1 div (середина диапазона)


def _load_rules():
    try:
        from paths import DATA_DIR as APP_DIR
        f = APP_DIR / "tablets.json"
        if f.exists():
            d = json.loads(f.read_text("utf-8"))
            rules = {t: [(tuple(k), float(lo), float(hi)) for k, lo, hi in v] for t, v in d["rules"].items()}
            return rules, d.get("date", "?")
    except Exception:
        pass
    return RULES, DATA_DATE


def letters(s):
    return re.sub(r"[^a-z]+", "", s.lower())


_PHRASES = {k: letters(v) for k, v in MODS.items()}
_DECOYS = [("~" + str(i), letters(v)) for i, v in enumerate(DECOYS)]   # «~…» — не мод, только для сравнения


def _has(line_l, phrase_l):
    if phrase_l in line_l:
        return True
    if len(line_l) < len(phrase_l) * 0.7:
        return False
    m = difflib.SequenceMatcher(None, line_l, phrase_l, autojunk=False)
    return sum(b.size for b in m.get_matching_blocks()) >= 0.88 * len(phrase_l)


def parse(lines):
    """Строки тултипа → {'type', 'mods': [ключи], 'header'} или None, если это не табличка."""
    joined = " ".join(lines).lower()
    # тултип таблички: строка «Can be used in a personal Map Device…» или «Tablet» в заголовке
    comp = letters(joined)
    if not ("personalmapdevice" in comp or ("tablet" in comp and ("remaining" in comp or "addmodifiers" in comp))):
        return None
    ttype = None
    for L in lines:
        m = re.search(r"(expedition|breach|delirium|ritual|abyss|temple|irradiated|overseer|precursor)\s*tab[l1i]et",
                      L.lower())
        if m:
            ttype = m.group(1).title()
            break
    if not ttype:
        for key, t in IMPLICIT_TYPE:
            if key in joined:
                ttype = t
                break
    if ttype == "Precursor":
        ttype = "Irradiated"
    if not ttype:
        return None
    mods, vals = [], {}
    for L in lines:
        ll = letters(L)
        if len(ll) < 12:
            continue
        # каждой строке — один мод, самый похожий («Deferring Favours … costs» и «Rerolling Favours … costs»
        # отличаются одним словом: раньше обе строки засчитывались обоим модам, и сила бралась не та)
        best, best_sc = None, 0.0
        for k, ph in list(_PHRASES.items()) + _DECOYS:
            if k == "challengers" and not ll.startswith("monstershave"):
                continue                       # «Abyssal / Rare Breach Monsters … Effectiveness» — другие моды
            if ph in ll:
                sc = 2.0 + len(ph) / 1000
            elif _has(ll, ph):
                m = difflib.SequenceMatcher(None, ll, ph, autojunk=False)
                sc = sum(b.size for b in m.get_matching_blocks()) / len(ph)
            else:
                continue
            if sc > best_sc:
                best, best_sc = k, sc
        if best and not best.startswith("~") and best not in mods:
            mods.append(best)
            m = re.search(r"\d+(?:\.\d+)?", L)
            if m:                              # сила мода: «10% chance…», «38(30-40)%» → первое число
                vals[best] = float(m.group(0))
    # «challengers» не путаем с «Rare Breach Monsters … Effectiveness»
    if "challengers" in mods and not any(re.search(r"^monsters have", L.strip().lower()) for L in lines):
        mods.remove("challengers")
    # редкость: у рарной 3–4 мода (у магической максимум 2), у магической в названии приставка/суффикс
    n_mods, inside, tline = 0, False, ""
    for L in lines:
        ll = letters(L)
        if "usesremaining" in ll:
            inside = True
            continue
        if "personalmapdevice" in ll or "canbeused" in ll:
            inside = False
        if inside and len(ll) >= 10:
            n_mods += 1
        if not tline and re.search(r"tab[l1i]et", L.lower()) and ttype.lower() in L.lower():
            tline = re.sub(r"[\W\d_]+", "", L.lower())     # с буквами языка клиента: «Breach Tablet претендента»
    rarity = "rare" if n_mods >= 3 else ("magic" if n_mods >= 1 and tline and
                                         tline != letters(ttype) + "tablet" else None)
    return {"type": ttype, "mods": mods, "vals": {k: v for k, v in vals.items() if k in mods}, "rarity": rarity}


_TIER_ORDER = ["trash", "mid", "good", "jackpot"]


def tier_of(lo, hi, floor=False):
    mid = lo if floor else (lo + hi) / 2
    return "jackpot" if mid >= JACKPOT else "good" if mid >= GOOD else "mid" if mid >= MID else "trash"


def evaluate(info, db=None):
    """→ {'tier', 'lo', 'hi', 'combo': [ключи], 'date', …}. Сначала — по лотам с трейда (кнопка
    «Market daily» на GitHub), с учётом силы мода; если их нет — по встроенной таблице."""
    if db is not None:
        try:
            import tablet_market as M
            from paths import DATA_DIR as APP_DIR
            ev = M.evaluate(info, db, APP_DIR)
            if ev:
                if not ev["combo"]:
                    # ни одного ценного мода — это «пустая» табличка: её цена — самый дешёвый рынок, а не
                    # середина шести лотов (там попадаются лоты продавцов «на авось» по 1+ div). Джекпотом
                    # такая не бывает (белая — заготовка под крафт, может стоить «хорошо», но не джекпот).
                    ev["hi"] = ev["lo"]
                    ev["tier"] = min(tier_of(ev["lo"], ev["lo"]), "good", key=_TIER_ORDER.index)
                else:
                    ev["tier"] = tier_of(ev["lo"], ev["hi"], ev["from"])
                cpd = getattr(db, "chaos_per_div", None)
                mid = ev["lo"] if ev.get("from") else (ev["lo"] + ev["hi"]) / 2
                if cpd and mid * cpd < MIN_CHAOS:      # дешевле 10 chaos — не нужна (договорились 01.01.2027)
                    ev["tier"] = "trash"
                # синяя с ценным модом — основа для крафта: регал / экзальт добавят эффективность и редкость
                if info.get("rarity") == "magic":
                    pot = M.craft_potential(info, db, APP_DIR)
                    if pot and pot[0] >= POTENTIAL_MIN and pot[0] > mid * 2:
                        ev["potential"] = pot
                        ev["tier"] = max(ev["tier"], "good", key=_TIER_ORDER.index)
                ev["src"] = "trade"
                return ev
        except Exception:
            import logging
            logging.getLogger("poe2pricer").exception("Цены табличек с трейда")
    rules, date = _load_rules()
    best = None
    for keys, lo, hi in rules.get(info["type"], []):
        if all(k in info["mods"] for k in keys) and (best is None or hi > best[2]):
            best = (keys, lo, hi)
    if best is None:
        return None
    keys, lo, hi = best
    return {"tier": tier_of(lo, hi), "lo": lo, "hi": hi, "combo": list(keys), "date": date}


def label(info, ev, fmt):
    """Текст плашки: «★ ДЖЕКПОТ 19–25 div · of Remnants + of Undertaking»."""
    from i18n import tr
    if ev.get("from"):
        price = tr("от {p}").format(p=fmt(ev["lo"]))
    elif fmt(ev["lo"]) == fmt(ev["hi"]):
        price = fmt(ev["lo"])
    else:
        price = f"{fmt(ev['lo'])}–{fmt(ev['hi'])}"
    word = {"jackpot": tr("★ ДЖЕКПОТ"), "good": tr("хорошая"), "mid": tr("средняя"),
            "trash": tr("обычная")}[ev["tier"]]
    roll = ev.get("roll")
    keys = list(ev["combo"])
    if roll and roll[0] in keys:                       # главный мод — первым
        keys.remove(roll[0])
        keys.insert(0, roll[0])
    parts = [NAMES.get(k, k) + (f" {roll[1]:g}%" if roll and roll[0] == k else "") for k in keys]
    combo = " + ".join(parts) if len(parts) <= 2 else f"{parts[0]} +{len(parts) - 1}"   # плашка не резиновая
    tail = f" · {combo}" if combo else ""
    if not combo and ev.get("rarity"):
        tail = " · " + {"rare": tr("рарная"), "magic": tr("магическая")}[ev["rarity"]]
    pot = ev.get("potential")
    if pot:
        names = " + ".join(NAMES.get(k, k) for k in pot[1][:3])
        tail += " · " + tr("основа: рарка до {p} ({m})").format(p=fmt(pot[0]), m=names)
    if ev.get("approx"):
        tail += " · " + tr("оценка по модам")
    elif ev.get("src") == "trade":
        tail += " · " + tr("{n} лот.").format(n=ev["n"])
    return f"{word} · ~{price}{tail}"


# Irradiated для фарма табличек (гайд BawLoch, Maxroll «Tablet Farming Strategy» 1.0): обязательно
# «30–40% Increased Quantity of Waystones» и «Monsters have 10–15% increased Effectiveness»; желательно
# (по важности) доп. мод карты, больше редких монстров, Monster Rarity 15%+, Item Rarity 8%+.
FARM_SLACK = 5                     # допуск: на 5% (пунктов) ниже порога из гайда — тоже годится
FARM_NEED = [("cartographer", 30 - FARM_SLACK, "Waystones"), ("challengers", 10 - FARM_SLACK, "Effect")]
FARM_NICE = [("undertaking", 0, "+мод карты"), ("brimming", 0, "Rare"),
             ("abounding", 15 - FARM_SLACK, "Monster Rarity"), ("collectors", 8 - FARM_SLACK, "Item Rarity")]
# поиск в тайнике игры (Ctrl+F): подсветит таблички с обоими обязательными модами
# (значения могут быть выше базовых из-за «Partial Translations» Jado — поэтому «от», а не диапазон)
FARM_SEARCH = '"(2[5-9]|[3-9].)% increased quantity of way" "monsters have ([5-9]|[1-9].)% inc"'


def farm_check(info):
    """Только для Irradiated: годится ли для фарма табличек → (ok, текст) или None."""
    if info.get("type") != "Irradiated":
        return None
    from i18n import tr
    vals = info.get("vals") or {}

    def has(k, need):
        return k in info["mods"] and (vals.get(k) is None or vals[k] >= need)
    miss = [name for k, need, name in FARM_NEED if not has(k, need)]
    if miss:
        weak = [f"{name} {vals[k]:g}%" for k, need, name in FARM_NEED if k in info["mods"] and not has(k, need)]
        why = tr("слабый ролл: ") + ", ".join(weak) if weak and len(weak) == len(miss) else \
            tr("нет: ") + ", ".join(miss)
        return False, tr("для фарма не подходит") + " · " + why
    got = [f"{name} {vals[k]:g}%" if k in vals else name for k, _n, name in FARM_NEED]
    extra = [tr(name) for k, need, name in FARM_NICE if has(k, need)]
    # плашка не резиновая: доп. моды — числом (+2 = ещё два полезных мода)
    tail = f" · +{len(extra)}" if extra else ""
    return True, tr("✓ ДЛЯ ФАРМА") + " · " + " · ".join(got) + tail


# Irradiated для Экспедиции (гайд Fubgun, Mobalytics 1.0): «Map has 1 additional random modifier» плюс
# эффективность монстров, редкость монстров или больше редких монстров. Дешёвый вариант — 2 из 3 последних.
EXP_EXTRA = [("challengers", "Effect"), ("abounding", "Monster Rarity"), ("brimming", "Rare")]
EXP_SEARCH = '"additional random mod" "monsters have [0-9]+% inc|monster rarity|of rare monsters"'


def farm_exp_check(info):
    """Irradiated для фарма Экспедиции (Fubgun) → (ok, текст) или None."""
    if info.get("type") != "Irradiated":
        return None
    from i18n import tr
    vals = info.get("vals") or {}
    got = [f"{name} {vals[k]:g}%" if k in vals else name for k, name in EXP_EXTRA if k in info["mods"]]
    if "undertaking" in info["mods"] and got:
        return True, tr("✓ ДЛЯ ЭКСПЕДИЦИИ") + " · " + tr("+мод карты") + " · " + " · ".join(got[:2])
    if len(got) >= 2:
        return True, tr("✓ для экспедиции (дешёвый вариант)") + " · " + " · ".join(got[:2])
    return False, tr("для экспедиции не подходит")


def tooltip_lines(img_bgr, mon_h):
    """Быстрая проверка перед распознаванием текста (миллисекунды вместо десятых долей секунды):
    сколько строк текста с общим центром на тёмном фоне — так выглядит подсказка предмета в игре.
    У подсказок табличек и карт их 8 и больше; в открытом мире — обычно 0–4."""
    import cv2
    import numpy as np
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    f = 2
    s = cv2.resize(g, (max(1, g.shape[1] // f), max(1, g.shape[0] // f)), interpolation=cv2.INTER_AREA)
    bg = cv2.medianBlur(s, 5)
    bright = ((s.astype(np.int16) - bg) > 45) & (bg < 50)       # светлый штрих на тёмном фоне — текст
    lh = max(4, int(0.018 * mon_h / f))                          # высота строки (~19 px при 1080p)
    min_w, tol = 0.06 * mon_h / f, 0.015 * mon_h / f
    rows = []
    for y in range(0, s.shape[0] - lh, max(1, lh // 2)):
        cols = np.where(bright[y:y + lh].any(0))[0]
        if len(cols) < 0.05 * mon_h / f:
            continue
        for sg in np.split(cols, np.where(np.diff(cols) > 2 * lh)[0] + 1):
            w = sg[-1] - sg[0]
            if w >= min_w and len(sg) / (w + 1) > 0.25:
                rows.append((y, (sg[0] + sg[-1]) / 2))
    best = 0
    for _, c in rows:
        best = max(best, len({y for y, c2 in rows if abs(c2 - c) <= tol}))
    return best


TOOLTIP_MIN_LINES = 4     # меньше — подсказки рядом нет, распознавание не запускаем


def read(region_bgr, ocr=None, scale=1.5, db=None):
    """Тултип таблички на снимке области вокруг курсора → (info, ev, box) или None.
    box — рамка текста тултипа (x0, y0, x1, y1) в координатах снимка."""
    import cv2
    import numpy as np
    if ocr is None:
        from expedition import win_ocr_lines as ocr
    g = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY)
    if scale != 1:
        g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    lines = ocr(np.ascontiguousarray(g))
    info = parse([L["text"] for L in lines])
    if not info:
        return None
    ev = evaluate(info, db)
    if not ev:
        return None
    # рамка тултипа: строки от заголовка («… Tablet») до «… to a Map.» — по словам этих строк
    keep = []
    started = False
    lines = sorted((L for L in lines if len(letters(L["text"])) >= 6), key=lambda L: min(w["y"] for w in L["words"]))
    for L in lines:
        t = letters(L["text"])
        if not started and ("tablet" in t or "adds" in t):
            started = True
        if started:
            keep.append(L)
            if "addmodifiers" in t or "modifierstoamap" in t or "personalmap" in t or "mapdevice" in t:
                break
    keep = keep or lines
    xs0 = [w["x"] for L in keep for w in L["words"]]
    ys0 = [w["y"] for L in keep for w in L["words"]]
    xs1 = [w["x"] + w["w"] for L in keep for w in L["words"]]
    ys1 = [w["y"] + w["h"] for L in keep for w in L["words"]]
    box = tuple(int(v / scale) for v in (min(xs0), min(ys0), max(xs1), max(ys1)))
    return info, ev, box
