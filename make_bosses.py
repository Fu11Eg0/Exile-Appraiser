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
    "Expedition": ("Olroth, Origin of the Fall", "Экспедиция", "Expedition"),
    "Breach": ("Xesht, We That Are One", "Разлом: Breachlord Sac", "Breach: Breachlord Sac"),
    "Ritual - King in the Mists": ("The King in the Mists", "Ритуал: An Audience with the King",
                                   "Ritual: An Audience with the King"),
    "Delirium - Simu": ("Simulacrum", "Делириум: Simulacrum", "Delirium: Simulacrum"),
    "Arbiter of Divinity": ("Arbiter of Divinity", "пинакл: Origin Core / Cradle / Spark",
                            "pinnacle: Origin Core / Cradle / Spark"),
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
    "Olroth Lineage Gems": ("Olroth, Origin of the Fall", "Экспедиция", "Expedition"),
    "Xesht Lineage Gems": ("Xesht, We That Are One", "Разлом: Breachlord Sac", "Breach: Breachlord Sac"),
}


def name(ref):
    """«UNIQUE::Prism of Belief // Diamond» → «Prism of Belief»."""
    return ref.split("::", 1)[-1].split(" // ")[0].strip()


def main():
    db = json.loads((SRC / "item-drop.db.json").read_text("utf-8"))
    groups = {}
    for cat in db:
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
    out = {"source": "Exiled Exchange 2 (MIT) — github.com/Kvan7/Exiled-Exchange-2",
           "bosses": sorted(merged.values(), key=lambda b: b["name"])}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(f"{OUT.name}: боссов {len(out['bosses'])}")
    for b in out["bosses"]:
        print(f"  {b['name']}: вход {len(b['entry'])}, добыча {len(b['drops'])}")


if __name__ == "__main__":
    main()
