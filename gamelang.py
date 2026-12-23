"""Клиент игры не на английском: строки подсказок, прочитанные с экрана, переводятся в английские — дальше
работает та же логика, что и для английского клиента (таблички, вейстоуны, цена по наведению, экспедиция).

Словари lang_<код>.json собраны из данных проекта Exiled Exchange 2 (MIT, github.com/Kvan7/Exiled-Exchange-2):
названия предметов, тексты модов и строки интерфейса — ровно так, как их пишет игра (make_lang.py).
Ничего не скачивается: словари лежат в программе."""
import configparser
import difflib
import json
import logging
import os
import re
import unicodedata
from pathlib import Path

log = logging.getLogger("poe2pricer")

# код → (название для меню, язык распознавания текста Windows, латиница?)
LANGS = {
    "en": ("English", "en-US", True),
    "ru": ("Русский", "ru-RU", False),
    "de": ("Deutsch", "de-DE", True),
    "fr": ("Français", "fr-FR", True),
    "es": ("Español", "es-ES", True),
    "pt": ("Português", "pt-BR", True),
    "ja": ("日本語", "ja-JP", False),
    "ko": ("한국어", "ko-KR", False),
    "zh": ("繁體中文", "zh-Hant-TW", False),
    "th": ("ไทย", "th-TH", False),
}

_LANG = "en"            # язык клиента игры, который сейчас используем
_dicts = {}             # загруженные словари (лениво, по языку)
NUM = re.compile(r"[+-]?\d+(?:[.,]\d+)?")
RANGE = re.compile(r"\(\s*\d+(?:[.,]\d+)?\s*[-–—~]\s*\d+(?:[.,]\d+)?\s*\)")
COLONS = (":", "：")


def norm_code(v):
    """Значение языка из настроек игры / журнала / EE2 → наш код (или None)."""
    v = (v or "").strip().lower().replace("_", "-")
    if not v:
        return None
    if v.startswith(("zh", "cmn", "tw")):
        return "zh"
    if v.startswith("pt") or v.startswith("br"):
        return "pt"
    return v[:2] if v[:2] in LANGS else None


def set_lang(choice, hint=None):
    """choice: код языка или auto (журнал игры → файл настроек игры → английский). hint — код из журнала."""
    global _LANG
    auto = choice in (None, "", "auto")
    _LANG = (hint or detect()) if auto else (choice if choice in LANGS else "en")
    log.info("Язык клиента игры: %s%s", _LANG, " (определён сам)" if auto else "")
    return _LANG


def current():
    return _LANG


def ocr_tag(lang=None):
    return LANGS.get(lang or _LANG, LANGS["en"])[1]


def _config_ini():
    homes = [Path(os.environ.get("USERPROFILE") or Path.home())]
    for h in homes:
        for docs in (h / "Documents", h / "OneDrive" / "Documents", h / "OneDrive" / "Документы"):
            ini = docs / "My Games" / "Path of Exile 2" / "poe2_production_Config.ini"
            if ini.exists():
                return ini
    return None


def detect():
    """Язык клиента: сначала журнал игры (Client.txt), потом файл настроек ([LANGUAGE] language=…)."""
    try:
        import gamelog
        code = gamelog.detect_lang()
        if code:
            return code
    except Exception:
        pass
    ini = _config_ini()
    if ini:
        try:
            cp = configparser.ConfigParser(strict=False, interpolation=None)
            cp.read_string(ini.read_text("utf-8", "replace").split("\n[{", 1)[0])
            return norm_code(cp.get("LANGUAGE", "language", fallback="")) or "en"
        except Exception:
            pass
    return "en"


