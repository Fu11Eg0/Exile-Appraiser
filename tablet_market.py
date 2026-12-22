"""Цены табличек с трейда — подробно: по каждому ценному сочетанию модов берём 20 самых дешёвых лотов
с мгновенным выкупом и запоминаем у каждого цену и силу главного мода (ролл).

Программе на трейд ходить нельзя (сайт защищён от программ), поэтому поиски делает твой браузер:
кнопка «Обновить цены табличек» копирует скрипт и открывает трейд, ты вставляешь его в консоль (F12),
через несколько минут браузер скачивает файл poe2pricer_tablets.json, а программа сама его подхватывает
из папки «Загрузки». Скрипт только ищет на трейде — ничего не покупает и не пишет продавцам.

Оценка таблички (evaluate):
  • выбираем самое дорогое сочетание, все моды которого есть на табличке;
  • сравниваем только с лотами, у которых главный мод не слабее твоего (10% Crystal не сравниваем с 6%);
  • цена — «нижняя граница рынка»: второй по дешевизне лот (один заниженный лот — не рынок), до —
    середина первых шести;
  • если все дешёвые лоты слабее твоей таблички — пишем «от …»: дешевле точно не продать.
"""
import json
import logging
import os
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

FILE_NAME = "poe2pricer_tablets"           # как называется скачанный файл (Chrome добавит « (1)»)
MARKET_FILE = "tablets_market.json"        # куда программа его кладёт (папка настроек)
STALE_DAYS = 3                             # старше — напоминаем обновить
LISTINGS = 20                              # лотов на сочетание модов
LISTINGS_RICH = 40                         # …на дорогое сочетание (от 0.3 div) — там цена скачет сильнее
LISTINGS_SINGLE = 10                       # …на одиночный мод и нижнюю границу по редкости
MAX_AGE_DAYS = 14                          # лот старше двух недель — «забытый», в расчёт не берём
HOURLY = 60                                # минут между автообновлениями (вкладка трейда открыта)
# Лимит трейда на поиски: 5 за 10 с, 15 за минуту, 30 за 5 минут и 600 за 6 часов (на IP — общий с твоим
# браузером). Первый сбор — всё (~190 поисков), дальше каждый час — следующие HOURLY_BUDGET по кругу:
# за 6 часов ~500 поисков, остаётся запас на твои собственные поиски на трейде.
HOURLY_BUDGET = 55


def key_mod(combo):
    """Главный мод сочетания — тот, чья сила влияет на цену (первый со значением)."""
    return next((k for k in combo if k not in NO_ROLL), None)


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
    for ttype in rules:                                   # нижняя граница цены по редкости
        for rar in ("rare", "magic"):
            out.append({"id": f"{ttype}|@{rar}", "tablet": ttype, "type": TRADE_TYPE[ttype], "combo": [], "n": LISTINGS_SINGLE,
                        "stats": [], "key": None, "phrase": "", "key_stat": "", "rarity": rar, "roll_keys": {}})
    return out


def script(league, rules, hourly=True):
    """JavaScript для консоли браузера на pathofexile.com: таблички + карты (вейстоуны).
    hourly — повторять каждый час, пока вкладка открыта."""
    import waystones as WS
    q = json.dumps(queries(rules), ensure_ascii=False)
    wq = json.dumps(WS.queries(), ensure_ascii=False)
    return JS.replace("__LEAGUE__", json.dumps(league)).replace("__QUERIES__", q) \
        .replace("__WQUERIES__", wq).replace("__FILE__", FILE_NAME) \
        .replace("__HOURLY__", str(int(HOURLY if hourly else 0))).replace("__BUDGET__", str(HOURLY_BUDGET))


