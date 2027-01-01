"""Цены табличек и карт с трейда — подробно: по каждому ценному сочетанию модов берём самые дешёвые лоты
с мгновенным выкупом и запоминаем у каждого цену и силу модов.

Собирает их раз в сутки сборщик на GitHub (market_collect.py, Actions → Market daily) — программа сама
скачивает готовый market.json из ветки data репозитория (fetch_daily). Ни браузера, ни консоли.

Оценка таблички (evaluate):
  • выбираем самое дорогое сочетание, все моды которого есть на табличке;
  • сравниваем только с лотами, у которых главный мод не слабее твоего (10% Crystal не сравниваем с 6%);
  • цена — «нижняя граница рынка»: второй по дешевизне лот (один заниженный лот — не рынок), до —
    середина первых шести;
  • если все дешёвые лоты слабее твоей таблички — пишем «от …»: дешевле точно не продать.
"""
import json
import logging
import re
import statistics
import time
from pathlib import Path

log = logging.getLogger("poe2pricer")

TRADE_TYPE = {t: f"{t} Tablet" for t in
              ("Expedition", "Breach", "Delirium", "Ritual", "Abyss", "Temple", "Irradiated", "Overseer")}

# мод таблички → id характеристики на трейде (pathofexile.com/api/trade2/data/stats, 21.12.2026)
STAT_IDS = {
    "remnants": "explicit.stat_3653794255", "undertaking": "explicit.stat_588512487",
    "ancient_fiends": "explicit.stat_3871299443", "brimming": "explicit.stat_3793155082",
    "challengers": "explicit.stat_2065500219", "champions": "explicit.stat_243380454",
    "crystal": "explicit.stat_1940774881", "abounding": "explicit.stat_4142653832",
    "simulacrum": "explicit.stat_3836551197", "collectors": "explicit.stat_2306002879",
    "cartographer": "explicit.stat_2777224821", "elevated": "explicit.stat_57434274",
    "omens": "explicit.stat_4219853180", "dogma": "explicit.stat_2282052746",
    "hoards": "explicit.stat_3119172063", "treasure": "explicit.stat_181823691",
    "preservation": "explicit.stat_1183698646", "knowledge": "explicit.stat_1083387327",
    "azmeri": "explicit.stat_358129101",
    "reroll": "explicit.stat_120737942", "defer_cost": "explicit.stat_1345835998",
    "sacrifice_tribute": "explicit.stat_159726667", "unstable_rares": "explicit.stat_3762913035",
    "rare_breach_eff": "explicit.stat_2895378479", "hiveblood": "explicit.stat_2778285247",
    "wombgifts": "explicit.stat_472809816", "beacon_unique": "explicit.stat_3937291366",
    "depths": "explicit.stat_2722831300", "pit_effect": "explicit.stat_664606484",
    "fracturing": "explicit.stat_551040294", "delirium_boss": "explicit.stat_3962960008",
    "mirror_shards": "explicit.stat_900933517", "rogue_exile": "explicit.stat_3550168289",
    "vaal_relic": "explicit.stat_2852112245", "unique_rare_mod": "explicit.stat_3371085671",
    "beacon_monsters": "explicit.stat_632698321", "boss_rarity": "explicit.stat_4255069232",
    "boss_waystones": "explicit.stat_1457896329", "pack_size": "explicit.stat_2017682521",
}
# у этих модов значение одно и то же на всех табличках — силу не сравниваем
NO_ROLL = {"undertaking", "treasure", "preservation", "azmeri", "champions", "reroll", "unstable_rares",
           "rogue_exile", "vaal_relic", "unique_rare_mod"}

MARKET_FILE = "tablets_market.json"        # куда программа его кладёт (папка настроек)
STALE_DAYS = 3                             # старше — напоминаем обновить
LISTINGS = 20                              # лотов на сочетание модов
LISTINGS_RICH = 40                         # …на дорогое сочетание (от 0.3 div) — там цена скачет сильнее
LISTINGS_SINGLE = 10                       # …на одиночный мод и нижнюю границу по редкости
MULT = ("challengers", "abounding", "brimming", "collectors", "pack_size")   # моды-«множители» цены
MULT_FACTOR = 1.7
SINGLE_MIN = 0.2                           # div: одиночный мод дешевле — не «ценный» для оценки рарки
MAX_AGE_DAYS = 14                          # лот старше двух недель — «забытый», в расчёт не берём


