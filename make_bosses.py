"""Собирает bosses.json — что падает с боссов (пинаклы и аномалии с линейными гемами поддержки) —
из данных проекта Exiled Exchange 2 (item-drop.db.json; MIT, github.com/Kvan7/Exiled-Exchange-2).
Шансов выпадения там нет (GGG их не публикует) — только список того, что может выпасть.

Запуск после крупного патча:  python make_bosses.py <путь к exiled-exchange-2/renderer/public/data>
"""
import json
import sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "exiled-exchange-2/renderer/public/data")
OUT = Path(__file__).with_name("bosses.json")

# группа EE2 → (босс, где / как попасть по-русски, то же по-английски)
BOSSES = {
    "Arbiter of Ash": ("Arbiter of Ash", "пинакл: фрагменты Calamity / Crisis", "pinnacle: Calamity / Crisis fragments"),
    "Arbiter of Ash (2)": ("Arbiter of Ash", "пинакл: фрагменты Calamity / Crisis", "pinnacle: Calamity / Crisis fragments"),
    "Trailmaster": ("The Trialmaster", "Испытание хаоса (Ultimatum): Fates", "Trial of Chaos (Ultimatum): Fates"),
    "Abyss kulemak": ("Kulemak", "Бездна: Kulemak's Invitation", "Abyss: Kulemak's Invitation"),
    "Expedition": ("Olroth, Origin of the Fall", "Экспедиция: Obscure Island (Olroth's Saga)",
                   "Expedition: Obscure Island (Olroth's Saga)"),
    "Breach": ("Xesht, We That Are One", "Разлом: Breachlord Sac", "Breach: Breachlord Sac"),
    "Ritual - King in the Mists": ("The King in the Mists", "Ритуал: An Audience with the King",
                                   "Ritual: An Audience with the King"),
    "Delirium - Simu": ("Simulacrum", "Делириум: Simulacrum", "Delirium: Simulacrum"),
    "Arbiter of Divinity": ("Arbiter of Divinity", "пинакл: Origin Core / Cradle / Spark",
                            "pinnacle: Origin Core / Cradle / Spark"),
    "Trials - Zarokh": ("Zarokh, the Temporal", "Испытание Сехем: Djinn Barya → реликвии → ключи Zarokh",
                        "Trial of the Sekhemas: Djinn Barya → relics → Zarokh's keys"),
    "Hall of Reverence Lineage Gems": ("Hall of Reverence", "хранилище линейных гемов в храме Атзири",
                                       "Lineage Gems Vault in Atziri's Temple"),
    "Atziri Lineage Gems": ("Atziri, the Red Queen", "хранилище Атзири в её храме, после победы над ней",
                            "Atziri's Vault in her temple, after defeating her"),
    "Kulemak Lineage Gems": ("Kulemak", "большие сундуки в конце Abyssal Depths или Vessel of Kulemak",
                             "Large Abyssal Troves at the end of Abyssal Depths or Vessel of Kulemak"),
    "Manoki Lineage Gems": ("Manoki, the Chosen", "босс-аномалия на карте The Jade Isles",
                            "Anomaly boss in The Jade Isles"),
    "Zahmir and Zarokh Lineage Gems": ("Zahmir / Zarokh", "аномалия Zahmir (Sacred Reservoir) и Zarokh, the Temporal",
                                       "Anomaly boss Zahmir (Sacred Reservoir) and Zarokh, the Temporal"),
    "Varloch and Avelyne Lineage Gems": ("Varloch / Avelyne", "боссы-аномалии на карте Derelict Mansion",
                                         "Anomaly bosses in Derelict Mansion"),
    "Ytzara Lineage Gems": ("Ytzara / Maztli", "Sealed Vault (Idol of Estazunti)", "Sealed Vault (Idol of Estazunti)"),
    "Olroth Lineage Gems": ("Olroth, Origin of the Fall", "Экспедиция: Obscure Island (Olroth's Saga)",
                            "Expedition: Obscure Island (Olroth's Saga)"),
    "Xesht Lineage Gems": ("Xesht, We That Are One", "Разлом: Breachlord Sac", "Breach: Breachlord Sac"),
}


# Дополнения, которых нет в данных EE2 (линейные гемы новых версий). Источник — poe2db.tw («Dropped by»)
# и сводная таблица дропа линейных гемов 0.5 (aoeah.com). Только подтверждённое.
EXTRA = {
    "Atziri, the Red Queen": ["Atziri's Communion"],
    "Xesht, We That Are One": ["Esh's Prowess", "Tul's Avalanche"],
    "Zarokh, the Temporal": ["Zarokh's Refrain", "Zarokh's Revolt"],
    "Ytzara / Maztli": ["Tacati's Ire"],
}
# Экспедиция (conquestcapped.com, гайд по Olroth): саги вызывают босса в следующем регионе логбука.
# Olroth — гарантированный уник из списка + Shattered Triskelion; у остальных особой добычи почти нет.
EXTRA_ENTRY = {"Olroth, Origin of the Fall": ["Olroth's Saga"]}
EXTRA_DROPS = {"Olroth, Origin of the Fall": ["Olrovasara", "Keeper of the Arc", "Svalinn", "Heroic Tragedy",
                                              "Olroth's Resolve", "Shattered Triskelion"]}