JS = r"""// Exile Appraiser — цены табличек и карт. Только поиск на трейде: ничего не покупает и не пишет.
(async () => {
const LEAGUE = __LEAGUE__, Q = __QUERIES__, WQ = __WQUERIES__, HOURLY = __HOURLY__, BUDGET = __BUDGET__;
const token = Date.now(); window.__exileAppraiser = token;     // вставили скрипт ещё раз — старый цикл остановится
const box = document.getElementById('ea-box') || document.createElement('div');
box.id = 'ea-box';
box.style.cssText = 'position:fixed;z-index:99999;left:20px;bottom:20px;padding:12px 16px;background:#111;' +
  'color:#eee;border:2px solid #c8a24a;font:14px sans-serif;max-width:460px';
document.body.appendChild(box);
const say = t => { box.textContent = 'Exile Appraiser: ' + t; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const alive = () => window.__exileAppraiser === token;
const letters = s => s.toLowerCase().replace(/[^a-z]+/g, '');
const clean = s => (s || '').replace(/\[([^\]|]*\|)?([^\]]*)\]/g, '$2');
const num = s => { const v = String(s || '').match(/-?\d+(\.\d+)?/); return v ? +v[0] : 0; };
async function call(url, opt) {               // соблюдаем лимиты трейда по его же заголовкам
  for (let i = 0; i < 6; i++) {
    const r = await fetch(url, opt);
    if (r.status === 429) { const w = +(r.headers.get('retry-after') || 60); say('пауза ' + w + ' с (лимит трейда)…'); await sleep((w + 2) * 1000); continue; }
    const rules = (r.headers.get('x-rate-limit-ip') || '').split(','), st = (r.headers.get('x-rate-limit-ip-state') || '').split(',');
    let wait = 0;
    rules.forEach((rule, k) => { const [mx, per] = rule.split(':').map(Number), used = +(st[k] || '0').split(':')[0];
      if (mx && used >= mx - 1) wait = Math.max(wait, per); });
    const data = await r.json();
    if (wait) { say('пауза ' + wait + ' с (лимит трейда)…'); await sleep((wait + 1) * 1000); }
    return data;
  }
  throw new Error('трейд не отвечает');
}
async function search(body, n) {
  const s = await call('/api/trade2/search/poe2/' + encodeURIComponent(LEAGUE),
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const ids = (s.result || []).slice(0, n), items = [];
  for (let i = 0; i < ids.length; i += 10) {
    const f = await call('/api/trade2/fetch/' + ids.slice(i, i + 10).join(',') + '?query=' + s.id);
    for (const x of (f.result || [])) if (x.listing && x.listing.price) items.push(x);
  }
  return { total: s.total || 0, items };
}
const when = x => (Date.parse(x.listing.indexed || '') / 1000) | 0;   // когда выставлен лот
let cursor = 0;                                // часовые обновления идут по кругу: каждый раз следующие BUDGET поисков
async function runOnce(first) {
  const out = { version: 2, league: LEAGUE, date: new Date().toISOString(), partial: !first, results: {}, waystones: {} };
  const ALL = Q.map(q => ['t', q]).concat(WQ.map(q => ['w', q]));
  let pick = ALL;
  if (!first) { pick = []; for (let i = 0; i < Math.min(BUDGET, ALL.length); i++) pick.push(ALL[(cursor + i) % ALL.length]);
                cursor = (cursor + BUDGET) % ALL.length; }
  const TQ = pick.filter(p => p[0] === 't').map(p => p[1]), WQS = pick.filter(p => p[0] === 'w').map(p => p[1]);
  let n = 0;
  const all = TQ.length + WQS.length;
  for (const q of TQ) {
    if (!alive()) return null;
    n++; say(`${n}/${all}: ${q.id}`);
    const body = { query: { status: { option: 'securable' }, type: q.type,
        stats: [{ type: 'and', filters: q.stats.map(id => ({ id })) }],
        filters: Object.assign({ misc_filters: { filters: { corrupted: { option: 'false' } } } },
          q.rarity ? { type_filters: { filters: { rarity: { option: q.rarity } } } } : {}) }, sort: { price: 'asc' } };
    try {
      const { total, items } = await search(body, q.n);
      const rows = [];
      for (const x of items) {
        const p = x.listing.price;
        let roll = null;
        if (q.key) for (const m of (x.item.explicitMods || [])) {
          // мод — строка или {description, hash: "stat.explicit.stat_…"}; ищем по id характеристики
          const raw = typeof m === 'string' ? m : (m.description || ''), hash = typeof m === 'string' ? '' : (m.hash || '');
          const t = clean(raw);
          if (hash === 'stat.' + q.key_stat || (!hash && letters(t).includes(letters(q.phrase)))) {
            const v = t.match(/\d+(\.\d+)?/); if (v) roll = +v[0]; break; } }
        const rolls = {};                       // сила каждого мода сочетания (для сравнения «не слабее»)
        for (const m of (x.item.explicitMods || [])) {
          if (typeof m === 'string') continue;
          const k = q.roll_keys[m.hash]; if (!k) continue;
          const v = (m.description || '').match(/\d+(\.\d+)?/); if (v) rolls[k] = +v[0]; }
        rows.push([p.amount, p.currency, roll, rolls, when(x)]);
      }
      out.results[q.id] = { total, rows };
    } catch (e) { out.results[q.id] = { error: String(e) }; }
  }
  // карты (вейстоуны): тир, сводка (редкость предметов, размер групп, редкость и эффективность монстров…)
  for (const q of WQS) {
    if (!alive()) return null;
    n++; say(`${n}/${all}: карты ${q.id}`);
    const mf = { map_tier: { min: q.tier, max: q.tier } };
    for (const k in q.min) mf[k] = { min: q.min[k] };
    const body = { query: { status: { option: 'securable' }, filters: {
        type_filters: { filters: { category: { option: 'map.waystone' } } }, map_filters: { filters: mf } } },
      sort: { price: 'asc' } };
    try {
      const { total, items } = await search(body, q.n);
      const rows = [];
      for (const x of items) {
        const p = x.listing.price, pr = {};
        for (const a of (x.item.properties || [])) pr[letters(clean(a.name))] = num(a.values && a.values[0] && a.values[0][0]);
        rows.push([p.amount, p.currency, q.tier, pr.itemrarity || 0, pr.packsize || 0, pr.monsterrarity || 0,
                   pr.monstereffectiveness || 0, pr.waystonedropchance || 0, pr.revivesavailable || 0,
                   (x.item.explicitMods || []).length, x.item.corrupted ? 1 : 0, when(x)]);
      }
      out.waystones[q.id] = { total, rows };
    } catch (e) { out.waystones[q.id] = { error: String(e) }; }
  }
  return out;
}
let first = true;
while (alive()) {
  const t0 = Date.now();
  const out = await runOnce(first);
  first = false;
  if (!out) break;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], { type: 'application/json' }));
  a.download = '__FILE__.json'; document.body.appendChild(a); a.click(); a.remove();
  if (!HOURLY) { say('готово! Файл скачан — программа подхватит его сама. Эту вкладку можно закрыть.'); break; }
  const next = new Date(t0 + HOURLY * 60000);
  say('готово, цены отправлены в программу. Следующее обновление в ' + next.toTimeString().slice(0, 5) +
      ' (часть поисков по кругу — чтобы не упереться в лимит трейда). Не закрывай эту вкладку, её можно свернуть.');
  while (alive() && Date.now() < next.getTime()) await sleep(15000);
}
})();
"""