def key_mod(combo):
    """Главный мод сочетания — тот, чья сила влияет на цену (первый со значением)."""
    return next((k for k in combo if k not in NO_ROLL), None)


# Главные моды каждого типа: к ним трейд собирает ещё «+ эффективность», «+ редкость монстров» и обе
# (01.01.2027: Abyss Depths + эффективность + редкость стоили 35–44c, а в данных такого сочетания не было).
MAIN_MODS = {
    "Abyss": ["depths", "pit_effect", "champions", "undertaking"],
    "Expedition": ["remnants", "ancient_fiends", "undertaking"],
    "Delirium": ["simulacrum", "fracturing", "mirror_shards", "delirium_boss", "undertaking"],
    "Breach": ["unstable_rares", "hiveblood", "wombgifts", "undertaking"],
    "Ritual": ["reroll", "omens", "defer_cost", "dogma", "undertaking"],
    "Temple": ["crystal", "unique_rare_mod", "beacon_unique", "undertaking"],
    "Irradiated": ["undertaking", "cartographer"],
    "Overseer": ["hoards", "boss_rarity", "boss_waystones", "undertaking"],
}


def queries(rules):
    """Список поисков для скрипта: по одному на каждое сочетание из таблицы (и «без модов»)."""
    from tablets import MODS, GOOD
    out = []
    for ttype, lst in rules.items():
        for combo, _lo, _hi in lst:
            combo = tuple(combo)
            key = key_mod(combo)
            n = LISTINGS_SINGLE if len(combo) <= 1 else LISTINGS_RICH if _hi >= GOOD else LISTINGS
            out.append({"id": f"{ttype}|{'+'.join(combo)}", "tablet": ttype, "type": TRADE_TYPE[ttype], "n": n,
                        "combo": list(combo), "stats": [STAT_IDS[k] for k in combo],
                        "key": key, "phrase": MODS[key] if key else "",
                        "key_stat": STAT_IDS[key] if key else "",
                        "roll_keys": {"stat." + STAT_IDS[k]: k for k in combo if k not in NO_ROLL}})
    have = {o["id"] for o in out}
    for ttype, mains in MAIN_MODS.items():                # главный мод + множители (эффективность, редкость)
        if ttype not in rules:
            continue
        for m in mains:
            for combo in ((m, "challengers"), (m, "abounding"), (m, "challengers", "abounding")):
                qid = f"{ttype}|{'+'.join(combo)}"
                if qid in have or any(k not in STAT_IDS for k in combo):
                    continue
                have.add(qid)
                key = key_mod(combo)
                out.append({"id": qid, "tablet": ttype, "type": TRADE_TYPE[ttype], "n": LISTINGS,
                            "combo": list(combo), "stats": [STAT_IDS[k] for k in combo],
                            "key": key, "phrase": MODS[key] if key else "",
                            "key_stat": STAT_IDS[key] if key else "",
                            "roll_keys": {"stat." + STAT_IDS[k]: k for k in combo if k not in NO_ROLL}})
    for ttype in rules:                                   # нижняя граница цены по редкости
        for rar in ("rare", "magic"):
            out.append({"id": f"{ttype}|@{rar}", "tablet": ttype, "type": TRADE_TYPE[ttype], "combo": [], "n": LISTINGS_SINGLE,
                        "stats": [], "key": None, "phrase": "", "key_stat": "", "rarity": rar, "roll_keys": {}})
    return out


def _valid(d):
    return isinstance(d, dict) and d.get("version") == 2 and isinstance(d.get("results"), dict)


_cache = {}