# ---------- словарь ----------
def _strip_marks(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _norm(s, digits=False, lang=None):
    lang = lang or _LANG
    s = s.casefold().replace("ё", "е")
    if LANGS.get(lang, LANGS["en"])[2]:
        s = _strip_marks(s)                      # распознавание часто теряет é, ä, ç
    s = RANGE.sub("", s)                         # «38(30-40)%» → «38%»
    if not digits:
        s = NUM.sub("#", s)
    return re.sub(r"[^\w#]+|_", "", s)


def _load(lang=None):
    lang = lang or _LANG
    if lang in _dicts:
        return _dicts[lang]
    empty = {"items": {}, "stats": {}, "ui": [], "item_keys": [], "stat_by_len": {}, "names": [], "name_re": False}
    _dicts[lang] = empty
    if lang == "en":
        return empty
    try:
        from paths import RES_DIR
        data = json.loads((Path(RES_DIR) / f"lang_{lang}.json").read_text("utf-8"))
    except Exception as e:
        log.info("Словарь для языка %s не загрузился (%s)", lang, e)
        return empty
    items = {}
    for k, v in list(data.get("items", {}).items()) + list(data.get("gems", {}).items()):
        nk = _norm(k, True, lang)
        if len(nk) >= 2 and k != v:
            items.setdefault(nk, v)
    stats = {}
    for src, en in data.get("stats", {}).items():
        k = _norm(src.replace("+#", "#"), lang=lang)
        if len(k) >= 4:
            stats.setdefault(k, en)
    ui = sorted(((_norm(k, lang=lang), v) for k, v in data.get("ui", {}).items()
                 if k.strip().endswith(COLONS) and _norm(k, lang=lang)), key=lambda kv: -len(kv[0]))
    by_len = {}
    for k in stats:
        by_len.setdefault(len(k) // 8, []).append(k)
    latin = LANGS.get(lang, LANGS["en"])[2]
    names = sorted(((k, v) for k, v in data.get("items", {}).items() if k != v and len(k) >= (6 if latin else 3)),
                   key=lambda kv: -len(kv[0]))
    d = {"items": items, "stats": stats, "ui": ui, "item_keys": list(items), "stat_by_len": by_len,
         "names": names, "name_re": None, "latin": latin}
    _dicts[lang] = d
    return d


def _fill(en, src):
    """Числа из строки на языке клиента — по порядку в «#» английского шаблона."""
    nums = [n.replace(",", ".") for n in NUM.findall(RANGE.sub("", src))]
    out, k = [], 0
    for part in re.split(r"(#)", en):
        if part == "#":
            out.append(nums[k].lstrip("+") if k < len(nums) else "#")
            k += 1
        else:
            out.append(part)
    # «# use remaining» у игры → дальше программа ищет «uses remaining»
    return re.sub(r"\buse remaining\b", "uses remaining", "".join(out))


def _split_colon(text):
    for c in COLONS:
        if c in text:
            return text.split(c, 1)[1]
    return None


def to_en(text, lang=None):
    """Одна строка подсказки → английская (или как есть, если перевести не вышло)."""
    lang = lang or _LANG
    if not text or lang == "en":
        return text
    d = _load(lang)
    if not d["stats"]:
        return text
    key = _norm(text, lang=lang)
    if not key:
        return text
    # 1) свойство с двоеточием: «Редкость предметов: +27%» → «Item Rarity: +27%»
    for k, en in d["ui"]:
        if key.startswith(k):
            rest = _split_colon(text)
            return en + (rest if rest is not None else text[len(k):]).strip()
    # 2) название предмета целиком: «Путевой камень (Ур. 15)», «Плитка Разлома»
    ik = _norm(text, digits=True, lang=lang)
    if ik in d["items"]:
        return d["items"][ik]
    # 3) мод: «Монстры имеют 13% увеличение эффективности» → «Monsters have 13% increased Effectiveness»
    if key in d["stats"]:
        return _fill(d["stats"][key], text)
    if len(key) >= (12 if d["latin"] or lang == "ru" else 5):
        b = len(key) // 8
        pool = d["stat_by_len"].get(b, []) + d["stat_by_len"].get(b - 1, []) + d["stat_by_len"].get(b + 1, [])
        m = difflib.get_close_matches(key, pool, n=1, cutoff=0.86)
        if m:
            return _fill(d["stats"][m[0]], text)
    if len(ik) >= (7 if d["latin"] or lang == "ru" else 3):
        m = difflib.get_close_matches(ik, d["item_keys"], n=1, cutoff=0.9)
        if m:
            return d["items"][m[0]]
    # 4) внутри строки есть название предмета: «3x Сфера возвышения»
    if d["name_re"] is None:
        if d["names"]:
            alt = "|".join(re.escape(k) for k, _ in d["names"])
            d["name_re"] = re.compile(rf"(?<!\w)(?:{alt})(?!\w)" if d["latin"] or lang == "ru" else alt, re.I)
            d["name_map"] = {k.casefold(): v for k, v in d["names"]}
        else:
            d["name_re"] = False
    if d["name_re"]:
        out = d["name_re"].sub(lambda m: d["name_map"].get(m.group(0).casefold(), m.group(0)), text)
        if out != text:
            return out
    return text


def translate_lines(lines):
    """[{'text', 'words'}] из распознавания → те же строки с английским текстом (слова с рамками — как были)."""
    if _LANG == "en":
        return lines
    out = []
    for L in lines:
        t = to_en(L.get("text", ""))
        out.append(dict(L, text=t) if t != L.get("text") else L)
    return out
