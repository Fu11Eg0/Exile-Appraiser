"""Собирает lang_ru.json — словарь русский клиент игры → английский — из данных проекта
Exiled Exchange 2 (https://github.com/Kvan7/Exiled-Exchange-2, лицензия MIT, © Alexander Drozdov
и авторы Exiled Exchange 2): названия предметов, тексты модов и строки интерфейса, вытащенные из игры.

Запуск после крупного патча:  python make_lang_ru.py <путь к exiled-exchange-2/renderer/public/data>
"""
import json
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "exiled-exchange-2/renderer/public/data")
OUT = Path(__file__).with_name("lang_ru.json")


def ndjson(p):
    return [json.loads(l) for l in p.read_text("utf-8").splitlines() if l.strip()]


def strings(p):
    """client_strings.js → {ключ: строка} (регулярные выражения пропускаем)."""
    out = {}
    for m in re.finditer(r"^\s*([A-Z0-9_]+):\s*'((?:[^'\\]|\\.)*)'\s*,?\s*$", p.read_text("utf-8"), re.M):
        out[m.group(1)] = m.group(2).replace("\\'", "'")
    return out


FLIP = [("increased", "reduced"), ("more", "less"), ("Increases", "Reduces")]


def flip(en):
    """Мод с обратным знаком: «увеличение» ↔ «уменьшение» → increased ↔ reduced."""
    for a, b in FLIP:
        if re.search(rf"\b{a}\b", en):
            return re.sub(rf"\b{a}\b", b, en, count=1)
        if re.search(rf"\b{b}\b", en):
            return re.sub(rf"\b{b}\b", a, en, count=1)
    return en


def main():
    items = {}
    for e in ndjson(SRC / "ru" / "items.ndjson"):
        if e.get("namespace") in ("ITEM", "UNIQUE") and e.get("name") and e.get("refName"):
            items[e["name"]] = e["refName"]
    stats = {}
    for e in ndjson(SRC / "ru" / "stats.ndjson"):
        ref = e.get("ref", "")
        if not ref:
            continue
        ref_lines = [s.strip() for s in ref.split("\n")]
        for mt in e.get("matchers", []):
            s = mt.get("string", "")
            if not s:
                continue
            en_lines = ref_lines            # «negate» — тот же мод с обратным знаком числа: фраза та же
            ru_lines = [x.strip() for x in s.split("\n")]
            if len(ru_lines) != len(en_lines):
                continue
            for r, n in zip(ru_lines, en_lines):
                if r and n and r.count("#") == n.count("#"):
                    stats.setdefault(r, n)
    ru_cs, en_cs = strings(SRC / "ru" / "client_strings.js"), strings(SRC / "en" / "client_strings.js")
    ui = {ru_cs[k]: en_cs[k] for k in ru_cs if k in en_cs and ru_cs[k].strip() and en_cs[k].strip()}
    data = {"source": "Exiled Exchange 2 (MIT) — github.com/Kvan7/Exiled-Exchange-2",
            "items": items, "stats": stats, "ui": ui}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{OUT.name}: предметов {len(items)}, модов {len(stats)}, строк интерфейса {len(ui)}, "
          f"{OUT.stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main()
