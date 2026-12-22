"""Проверка: пускает ли трейд PoE 2 запросы с серверов GitHub (для ежедневного сбора цен табличек и карт).
Делает 1 поиск и 1 запрос лотов — как сайт трейда, когда ищешь вручную. Ничего не покупает и не пишет.
Запускается вручную на GitHub: Actions → «Market probe» → Run workflow."""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

LEAGUE = sys.argv[1] if len(sys.argv) > 1 else "Conquerors of Wraeclast"
BASE = "https://www.pathofexile.com"
HEADERS = {
    "User-Agent": "ExileAppraiser-market/1.0 (github.com/Fu11Eg0/Exile-Appraiser)",
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def call(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=HEADERS,
                                 method="POST" if body else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        return 0, {}, f"нет соединения: {e}"


def show(name, st, hd, text):
    kind = "JSON" if text.lstrip().startswith("{") else "HTML/другое (похоже на защиту от ботов)"
    print(f"{name}: HTTP {st}, ответ — {kind}")
    for k in ("x-rate-limit-ip", "x-rate-limit-ip-state", "retry-after", "cf-mitigated", "server"):
        v = hd.get(k) or hd.get(k.title())
        if v:
            print(f"   {k}: {v}")
    if kind != "JSON":
        print("   начало ответа:", text[:200].replace("\n", " "))


st, hd, text = call(f"{BASE}/api/trade2/search/poe2/{urllib.parse.quote(LEAGUE)}",
                    {"query": {"status": {"option": "securable"}, "type": "Ritual Tablet"},
                     "sort": {"price": "asc"}})
show("Поиск", st, hd, text)
ok = False
if st == 200 and text.lstrip().startswith("{"):
    s = json.loads(text)
    ids = (s.get("result") or [])[:2]
    print(f"   найдено лотов: {s.get('total')}")
    if ids:
        st2, hd2, text2 = call(f"{BASE}/api/trade2/fetch/{','.join(ids)}?query={s['id']}")
        show("Лоты", st2, hd2, text2)
        if st2 == 200 and text2.lstrip().startswith("{"):
            for x in json.loads(text2).get("result") or []:
                p = x["listing"]["price"]
                print(f"   лот: {p['amount']} {p['currency']}")
            ok = True
print("\nИТОГ:", "трейд ПУСКАЕТ серверы GitHub — можно делать ежедневный сбор" if ok
      else "трейд НЕ пускает серверы GitHub — нужен другой способ")
