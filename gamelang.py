"""Русский клиент игры: строки подсказок, прочитанные с экрана, переводятся в английские — дальше работает
та же логика, что и для английского клиента (таблички, вейстоуны, цена по наведению, награды экспедиции).

Словарь lang_ru.json собран из данных проекта Exiled Exchange 2 (MIT, github.com/Kvan7/Exiled-Exchange-2):
названия предметов, тексты модов и строки интерфейса — ровно так, как их пишет игра (make_lang_ru.py).
Ничего не скачивается: словарь лежит в программе."""
import configparser
import difflib
import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("poe2pricer")

_LANG = "en"            # язык клиента игры, который сейчас используем: en / ru
_dict = None            # загруженный словарь (лениво)
CYR = re.compile(r"[а-яё]", re.I)
NUM = re.compile(r"[+-]?\d+(?:[.,]\d+)?")


def set_lang(choice):
    """choice: en / ru / auto (по файлу настроек игры)."""
    global _LANG
    _LANG = detect() if choice in (None, "", "auto") else ("ru" if choice == "ru" else "en")
    log.info("Язык клиента игры: %s%s", _LANG, " (определён сам)" if choice in (None, "", "auto") else "")
    return _LANG


def current():
    return _LANG


def detect():
    """Язык клиента — из poe2_production_Config.ini ([LANGUAGE] language=…). Нет строки — английский."""
    homes = [Path(os.environ.get("USERPROFILE") or Path.home())]
    for h in list(homes):
        for docs in (h / "Documents", h / "OneDrive" / "Documents", h / "OneDrive" / "Документы"):
            ini = docs / "My Games" / "Path of Exile 2" / "poe2_production_Config.ini"
            if ini.exists():
                try:
                    cp = configparser.ConfigParser(strict=False, interpolation=None)
                    cp.read_string(ini.read_text("utf-8", "replace").split("\n[{", 1)[0])
                    lang = cp.get("LANGUAGE", "language", fallback="").strip().lower()
                    return "ru" if lang.startswith("ru") else "en"
                except Exception:
                    return "en"
    return "en"


# ---------- словарь ----------
def _norm(s, digits=False):
    s = s.lower().replace("ё", "е")
    s = re.sub(r"\(\s*\d+\s*[-–]\s*\d+\s*\)", "", s)            # «38(30-40)%» → «38%»
    if not digits:
        s = NUM.sub("#", s)
    return re.sub(r"[^a-zа-я#0-9]+", "", s)


def _load():
    global _dict
    if _dict is not None:
        return _dict
    _dict = {"items": {}, "stats": {}, "ui": [], "item_keys": [], "stat_by_len": {}}
    try:
        from paths import RES_DIR
        data = json.loads((Path(RES_DIR) / "lang_ru.json").read_text("utf-8"))
    except Exception as e:
        log.info("Русский словарь не загрузился (%s)", e)
        return _dict
    items = {_norm(k, digits=True): v for k, v in data.get("items", {}).items() if len(_norm(k, True)) >= 3}
    stats = {}
    for ru, en in data.get("stats", {}).items():
        k = _norm(ru.replace("+#", "#"))
        if len(k) >= 6:
            stats.setdefault(k, en)
    ui = sorted(((_norm(k), v) for k, v in data.get("ui", {}).items() if k.strip().endswith(":")),
                key=lambda kv: -len(kv[0]))
    by_len = {}
    for k in stats:
        by_len.setdefault(len(k) // 8, []).append(k)
    _dict = {"items": items, "stats": stats, "ui": ui, "item_keys": list(items), "stat_by_len": by_len,
             "names": sorted(((k, v) for k, v in data.get("items", {}).items() if len(k) >= 6),
                             key=lambda kv: -len(kv[0]))}
    _dict["name_re"] = None
    return _dict


def _fill(en, src):
    """Числа из русской строки — по порядку в «#» английского шаблона."""
    clean = re.sub(r"\(\s*\d+\s*[-–]\s*\d+\s*\)", "", src)
    nums = [n.replace(",", ".") for n in NUM.findall(clean)]
    out, k = [], 0
    for part in re.split(r"(#)", en):
        if part == "#":
            out.append(nums[k].lstrip("+") if k < len(nums) else "#")
            k += 1
        else:
            out.append(part)
    res = "".join(out)
    # «Осталось зарядов - 10» у игры → «# use remaining»: дальше программа ищет «uses remaining»
    return re.sub(r"\buse remaining\b", "uses remaining", res)


def to_en(text):
    """Одна строка подсказки → английская (или как есть, если перевести не вышло)."""
    if not text or not CYR.search(text):
        return text
    d = _load()
    if not d["stats"]:
        return text
    key = _norm(text)
    # 1) свойство с двоеточием: «Редкость предметов: +27%» → «Item Rarity: +27%»
    for k, en in d["ui"]:
        if key.startswith(k):
            rest = text.split(":", 1)[1] if ":" in text else text[len(k):]
            return en + rest.strip()
    # 2) название предмета целиком: «Путевой камень (Ур. 15)», «Волшебная кровь», «Плитка Разлома»
    ik = _norm(text, digits=True)
    if ik in d["items"]:
        return d["items"][ik]
    # 3) мод: «Монстры имеют 13% увеличение эффективности» → «Monsters have 13% increased Effectiveness»
    if key in d["stats"]:
        return _fill(d["stats"][key], text)
    if len(key) >= 12:
        pool = d["stat_by_len"].get(len(key) // 8, []) + d["stat_by_len"].get(len(key) // 8 - 1, []) \
            + d["stat_by_len"].get(len(key) // 8 + 1, [])
        m = difflib.get_close_matches(key, pool, n=1, cutoff=0.86)
        if m:
            return _fill(d["stats"][m[0]], text)
    if len(ik) >= 7:
        m = difflib.get_close_matches(ik, d["item_keys"], n=1, cutoff=0.9)
        if m:
            return d["items"][m[0]]
    # 4) внутри строки есть название предмета: «3x Сфера возвышения», «Заражённая плитка начинания»
    if d["name_re"] is None:
        d["name_re"] = re.compile("|".join(re.escape(k) for k, _ in d["names"]), re.I) if d["names"] else False
        d["name_map"] = {k.lower(): v for k, v in d["names"]}
    if d["name_re"]:
        out = d["name_re"].sub(lambda m: d["name_map"].get(m.group(0).lower(), m.group(0)), text)
        if out != text:
            return out
    return text


def translate_lines(lines):
    """[{'text', 'words'}] из распознавания → те же строки с английским текстом (слова с рамками — как были)."""
    if _LANG != "ru":
        return lines
    out = []
    for L in lines:
        t = to_en(L.get("text", ""))
        out.append(dict(L, text=t) if t != L.get("text") else L)
    return out