# ---------- ежедневный файл цен с GitHub ----------
# Раз в сутки сборщик на GitHub (Actions) опрашивает трейд и кладёт market.json в ветку data репозитория.
# Программа скачивает его сама — без браузера и без обновления версии программы.
DAILY_BRANCH = "data"
DAILY_NAME = "market.json"
DAILY_MAX = 8 * 1024 * 1024                    # больше — не наш файл
DAILY_HOSTS = {"raw.githubusercontent.com"}


def daily_url(repo):
    return f"https://raw.githubusercontent.com/{repo}/{DAILY_BRANCH}/{DAILY_NAME}"


def fetch_daily(app_dir: Path, repo: str, league: str):
    """Скачивает ежедневный файл цен табличек и карт. → дата нового файла, None (нечего брать) или
    исключение (сеть). Берём, только если он новее того, что уже есть, и для той же лиги."""
    import requests
    from urllib.parse import urlparse
    if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return None
    url = daily_url(repo)
    r = requests.get(url, headers={"User-Agent": "ExileAppraiser"}, timeout=30, stream=True)
    if (urlparse(r.url).hostname or "") not in DAILY_HOSTS or urlparse(r.url).scheme != "https":
        return None
    if r.status_code == 404:                    # сборщик ещё ни разу не запускался
        return None
    r.raise_for_status()
    buf = bytearray()
    for chunk in r.iter_content(65536):
        buf += chunk
        if len(buf) > DAILY_MAX:
            return None
    d = json.loads(buf.decode("utf-8"))
    if not _valid(d) or (league and d.get("league") != league):
        return None
    cur = None
    try:
        cur = json.loads((app_dir / MARKET_FILE).read_text("utf-8"))
    except (OSError, ValueError):
        pass
    if _valid(cur) and cur.get("league") == d.get("league") and str(cur.get("date", "")) >= str(d.get("date", "")):
        return None                              # у нас уже не старее (например, своё обновление из браузера)
    d.pop("partial", None)
    (app_dir / MARKET_FILE).write_text(json.dumps(d, ensure_ascii=False), "utf-8")
    _cache.clear()
    log.info("Цены табличек и карт с GitHub: %s (%d поисков)", d["date"],
             len(d["results"]) + len(d.get("waystones") or {}))
    return d["date"]


DEFAULT_FILE = "tablets_market_default.json"   # снимок трейда, вложенный в программу (на случай без обновления)


def load(app_dir: Path):
    f = app_dir / MARKET_FILE
    if not f.exists():
        from paths import RES_DIR
        f = RES_DIR / DEFAULT_FILE
    try:
        mt = (str(f), f.stat().st_mtime)
    except OSError:
        return None
    if _cache.get("mt") != mt:
        try:
            d = json.loads(f.read_text("utf-8"))
            _cache.update(mt=mt, data=d if _valid(d) else None)
        except (OSError, ValueError):
            _cache.update(mt=mt, data=None)
    return _cache.get("data")


def age_days(d):
    try:
        import calendar
        t = calendar.timegm(time.strptime(d["date"][:19], "%Y-%m-%dT%H:%M:%S"))
        return (time.time() - t) / 86400
    except Exception:
        return 999


# ---------- пересчёт в divine ----------
CURRENCY_NAMES = {"vaal": "Vaal Orb", "alch": "Orb of Alchemy", "regal": "Regal Orb", "annul": "Orb of Annulment",
                  "chance": "Orb of Chance", "aug": "Orb of Augmentation", "transmute": "Orb of Transmutation",
                  "mirror": "Mirror of Kalandra", "artificers": "Artificer's Orb", "fracturing-orb": "Fracturing Orb"}


MAJOR = ("divine", "chaos", "exalted")


