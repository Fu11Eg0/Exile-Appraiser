"""Обмен палитрами: короткий код для Discord и файл .json.

Код:  RITUAL-PALETTE:Неон:FFE14D.00F5A0.00D1FF.FF3D7F  (джекпот.дорого.средне.дёшево)
Чужие файлы и коды строго проверяются: только 4 цвета вида #RRGGBB и короткое имя, больше ничего.
"""
import json
import re
from pathlib import Path

TIERS = ("jackpot", "good", "mid", "trash")
PREFIX = "RITUAL-PALETTE"
FORMAT = "exile-appraiser-palette"
OLD_FORMATS = {"poe2-ritual-pricer-palette"}      # палитры, сохранённые до переименования
_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def clean_name(name) -> str:
    name = re.sub(r"[^\w \-()+.]", "", str(name or ""), flags=re.UNICODE)
    return re.sub(r"\s+", " ", name).strip()[:32]


def _color(v):
    m = _HEX.match(str(v).strip())
    return "#" + m.group(1).upper() if m else None


def _colors(d) -> dict | None:
    if not isinstance(d, dict):
        return None
    out = {t: _color(d.get(t, "")) for t in TIERS}
    return out if all(out.values()) else None


def to_code(name: str, colors: dict) -> str:
    return f"{PREFIX}:{clean_name(name)}:" + ".".join(colors[t].lstrip("#").upper() for t in TIERS)


def from_code(text: str):
    """(имя, цвета) или None. Код можно вставить вместе с лишним текстом вокруг."""
    m = re.search(PREFIX + r":([^:\n]{0,40}):([0-9a-fA-F]{6}(?:\.[0-9a-fA-F]{6}){3})", text or "")
    if not m:
        return None
    colors = _colors(dict(zip(TIERS, m.group(2).split("."))))
    return (clean_name(m.group(1)), colors) if colors else None


def save_file(path, name: str, colors: dict):
    data = {"format": FORMAT, "version": 1, "name": clean_name(name),
            "colors": {t: colors[t].upper() for t in TIERS}}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def load_file(path):
    """(имя, цвета) или None, если это не файл палитры."""
    try:
        p = Path(path)
        if p.stat().st_size > 16 * 1024:
            return None
        data = json.loads(p.read_text("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("format") not in {FORMAT} | OLD_FORMATS:
        return None
    colors = _colors(data.get("colors"))
    if not colors:
        return None
    return clean_name(data.get("name") or Path(path).name.split(".")[0]), colors