NEW = [
    {"name": "Medved, the Fallen Seer", "where_ru": "Экспедиция: Sprawling Jungle (Medved's Saga)",
     "where_en": "Expedition: Sprawling Jungle (Medved's Saga)", "entry": ["Medved's Saga", "Vorana's Siege"],
     "drops": ["Vorana's Siege"]},
    {"name": "Vorana, Last to Fall", "where_ru": "Экспедиция: Mournful Cliffside (Vorana's Saga)",
     "where_en": "Expedition: Mournful Cliffside (Vorana's Saga)", "entry": ["Vorana's Saga"], "drops": []},
    {"name": "Uhtred, the Stardrinker", "where_ru": "Экспедиция: Secluded Temple (Uhtred's Saga)",
     "where_en": "Expedition: Secluded Temple (Uhtred's Saga)", "entry": ["Uhtred's Saga"],
     "drops": ["Drained Mana Rune"]},
]


def name(ref):
    """«UNIQUE::Prism of Belief // Diamond» → «Prism of Belief»."""
    return ref.split("::", 1)[-1].split(" // ")[0].strip()


def main():
    db = json.loads((SRC / "item-drop.db.json").read_text("utf-8"))
    groups = {}
    for cat in db:
        if cat.get("name") == "Trials":                 # Испытание Сехем: Djinn Barya → реликвии → Zarokh
            gr = groups.setdefault("Trials - Zarokh", {"entry": [], "drops": []})
            for v in cat["values"]:
                entry = [name(q) for q in v.get("query", [])]
                drops = [name(i) for i in v.get("items", [])]
                if entry and entry[0] in ("Inscribed Ultimatum",):
                    continue                            # это вход к Trialmaster, не к Zarokh
                gr["entry"] += entry
                for d in drops:
                    if "Relic" in d or d == "Djinn Barya":
                        gr["entry"].append(d)
                    else:
                        gr["drops"].append(d)
                        if "Reliquary Key" in d:
                            gr["entry"].append(d)
            continue
        if cat.get("name") not in ("Fragments", "Lineage gem groups", "Reliquary Keys"):
            continue
        for v in cat["values"]:
            entry = [name(q) for q in v.get("query", [])]
            drops = [name(i) for i in v.get("items", [])]
            g = v.get("name")
            if cat["name"] == "Lineage gem groups":
                if not g:                               # «Idol of Estazunti» → гемы Ytzara: вход в ту же группу
                    groups.setdefault("Ytzara Lineage Gems", {"entry": [], "drops": []})["entry"] += entry
                    continue
                gr = groups.setdefault(g, {"entry": [], "drops": []})
                gr["drops"] += entry                    # сами гемы — это и есть добыча
                gr["entry"] += entry                    # навёл на гем — видно, откуда он и что ещё там падает
                continue
            if cat["name"] == "Reliquary Keys":
                key = entry[0]
                owner = next((n for n, gr in groups.items() if key in gr["drops"]), None)
                if owner:                               # ключ хранилища → добавляем его уники к боссу
                    groups[owner]["drops"] += drops
                    groups[owner]["entry"].append(key)
                continue
            if not g or g not in BOSSES or not drops:
                continue
            gr = groups.setdefault(g, {"entry": [], "drops": []})
            gr["entry"] += entry
            gr["drops"] += drops
    # одинаковые боссы из разных групп (Kulemak, Olroth, Xesht) — сливаем по имени
    merged = {}
    for g, gr in groups.items():
        if g not in BOSSES:
            continue
        boss, ru, en = BOSSES[g]
        m = merged.setdefault(boss, {"name": boss, "where_ru": ru, "where_en": en, "entry": [], "drops": []})
        for k in ("entry", "drops"):
            for n in gr[k]:
                if n not in m[k]:
                    m[k].append(n)
    for boss, gems in EXTRA.items():
        m = merged[boss]
        for g in gems:
            for k in ("entry", "drops"):
                if g not in m[k]:
                    m[k].append(g)
    for boss, names in EXTRA_ENTRY.items():
        merged[boss]["entry"] += [n for n in names if n not in merged[boss]["entry"]]
    for boss, names in EXTRA_DROPS.items():
        merged[boss]["drops"] += [n for n in names if n not in merged[boss]["drops"]]
    for b in NEW:
        merged.setdefault(b["name"], b)
    out = {"source": "Exiled Exchange 2 (MIT) — github.com/Kvan7/Exiled-Exchange-2; дополнения — poe2db.tw, conquestcapped.com",
           "bosses": sorted(merged.values(), key=lambda b: b["name"])}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(f"{OUT.name}: боссов {len(out['bosses'])}")
    for b in out["bosses"]:
        print(f"  {b['name']}: вход {len(b['entry'])}, добыча {len(b['drops'])}")


if __name__ == "__main__":
    main()