def trade_rates(d, db):
    """Курс «мелкой» валюты (Orb of Chance, Vaal…) так, как его видит сам трейд. Трейд сортирует лоты
    по своей цене, поэтому лот за 10 chance, стоящий перед лотом за 80 exalted, дешевле 80 exalted.
    По таким соседям по всему файлу получаем верх и низ курса. 01.01.2027 poe.ninja давал Orb of Chance
    0.09 div, а трейд — ~0.02 div: белые Ritual за 10 chance выходили «почти 1 div» и горели джекпотом."""
    key = ("rates", id(d), getattr(db, "chaos_per_div", None))
    if _cache.get("rates_key") == key:
        return _cache["rates"]
    maj = {"divine": 1.0}
    if getattr(db, "chaos_per_div", None):
        maj["chaos"] = 1 / db.chaos_per_div
    if getattr(db, "ex_per_div", None):
        maj["exalted"] = 1 / db.ex_per_div
    ub, lb = {}, {}
    lists = list((d.get("results") or {}).values()) + list((d.get("waystones") or {}).values())
    for v in lists:
        rows = v.get("rows") or []
        for i, r in enumerate(rows):
            if r[1] in maj or not r[0]:
                continue
            later = [x[0] * maj[x[1]] for x in rows[i + 1:] if x[1] in maj]
            earlier = [x[0] * maj[x[1]] for x in rows[:i] if x[1] in maj]
            if later:
                ub[r[1]] = min(ub.get(r[1], 9e9), min(later) / r[0])
            if earlier:
                lb[r[1]] = max(lb.get(r[1], 0.0), max(earlier) / r[0])
    rates = {}
    for cur, hi in ub.items():
        lo = lb.get(cur, 0.0)
        rates[cur] = (lo + hi) / 2 if 0 < lo <= hi else hi
    _cache.update(rates_key=key, rates=rates)
    return rates


def to_div(amount, cur, db, rates=None):
    if cur == "divine":
        return float(amount)
    if cur == "chaos" and db.chaos_per_div:
        return amount / db.chaos_per_div
    if cur == "exalted" and db.ex_per_div:
        return amount / db.ex_per_div
    if rates and cur in rates:
        name = CURRENCY_NAMES.get(cur)
        e = next((x for x in db.entries if x["name"] == name), None) if name and db else None
        v = rates[cur]
        if e and e.get("value"):
            v = min(v, e["value"])              # трейд и ninja — берём меньшее: цену не завышаем
        return amount * v
    name = CURRENCY_NAMES.get(cur)
    if name and db:
        e = next((x for x in db.entries if x["name"] == name), None)
        if e and e.get("value"):
            return amount * e["value"]
    return None