# ---------- импорт скачанного файла ----------
def downloads_dir() -> Path:
    if os.name == "nt":
        try:
            import ctypes
            guid = ctypes.c_byte * 16
            # FOLDERID_Downloads {374DE290-123F-4565-9164-39C4925E467B}
            g = guid(*b"\x90\xe2\x4d\x37\x3f\x12\x65\x45\x91\x64\x39\xc4\x92\x5e\x46\x7b")
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                path = Path(p.value)
                ctypes.windll.ole32.CoTaskMemFree(p)
                return path
        except Exception:
            pass
    return Path.home() / "Downloads"


def _valid(d):
    return isinstance(d, dict) and d.get("version") == 2 and isinstance(d.get("results"), dict)


def check_downloads(app_dir: Path):
    """Новый poe2pricer_tablets*.json в «Загрузках» → переносим в папку настроек. → дата или None."""
    try:
        files = sorted(downloads_dir().glob(FILE_NAME + "*.json"), key=lambda f: f.stat().st_mtime)
    except OSError:
        return None
    got = None
    for f in files:
        try:
            d = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if not _valid(d):
            continue
        ok = sum(1 for r in list(d["results"].values()) + list((d.get("waystones") or {}).values()) if "rows" in r)
        if ok:
            # часовое обновление приносит часть поисков — дописываем к тому, что уже есть
            old = None
            try:
                old = json.loads((app_dir / MARKET_FILE).read_text("utf-8"))
            except (OSError, ValueError):
                pass
            if _valid(old) and old.get("league") == d.get("league"):
                for sect in ("results", "waystones"):
                    merged = dict(old.get(sect) or {})
                    merged.update({k: v for k, v in (d.get(sect) or {}).items() if "rows" in v})
                    d[sect] = merged
            d.pop("partial", None)
            (app_dir / MARKET_FILE).write_text(json.dumps(d, ensure_ascii=False), "utf-8")
            got = d["date"]
            log.info("Цены табличек и карт с трейда: обновлено %d поисков, %s", ok, d["date"])
        try:
            f.unlink()                 # файл программы, а не пользователя — убираем из «Загрузок»
        except OSError:
            pass
    if got:
        _cache.clear()
    return got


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


def to_div(amount, cur, db):
    if cur == "divine":
        return float(amount)
    if cur == "chaos" and db.chaos_per_div:
        return amount / db.chaos_per_div
    if cur == "exalted" and db.ex_per_div:
        return amount / db.ex_per_div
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
    for qid, r in d["results"].items():
        ttype, _, c = qid.partition("|")
        combo = [k for k in c.split("+") if k]
        if ttype != info["type"] or "rows" not in r or not all(k in info["mods"] for k in combo):
            continue
        key = key_mod(combo)
        rows = []
        for row in fresh(r["rows"], d, 4):
            p = to_div(row[0], row[1], db)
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
        if len(combo) == 1:
            singles[combo[0]] = ev
    # Нижняя граница по редкости: любая рарная табличка на трейде стоит не меньше самой дешёвой рарной
    # того же типа (Irradiated: обычные от 3 ex, рарные от ~1c) — пустые и «неценные» рарки не занижаем.
    floor_r = d["results"].get(f"{info['type']}|@{info.get('rarity')}") if info.get("rarity") else None
    if floor_r and floor_r.get("rows"):
        fp = sorted(p for p in (to_div(row[0], row[1], db) for row in fresh(floor_r["rows"], d, 4)) if p)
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
    return best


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
