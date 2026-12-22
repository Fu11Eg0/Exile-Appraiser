"""Ежедневный сбор цен табличек и карт с трейда PoE 2 — запускается на GitHub (Actions), не у пользователя.

Делает те же поиски, что раньше делал скрипт в браузере (таблички — по ценным сочетаниям модов, карты —
по тирам и порогам сводки), соблюдая лимиты трейда по его же заголовкам, и пишет market.json.
Программа у пользователей сама скачивает этот файл из ветки data репозитория (tablet_market.fetch_daily).

Только поиск: ничего не покупает и никому не пишет.

    python market_collect.py [лига] [путь к market.json]
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import tablet_market as M
import tablets as T
import waystones as W

BASE = "https://www.pathofexile.com"
HEADERS = {
    "User-Agent": "ExileAppraiser-market/1.0 (github.com/Fu11Eg0/Exile-Appraiser)",
    "Accept": "application/json",
    "Content-Type": "application/json",
}
MAX_WAIT = 2 * 3600            # дольше ждать лимит не будем — пусть лучше запуск завтра
_started = time.time()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def call(url, body=None):
    """Запрос к трейду с соблюдением лимитов: перед пределом ждём, на 429 — сколько скажет трейд."""
    for _ in range(8):
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     headers=HEADERS, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                hd, data = r.headers, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                w = int(e.headers.get("Retry-After") or 60)
                log(f"лимит трейда: пауза {w} с")
                _sleep(w + 2)
                continue
            raise
        wait = 0
        rules = (hd.get("X-Rate-Limit-Ip") or "").split(",")
        state = (hd.get("X-Rate-Limit-Ip-State") or "").split(",")
        for k, rule in enumerate(rules):
            try:
                mx, per, _pen = (int(v) for v in rule.split(":"))
                used = int(state[k].split(":")[0])
            except (ValueError, IndexError):
                continue
            if used >= mx - 1:
                wait = max(wait, per)
        if wait:
            log(f"у предела лимита: пауза {wait} с")
            _sleep(wait + 1)
        return data
    raise RuntimeError("трейд не отвечает")


def _sleep(s):
    if time.time() + s - _started > MAX_WAIT:
        raise RuntimeError("лимит трейда не отпускает слишком долго")
    time.sleep(s)


def search(league, body, n):
    s = call(f"{BASE}/api/trade2/search/poe2/{urllib.parse.quote(league)}", body)
    ids, items = (s.get("result") or [])[:n], []
    for i in range(0, len(ids), 10):
        f = call(f"{BASE}/api/trade2/fetch/{','.join(ids[i:i + 10])}?query={s['id']}")
        items += [x for x in (f.get("result") or []) if x and x.get("listing", {}).get("price")]
    return s.get("total") or 0, items


def letters(s):
    return re.sub(r"[^a-z]+", "", (s or "").lower())


def clean(s):
    return re.sub(r"\[([^\]|]*\|)?([^\]]*)\]", r"\2", s or "")


def num(s):
    m = re.search(r"-?\d+(\.\d+)?", str(s or ""))
    return float(m.group(0)) if m else 0


def when(x):
    try:
        return int(datetime.fromisoformat(x["listing"]["indexed"].replace("Z", "+00:00")).timestamp())
    except Exception:
        return 0


def tablet_rows(q, items):
    rows = []
    for x in items:
        p = x["listing"]["price"]
        roll, rolls = None, {}
        for m in x["item"].get("explicitMods") or []:
            if isinstance(m, str):
                continue
            h, d = m.get("hash") or "", m.get("description") or ""
            v = re.search(r"\d+(\.\d+)?", clean(d))
            if q.get("key") and roll is None and h == "stat." + (q.get("key_stat") or "") and v:
                roll = float(v.group(0))
            k = (q.get("roll_keys") or {}).get(h)
            if k and v:
                rolls[k] = float(v.group(0))
        rows.append([p["amount"], p["currency"], roll, rolls, when(x)])
    return rows


def waystone_rows(q, items):
    rows = []
    for x in items:
        p, pr = x["listing"]["price"], {}
        for a in x["item"].get("properties") or []:
            v = (a.get("values") or [[None]])[0]
            pr[letters(clean(a.get("name")))] = num(v[0] if v else None)
        rows.append([p["amount"], p["currency"], q["tier"], pr.get("itemrarity", 0), pr.get("packsize", 0),
                     pr.get("monsterrarity", 0), pr.get("monstereffectiveness", 0),
                     pr.get("waystonedropchance", 0), pr.get("revivesavailable", 0),
                     len(x["item"].get("explicitMods") or []), 1 if x["item"].get("corrupted") else 0, when(x)])
    return rows


def main_league():
    """Текущая лига (софткор трейд): первая в списке, кроме Standard / Hardcore / HC."""
    d = call(f"{BASE}/api/trade2/data/leagues")
    for lg in d.get("result") or []:
        i = lg.get("id", "")
        if i and i not in ("Standard", "Hardcore") and not i.startswith("HC ") and "Hardcore" not in i:
            return i
    return "Standard"


def main():
    league = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else main_league()
    out_path = sys.argv[2] if len(sys.argv) > 2 else "market.json"
    log("лига:", league)
    out = {"version": 2, "league": league, "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "source": "github", "results": {}, "waystones": {}}
    tq, wq = M.queries(T._load_rules()[0]), W.queries()
    total, n, ok = len(tq) + len(wq), 0, 0
    for q in tq:
        n += 1
        body = {"query": {"status": {"option": "securable"}, "type": q["type"],
                          "stats": [{"type": "and", "filters": [{"id": i} for i in q["stats"]]}],
                          "filters": {"misc_filters": {"filters": {"corrupted": {"option": "false"}}}}},
                "sort": {"price": "asc"}}
        if q.get("rarity"):
            body["query"]["filters"]["type_filters"] = {"filters": {"rarity": {"option": q["rarity"]}}}
        try:
            cnt, items = search(league, body, q["n"])
            out["results"][q["id"]] = {"total": cnt, "rows": tablet_rows(q, items)}
            ok += 1
            log(f"{n}/{total} {q['id']}: {cnt} лотов, взято {len(items)}")
        except Exception as e:
            out["results"][q["id"]] = {"error": str(e)}
            log(f"{n}/{total} {q['id']}: ошибка {e}")
            if "слишком долго" in str(e):
                break
    for q in wq:
        n += 1
        mf = {"map_tier": {"min": q["tier"], "max": q["tier"]}}
        mf.update({k: {"min": v} for k, v in q["min"].items()})
        body = {"query": {"status": {"option": "securable"}, "filters": {
            "type_filters": {"filters": {"category": {"option": "map.waystone"}}},
            "map_filters": {"filters": mf}}}, "sort": {"price": "asc"}}
        try:
            cnt, items = search(league, body, q["n"])
            out["waystones"][q["id"]] = {"total": cnt, "rows": waystone_rows(q, items)}
            ok += 1
            log(f"{n}/{total} карты {q['id']}: {cnt} лотов, взято {len(items)}")
        except Exception as e:
            out["waystones"][q["id"]] = {"error": str(e)}
            log(f"{n}/{total} карты {q['id']}: ошибка {e}")
            if "слишком долго" in str(e):
                break
    if ok < total * 0.5:                  # больше половины не удалось — старый файл лучше, чем дырявый
        log(f"удалось только {ok} из {total} поисков — файл не обновляю")
        sys.exit(1)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    log(f"готово: {ok} из {total} поисков → {out_path}")


if __name__ == "__main__":
    main()