def fresh(rows, d, ts_at):
    """Лоты не старше MAX_AGE_DAYS (на момент сбора): старые — «забытые», в цену их не берём.
    ts_at — где в строке время выставления (в старых файлах его нет — тогда берём все)."""
    try:
        import calendar
        now = calendar.timegm(time.strptime(d["date"][:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return rows
    lim = now - MAX_AGE_DAYS * 86400
    return [r for r in rows if len(r) <= ts_at or not r[ts_at] or r[ts_at] >= lim]


def drop_bait(rows):
    """Приманки и опечатки: самый дешёвый лот в 3+ раза дешевле следующих — не рынок (до двух таких)."""
    rows = list(rows)
    for _ in range(2):
        if len(rows) < 4:
            break
        nxt = statistics.median(p for p, _ in rows[1:6])
        if rows[0][0] < nxt / 3:
            rows.pop(0)
        else:
            break
    return rows


def evaluate(info, db, app_dir: Path):
    """→ {'lo', 'hi', 'combo', 'n', 'from', 'roll', 'date'} по данным трейда или None."""
    d = load(app_dir)
    if not d or not db:
        return None
    best = None
    singles = {}
    rates = trade_rates(d, db)
    for qid, r in d["results"].items():
        ttype, _, c = qid.partition("|")
        combo = [k for k in c.split("+") if k]
        if ttype != info["type"] or "rows" not in r or not all(k in info["mods"] for k in combo):
            continue
        key = key_mod(combo)
        rows = []
        for row in fresh(r["rows"], d, 4):
            p = to_div(row[0], row[1], db, rates)
            if not p:
                continue
            rolls = dict(row[3]) if len(row) > 3 and row[3] else {}
            if key and row[2] is not None:
                rolls.setdefault(key, row[2])
            rows.append((p, rolls))
        rows.sort(key=lambda x: x[0])
        rows = drop_bait(rows)
        if not rows:
            continue
        vals = info.get("vals") or {}
        mine = vals.get(key) if key else None
        tol = lambda v: v - max(0.5, 0.05 * v)
        # лот «не слабее» твоей таблички: по каждому моду сочетания, сила которого известна у лота
        need = {k: vals[k] for k in combo if k not in NO_ROLL and vals.get(k) is not None}

        def strong(rl):
            known = [k for k in need if k in rl]
            return bool(known) and all(rl[k] >= tol(need[k]) for k in known)
        comp, floor = rows, False
        if need and any(any(k in rl for k in need) for _, rl in rows):   # у лотов есть сила мода
            comp = [x for x in rows if strong(x[1])]
            if not comp:                       # все дешёвые лоты слабее — дешевле последнего не продать
                comp, floor = [rows[-1]], True
        prices = [p for p, _ in comp]
        lo = prices[1] if len(prices) >= 6 else prices[0]   # мало сравнимых лотов — каждый на счету
        # до — середина первых шести; при 1–2 сравнимых лотах диапазона нет (один лот по 40 div — не рынок)
        hi = statistics.median(prices[:6]) if len(prices) >= 3 else lo
        hi = min(hi, lo * 3)
        ev = {"lo": lo, "hi": max(lo, hi), "combo": combo, "n": r.get("total", len(rows)), "from": floor,
              "roll": (key, mine) if mine is not None else None, "date": d["date"][:10]}
        mid = lambda e: (e["lo"] + e["hi"]) / 2
        if best is None or mid(ev) > mid(best) or (mid(ev) == mid(best) and len(combo) > len(best["combo"])):
            best = ev
        if len(combo) == 1 and ev["lo"] >= SINGLE_MIN:   # дешёвые одиночные моды цену не множат
            singles[combo[0]] = ev
    # Нижняя граница по редкости: любая рарная табличка на трейде стоит не меньше самой дешёвой рарной
    # того же типа (Irradiated: обычные от 3 ex, рарные от ~1c) — пустые и «неценные» рарки не занижаем.
    floor_r = d["results"].get(f"{info['type']}|@{info.get('rarity')}") if info.get("rarity") else None
    if floor_r and floor_r.get("rows"):
        fp = sorted(p for p in (to_div(row[0], row[1], db, rates) for row in fresh(floor_r["rows"], d, 4)) if p)
        fp = [p for p, _ in drop_bait([(p, None) for p in fp])]
        if fp:
            flo = fp[1] if len(fp) >= 6 else fp[0]
            fhi = max(flo, statistics.median(fp[:6]))
            if best is None or (best["lo"] + best["hi"]) / 2 < (flo + fhi) / 2:
                best = {"lo": flo, "hi": fhi, "from": False, "combo": [], "n": floor_r.get("total", len(fp)),
                        "roll": None, "date": d["date"][:10], "rarity": info["rarity"]}
    # Несколько полезных модов, а точного сочетания в данных нет (рарная табличка): цена растёт с каждым
    # модом, но не складывается — по трейду пары ~1.2×, тройки ~1.6–2× от лучшего одиночного мода.
    if best is not None and len(singles) >= 2:
        top = sorted(singles.values(), key=lambda e: -e["lo"])
        extra = [k for k in singles if k not in best["combo"]]
        if extra:
            k = len(singles)
            lo = top[0]["lo"] * (1 + 0.3 * (k - 1))
            if lo > (best["lo"] + best["hi"]) / 2:
                best = {"lo": lo, "hi": max(lo, top[0]["hi"] * (1 + 0.5 * (k - 1))), "from": False,
                        "combo": [e["combo"][0] for e in top], "n": min(e["n"] for e in top), "roll": None,
                        "date": best["date"], "approx": True}
    # Главный мод + «множители» (эффективность, редкость монстров, рарки, редкость предметов), а точного
    # сочетания с ними в данных нет: по трейду каждый такой мод поднимает цену ~в 1.7 раза (Abyss: Depths
    # 0.5 div → Depths + рарки + редкость 1.45 div; Depths + эффективность + редкость на трейде 35–44c).
    if best is not None and best.get("combo"):
        extra = [k for k in info.get("mods", []) if k in MULT and k not in best["combo"]]
        if extra and not any(k in MULT for k in best["combo"]):
            f = MULT_FACTOR ** min(2, len(extra))
            best = dict(best, lo=best["lo"] * f, hi=best["hi"] * f, combo=list(best["combo"]) + extra[:2],
                        approx=True)
    return best


def craft_potential(info, db, app_dir: Path):
    """Синяя табличка с ценным модом — основа для крафта (регал/экзальт добавят множители).
    → (цена div, [сочетание]) самого дорогого сочетания трейда, где есть все её главные моды; иначе None."""
    d = load(app_dir)
    if not d or not info.get("mods"):
        return None
    main = [k for k in info["mods"] if k not in MULT]
    if not main:
        return None
    rates = trade_rates(d, db)
    best = None
    for qid, r in d["results"].items():
        t, _, combo = qid.partition("|")
        if t != info["type"] or not combo or combo.startswith("@"):
            continue
        keys = combo.split("+")
        # регал / экзальт добавляют случайный мод — считаем только «множители», а не второй редкий главный мод
        if not all(k in keys for k in main) or len(keys) <= len(main) or any(
                k not in main and k not in MULT for k in keys):
            continue
        ps = sorted(p for p in (to_div(x[0], x[1], db, rates) for x in fresh(r.get("rows") or [], d, 4)) if p)
        ps = [p for p, _ in drop_bait([(p, None) for p in ps])]
        if not ps:
            continue
        lo = ps[1] if len(ps) >= 6 else ps[0]
        if best is None or lo > best[0]:
            best = (lo, keys)
    return best


def market_info(app_dir: Path):
    """Что сейчас в файле цен трейда — для панели: дата, возраст и сколько поисков с данными.
    → {'date', 'age_days', 'tab_ok', 'tab_total', 'way_ok', 'way_total'} или None (файла нет)."""
    d = load(app_dir)
    if not d:
        return None
    import calendar
    try:
        age = (time.time() - calendar.timegm(time.strptime(d["date"][:19], "%Y-%m-%dT%H:%M:%S"))) / 86400
    except Exception:
        age = 0.0
    try:
        import tablets as T
        import waystones as W
        tab_total, way_total = len(queries(T._load_rules()[0])), len(W.queries())
    except Exception:
        tab_total = way_total = 0
    tab_ok = sum(1 for r in (d.get("results") or {}).values() if r.get("rows"))
    way_ok = sum(1 for r in (d.get("waystones") or {}).values() if r.get("rows"))
    return {"date": market_date(app_dir), "age_days": max(0.0, age), "tab_ok": tab_ok,
            "tab_total": max(tab_total, tab_ok), "way_ok": way_ok, "way_total": max(way_total, way_ok)}


def market_text(app_dir: Path, kind: str):
    """Строка для панели о ценах трейда: kind 'tablets' или 'waystones'. None — данных нет."""
    from i18n import tr
    m = market_info(app_dir)
    if not m:
        return None
    ok, total = (m["tab_ok"], m["tab_total"]) if kind == "tablets" else (m["way_ok"], m["way_total"])
    if not ok:
        return None
    s = tr("цены с трейда от {d}").format(d=m["date"])
    if total and ok < total:
        s += " · " + tr("собрано {a} из {b}").format(a=ok, b=total)
    if m["age_days"] >= 2:
        s += " · " + tr("устарели: {n} дн. без обновления").format(n=int(m["age_days"]))
    return s


def market_date(app_dir: Path):
    d = load(app_dir)
    if not d:
        return None
    try:                                        # дата в файле — UTC, показываем местную
        import calendar
        t = calendar.timegm(time.strptime(d["date"][:19], "%Y-%m-%dT%H:%M:%S"))
        return time.strftime("%d.%m %H:%M", time.localtime(t))   # обновляется каждый час — со временем
    except Exception:
        return re.sub(r"^(\d{4})-(\d\d)-(\d\d).*", r"\3.\2.\1", d["date"])
