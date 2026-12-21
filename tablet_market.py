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
}
# у этих модов значение одно и то же на всех табличках — силу не сравниваем
NO_ROLL = {"undertaking", "treasure", "preservation", "azmeri", "champions", "reroll", "unstable_rares",
           "rogue_exile"}

FILE_NAME = "poe2pricer_tablets"           # как называется скачанный файл (Chrome добавит « (1)»)
MARKET_FILE = "tablets_market.json"        # куда программа его кладёт (папка настроек)
STALE_DAYS = 3                             # старше — напоминаем обновить
LISTINGS = 20


def key_mod(combo):
    """Главный мод сочетания — тот, чья сила влияет на цену (первый со значением)."""
    return next((k for k in combo if k not in NO_ROLL), None)


def queries(rules):
    """Список поисков для скрипта: по одному на каждое сочетание из таблицы (и «без модов»)."""
    from tablets import MODS
    out = []
    for ttype, lst in rules.items():
        for combo, _lo, _hi in lst:
            combo = tuple(combo)
            key = key_mod(combo)
            out.append({"id": f"{ttype}|{'+'.join(combo)}", "tablet": ttype, "type": TRADE_TYPE[ttype],
                        "combo": list(combo), "stats": [STAT_IDS[k] for k in combo],
                        "key": key, "phrase": MODS[key] if key else "",
                        "key_stat": STAT_IDS[key] if key else ""})
    return out


def script(league, rules):
    """JavaScript для консоли браузера на pathofexile.com."""
    q = json.dumps(queries(rules), ensure_ascii=False)
    return JS.replace("__LEAGUE__", json.dumps(league)).replace("__QUERIES__", q) \
        .replace("__FILE__", FILE_NAME).replace("__N__", str(LISTINGS))


JS = r"""// PoE2 Ritual Pricer — обновление цен табличек. Только поиск на трейде: ничего не покупает и не пишет.
(async () => {
const LEAGUE = __LEAGUE__, Q = __QUERIES__, N = __N__;
const box = document.createElement('div');
box.style.cssText = 'position:fixed;z-index:99999;left:20px;bottom:20px;padding:12px 16px;background:#111;' +
  'color:#eee;border:2px solid #c8a24a;font:14px sans-serif;max-width:460px';
document.body.appendChild(box);
const say = t => { box.textContent = 'PoE2 Ritual Pricer: ' + t; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const letters = s => s.toLowerCase().replace(/[^a-z]+/g, '');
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
const out = { version: 2, league: LEAGUE, date: new Date().toISOString(), results: {} };
let n = 0;
for (const q of Q) {
  n++; say(`${n}/${Q.length}: ${q.id}`);
  const body = { query: { status: { option: 'securable' }, type: q.type,
      stats: [{ type: 'and', filters: q.stats.map(id => ({ id })) }],
      filters: { misc_filters: { filters: { corrupted: { option: 'false' } } } } }, sort: { price: 'asc' } };
  try {
    const s = await call('/api/trade2/search/poe2/' + encodeURIComponent(LEAGUE),
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const ids = (s.result || []).slice(0, N), rows = [];
    for (let i = 0; i < ids.length; i += 10) {
      const f = await call('/api/trade2/fetch/' + ids.slice(i, i + 10).join(',') + '?query=' + s.id);
      for (const x of (f.result || [])) {
        const p = x.listing && x.listing.price; if (!p) continue;
        let roll = null;
        if (q.key) for (const m of (x.item.explicitMods || [])) {
          // мод — строка или {description, hash: "stat.explicit.stat_…"}; ищем по id характеристики
          const raw = typeof m === 'string' ? m : (m.description || ''), hash = typeof m === 'string' ? '' : (m.hash || '');
          const t = raw.replace(/\[([^\]|]*\|)?([^\]]*)\]/g, '$2');
          if (hash === 'stat.' + q.key_stat || (!hash && letters(t).includes(letters(q.phrase)))) {
            const v = t.match(/\d+(\.\d+)?/); if (v) roll = +v[0]; break; } }
        rows.push([p.amount, p.currency, roll]);
      }
    }
    out.results[q.id] = { total: s.total || 0, rows };
  } catch (e) { out.results[q.id] = { error: String(e) }; }
}
const a = document.createElement('a');
a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], { type: 'application/json' }));
a.download = '__FILE__.json'; document.body.appendChild(a); a.click();
say('готово! Файл скачан — программа подхватит его сама. Эту вкладку можно закрыть.');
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
        ok = sum(1 for r in d["results"].values() if "rows" in r)
        if ok:
            (app_dir / MARKET_FILE).write_text(json.dumps(d, ensure_ascii=False), "utf-8")
            got = d["date"]
            log.info("Цены табличек с трейда загружены: %d поисков, %s", ok, d["date"])
        try:
            f.unlink()                 # файл программы, а не пользователя — убираем из «Загрузок»
        except OSError:
            pass
    if got:
        _cache.clear()
    return got


_cache = {}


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


def evaluate(info, db, app_dir: Path):
    """→ {'lo', 'hi', 'combo', 'n', 'from', 'roll', 'date'} по данным трейда или None."""
    d = load(app_dir)
    if not d or not db:
        return None
    best = None
    for qid, r in d["results"].items():
        ttype, _, c = qid.partition("|")
        combo = [k for k in c.split("+") if k]
        if ttype != info["type"] or "rows" not in r or not all(k in info["mods"] for k in combo):
            continue
        rows = [(to_div(a, cur, db), roll) for a, cur, roll in r["rows"]]
        rows = sorted((p, roll) for p, roll in rows if p)
        if not rows:
            continue
        key = key_mod(combo)
        mine = (info.get("vals") or {}).get(key) if key else None
        comp, floor = rows, False
        if mine is not None and any(x[1] is not None for x in rows):   # у лотов есть сила мода
            comp = [x for x in rows if x[1] is not None and x[1] >= mine - max(0.5, 0.05 * mine)]
            if not comp:                       # все дешёвые лоты слабее — дешевле последнего не продать
                comp, floor = [rows[-1]], True
        prices = [p for p, _ in comp]
        lo = prices[1] if len(prices) >= 4 else prices[0]
        # до — середина первых шести; при 1–2 сравнимых лотах диапазона нет (один лот по 40 div — не рынок)
        hi = statistics.median(prices[:6]) if len(prices) >= 3 else lo
        hi = min(hi, lo * 3)
        ev = {"lo": lo, "hi": max(lo, hi), "combo": combo, "n": r.get("total", len(rows)), "from": floor,
              "roll": (key, mine) if mine is not None else None, "date": d["date"][:10]}
        if best is None or ev["lo"] > best["lo"]:
            best = ev
    return best


def market_date(app_dir: Path):
    d = load(app_dir)
    if not d:
        return None
    try:                                        # дата в файле — UTC, показываем местную
        import calendar
        t = calendar.timegm(time.strptime(d["date"][:19], "%Y-%m-%dT%H:%M:%S"))
        return time.strftime("%d.%m.%Y", time.localtime(t))
    except Exception:
        return re.sub(r"^(\d{4})-(\d\d)-(\d\d).*", r"\3.\2.\1", d["date"])
