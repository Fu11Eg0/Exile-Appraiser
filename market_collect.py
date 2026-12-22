"""Ежедневный сбор цен табличек и карт с трейда PoE 2 — запускается на GitHub (Actions), не у пользователя.

Делает те же поиски, что раньше делал скрипт в браузере (таблички — по ценным сочетаниям модов, карты —
по тирам и порогам сводки), соблюдая лимиты трейда по его же заголовкам, и пишет market.json.
Программа у пользователей сама скачивает этот файл из ветки data репозитория (tablet_market.fetch_daily).

Только поиск: ничего не покупает и никому не пишет.

    python market_collect.py [лига] [market.json] [prev.json]          — всё одним заходом
    python market_collect.py --shard 2/4 [лига] part2.json              — одна часть из четырёх
    python market_collect.py --merge market.json prev.json part*.json   — склеить части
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
MAX_WAIT = 2 * 3600 + 30 * 60   # дольше не ждём — запишем, что успели (остальное — вчерашнее)
_started = time.time()
SAFETY = 2                      # держимся на столько запросов ниже предела


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


class Pacer:
    """Темп запросов под лимиты трейда (5/10 с, 15/мин, 30/5 мин… — свои у поиска и у выдачи лотов).
    Помним время своих запросов и ждём ровно столько, чтобы следующий не превысил ни одно окно, —
    а не целое окно каждый раз. Если трейд считает больше, чем мы сделали (адрес сервера общий),
    ждём, сколько он скажет."""

    def __init__(self):
        self.rules, self.log = {}, {}

    def before(self, kind):
        while True:
            now, wait = time.time(), 0.0
            mine = self.log.get(kind, [])
            for mx, per in self.rules.get(kind, []):
                inside = [t for t in mine if now - t < per]
                room = mx - SAFETY
                if room > 0 and len(inside) >= room:
                    wait = max(wait, per - (now - inside[-room]) + 0.3)
            if wait <= 0:
                return
            _sleep(wait)

    def after(self, kind, hd):
        now = time.time()
        self.log.setdefault(kind, []).append(now)
        self.log[kind] = [t for t in self.log[kind] if now - t < 21600]
        rules = (hd.get("X-Rate-Limit-Ip") or "").split(",")
        state = (hd.get("X-Rate-Limit-Ip-State") or "").split(",")
        parsed, extra = [], 0.0
        for k, rule in enumerate(rules):
            try:
                mx, per, _pen = (int(v) for v in rule.split(":"))
                used, _, banned = (int(v) for v in state[k].split(":"))
            except (ValueError, IndexError):
                continue
            parsed.append((mx, per))
            mine = sum(1 for t in self.log[kind] if now - t < per)
            if banned:                                   # штраф уже идёт
                extra = max(extra, banned)
            elif used >= mx - 1 and used > mine + 1:     # кто-то ещё тратит лимит с этого адреса
                extra = max(extra, per / 2)
        if parsed:
            self.rules[kind] = parsed
        if extra:
            log(f"лимит трейда занят: пауза {extra:.0f} с")
            _sleep(extra + 1)


PACE = Pacer()


def call(url, body=None):
    kind = "search" if "/search/" in url else "fetch" if "/fetch/" in url else "other"
    for _ in range(8):
        PACE.before(kind)
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     headers=HEADERS, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                hd, data = r.headers, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            PACE.after(kind, e.headers)
            if e.code == 429:
                w = int(e.headers.get("Retry-After") or 60)
                log(f"лимит трейда превышен: пауза {w} с")
                _sleep(w + 2)
                continue
            raise
        PACE.after(kind, hd)
        return data
    raise RuntimeError("трейд не отвечает")


def _sleep(s):
    if time.time() + s - _started > MAX_WAIT:
        raise TooLong("лимит трейда не отпускает слишком долго")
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


class TooLong(RuntimeError):
    pass


def shard_of(kind, idx, shards):
    """Карты — в первую часть целиком, таблички — по кругу в остальные.
    Части идут параллельно на разных серверах GitHub (у каждого свой лимит трейда и свои 2,5 ч)."""
    if shards <= 1:
        return 0
    if kind == "w":
        return 0
    return 1 + idx % (shards - 1)


def collect(league, shard, shards):
    out = {"version": 2, "league": league, "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "source": "github", "results": {}, "waystones": {}}
    tq = [q for i, q in enumerate(M.queries(T._load_rules()[0])) if shard_of("t", i, shards) == shard]
    wq = [q for i, q in enumerate(W.queries()) if shard_of("w", i, shards) == shard]
    total, n, ok = len(tq) + len(wq), 0, 0
    log(f"часть {shard + 1}/{shards}: табличек {len(tq)}, карт {len(wq)}")
    try:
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
            except TooLong:
                raise
            except Exception as e:
                log(f"{n}/{total} {q['id']}: ошибка {e}")
                continue
            out["results"][q["id"]] = {"total": cnt, "rows": tablet_rows(q, items)}
            ok += 1
            log(f"{n}/{total} {q['id']}: {cnt} лотов, взято {len(items)}")
        for q in wq:
            n += 1
            mf = {"map_tier": {"min": q["tier"], "max": q["tier"]}}
            mf.update({k: {"min": v} for k, v in q["min"].items()})
            body = {"query": {"status": {"option": "securable"}, "filters": {
                "type_filters": {"filters": {"category": {"option": "map.waystone"}}},
                "map_filters": {"filters": mf}}}, "sort": {"price": "asc"}}
            try:
                cnt, items = search(league, body, q["n"])
            except TooLong:
                raise
            except Exception as e:
                log(f"{n}/{total} карты {q['id']}: ошибка {e}")
                continue
            out["waystones"][q["id"]] = {"total": cnt, "rows": waystone_rows(q, items)}
            ok += 1
            log(f"{n}/{total} карты {q['id']}: {cnt} лотов, взято {len(items)}")
    except TooLong as e:
        log(f"стоп на {n}/{total}: {e}")
    log(f"часть {shard + 1}: готово {ok} из {total}")
    return out


def merge(out_path, prev_path, parts):
    """Склеивает части; чего ни одна часть не успела — берёт из вчерашнего файла (та же лига)."""
    got = []
    for p in parts:
        try:
            with open(p, encoding="utf-8") as f:
                got.append(json.load(f))
        except (OSError, ValueError):
            log("нет части:", p)
    got = [g for g in got if g.get("league")]
    if not got:
        log("ни одной части — файл не обновляю")
        sys.exit(1)
    league = got[0]["league"]
    out = {"version": 2, "league": league, "date": min(g["date"] for g in got if g["league"] == league),
           "source": "github", "results": {}, "waystones": {}}
    for g in got:
        if g["league"] != league:
            log("часть с другой лигой пропущена:", g["league"])
            continue
        for sect in ("results", "waystones"):
            for k, v in (g.get(sect) or {}).items():
                if "rows" in v:
                    out[sect][k] = v
    ok = len(out["results"]) + len(out["waystones"])
    total = len(M.queries(T._load_rules()[0])) + len(W.queries())
    kept = 0
    try:
        with open(prev_path, encoding="utf-8") as f:
            prev = json.load(f)
        if prev.get("league") == league:
            for sect in ("results", "waystones"):
                for k, v in (prev.get(sect) or {}).items():
                    if "rows" in v and k not in out[sect]:
                        out[sect][k] = v
                        kept += 1
    except (OSError, ValueError):
        pass
    if ok == 0:
        log("ни один поиск не удался — файл не обновляю")
        sys.exit(1)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    log(f"свежих {ok} из {total} поисков, из вчерашнего файла {kept} → {out_path}")


def main():
    a = sys.argv[1:]
    if a and a[0] == "--merge":            # --merge market.json prev.json part1.json part2.json …
        return merge(a[1], a[2], a[3:])
    shard, shards = 0, 1
    if "--shard" in a:                     # --shard 2/4  (части считаются с 1)
        i = a.index("--shard")
        x, y = a[i + 1].split("/")
        shard, shards = int(x) - 1, int(y)
        del a[i:i + 2]
    league = a[0] if a and a[0] else main_league()
    out_path = a[1] if len(a) > 1 else "market.json"
    log("лига:", league)
    out = collect(league, shard, shards)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    if len(a) > 2:                         # старый вызов одной частью: лига, файл, вчерашний файл
        merge(out_path, a[2], [out_path])


if __name__ == "__main__":
    main()
