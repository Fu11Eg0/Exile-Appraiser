"""Загрузка цен с poe.ninja (PoE 2) + кэш цен и иконок на диске."""
import hashlib
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

log = logging.getLogger("prices")

BASE = "https://poe.ninja/poe2/api/economy"
HEADERS = {"User-Agent": "PoE2RitualPricer/1.0 (personal overlay tool)"}
# Иконки качаем только с серверов poe.ninja и Path of Exile (адреса приходят из ответа poe.ninja)
ICON_HOSTS = ("poe.ninja", "poecdn.com", "pathofexile.com")
MAX_ICON_BYTES = 2 * 1024 * 1024
CACHE_VERSION = 2  # v2: + количество лотов и тренд цены


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _trend(spark):
    """Изменение цены за неделю в %, по данным poe.ninja (sparkline.totalChange)."""
    if isinstance(spark, dict):
        return _num(spark.get("totalChange"))
    return None


def _icon_url_ok(url: str) -> bool:
    from urllib.parse import urlparse
    u = urlparse(url or "")
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in ICON_HOSTS)

# Все уникальные категории, которые poe.ninja отдаёт для PoE 2
ALL_UNIQUE_TYPES = [
    "UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks",
    "UniqueCharms", "UniqueJewels", "UniqueSanctumRelics", "UniqueTablets",
]


class PriceDB:
    def __init__(self, cfg: dict, cache_dir: Path):
        self.cfg = cfg
        self.cache_dir = cache_dir
        self.icon_dir = cache_dir / "icons"
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        self.cache_file = cache_dir / "prices.json"
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.league = None
        self.ex_per_div = 0.0
        self.chaos_per_div = 0.0
        self.entries: list[dict] = []
        self.timestamp = 0.0
        self.fresh = False          # False — цены из старого кэша (poe.ninja не ответил)

    # ---------- сеть ----------
    def _get(self, path: str, params: dict | None = None):
        r = self.session.get(f"{BASE}{path}", params=params, timeout=20)
        r.raise_for_status()
        return r.json()

    def list_leagues(self) -> list[str]:
        return [l["id"] for l in self._get("/leagues")]

    def _resolve_league(self) -> str:
        league = self.cfg.get("league", "auto")
        if league and league != "auto":
            return league
        leagues = self._get("/leagues")
        return leagues[0]["id"]  # первая — текущая лига испытаний

    def _fetch_exchange(self, league: str, typ: str) -> tuple[list[dict], dict]:
        data = self._get("/exchange/current/overview", {"league": league, "type": typ})
        names = {it["id"]: it for it in data.get("items", [])}
        out = []
        for line in data.get("lines", []):
            it = names.get(line["id"])
            if not it or line.get("primaryValue") is None:
                continue
            try:
                v = float(line["primaryValue"])
            except (TypeError, ValueError):
                continue
            out.append({
                "name": it.get("name", line["id"]),
                "value": v, "min": v, "max": v,
                "icon": it.get("image"),
                "kind": "exchange", "category": typ,
                "trend": _trend(line.get("sparkline")),
                "volume": _num(line.get("volumePrimaryValue")),
            })
        return out, data.get("core", {})

    def _fetch_uniques(self, league: str, typ: str) -> list[dict]:
        data = self._get("/stash/current/item/overview", {"league": league, "type": typ})
        groups: dict[str, list[dict]] = {}
        for line in data.get("lines", []):
            if line.get("primaryValue") is None or not line.get("icon"):
                continue
            groups.setdefault(line["icon"], []).append(line)
        out = []
        for icon, lines in groups.items():
            # Предпочитаем некоррапченые варианты: в ритуале они обычно такие
            pool = [l for l in lines if not l.get("corrupted")] or lines
            vals = sorted(float(l["primaryValue"]) for l in pool)
            # «Основная» цена — вариант с наибольшим числом листингов
            main = max(pool, key=lambda l: l.get("listingCount") or 0)
            out.append({
                "name": main.get("name", "?"),
                "value": float(main["primaryValue"]),
                "min": vals[0], "max": vals[-1],
                "icon": icon, "kind": "unique", "category": typ,
                "trend": _trend(main.get("sparkLine") or main.get("sparkline")),
                "listings": int(_num(main.get("listingCount")) or 0),
            })
        return out

    # ---------- кэш ----------
    def _load_cache(self) -> dict | None:
        try:
            return json.loads(self.cache_file.read_text("utf-8"))
        except Exception:
            return None

    def load(self, force: bool = False):
        refresh_s = float(self.cfg.get("refresh_minutes", 60)) * 60
        cached = self._load_cache()
        same_league = cached and self.cfg.get("league", "auto") in ("auto", cached.get("league"))
        if (cached and same_league and not force and cached.get("chaos_per_div")
                and cached.get("v") == CACHE_VERSION
                and time.time() - cached.get("ts", 0) < refresh_s):
            self._apply(cached)
            self.fresh = True
            log.info("Цены из кэша (%d предметов, лига %s)", len(self.entries), self.league)
            return
        try:
            fresh = self._download()
            self.cache_file.write_text(json.dumps(fresh, ensure_ascii=False), "utf-8")
            self._apply(fresh)
            self.fresh = True
            log.info("Цены обновлены: %d предметов, лига %s", len(self.entries), self.league)
        except Exception as e:
            if cached:
                log.warning("poe.ninja недоступен (%s) — использую старый кэш", e)
                self._apply(cached)
                self.fresh = False
            else:
                raise
        self._download_icons()

    def _download(self) -> dict:
        league = self._resolve_league()
        entries: list[dict] = []
        core = {}
        for typ in self.cfg.get("exchange_types", ["Ritual"]):
            try:
                items, c = self._fetch_exchange(league, typ)
                entries += items
                core = core or c
                time.sleep(0.3)  # бережно к poe.ninja
            except Exception as e:
                log.warning("Не удалось загрузить %s: %s", typ, e)
        for typ in self.cfg.get("unique_types", ALL_UNIQUE_TYPES):
            try:
                entries += self._fetch_uniques(league, typ)
                time.sleep(0.3)
            except Exception as e:
                log.warning("Не удалось загрузить %s: %s", typ, e)
        rates = core.get("rates", {}) if core else {}
        return {"v": CACHE_VERSION, "ts": time.time(), "league": league,
                "ex_per_div": float(rates.get("exalted", 0) or 0),
                "chaos_per_div": float(rates.get("chaos", 0) or 0),
                "entries": entries}

    def _apply(self, d: dict):
        self.league = d["league"]
        self.ex_per_div = d.get("ex_per_div", 0.0)
        self.chaos_per_div = d.get("chaos_per_div", 0.0)
        self.entries = d["entries"]
        self.timestamp = d["ts"]
        for e in self.entries:
            e["icon_path"] = str(self.icon_path(e["icon"])) if e.get("icon") else None

    # ---------- иконки ----------
    def icon_path(self, url: str) -> Path:
        ext = Path(url.split("?")[0]).suffix.lower()
        ext = ext if ext in (".png", ".webp") else ".png"  # имя файла — хэш, никаких путей из сети
        return self.icon_dir / (hashlib.md5(url.encode()).hexdigest() + ext)

    def _download_icons(self):
        todo = [e["icon"] for e in self.entries
                if e.get("icon") and _icon_url_ok(e["icon"]) and not self.icon_path(e["icon"]).exists()]
        todo = list(dict.fromkeys(todo))
        if not todo:
            return
        log.info("Скачиваю иконки: %d шт. (один раз)", len(todo))

        def dl(url):
            try:
                r = self.session.get(url, timeout=20, stream=True)
                r.raise_for_status()
                if not _icon_url_ok(r.url):  # перенаправили на чужой сайт
                    return
                data = r.raw.read(MAX_ICON_BYTES + 1, decode_content=True)
                if len(data) > MAX_ICON_BYTES or not data[:4] in (b"RIFF", b"\x89PNG"):
                    return  # не картинка webp/png или слишком большая
                self.icon_path(url).write_bytes(data)
            except Exception as e:
                log.debug("Иконка %s: %s", url, e)

        with ThreadPoolExecutor(4) as ex:
            list(ex.map(dl, todo))

    # ---------- форматирование ----------
    # Валюта цен выбирается в панели: chaos (по умолчанию), exalted или divine.
    # В режимах chaos/exalted цена от 1 div пишется в дивайнах — так короче.
    UNITS = {"chaos": "c", "exalted": "ex", "divine": "div"}

    @property
    def unit(self) -> str:
        u = self.cfg.get("price_currency", "chaos")
        if u == "exalted" and not self.ex_per_div:
            return "chaos"
        return u if u in self.UNITS else "chaos"

    def to_chaos(self, div_value: float) -> float:
        return div_value * (self.chaos_per_div or 33.0)

    def to_unit(self, div_value: float, unit: str | None = None) -> float:
        unit = unit or self.unit
        if unit == "divine":
            return div_value
        if unit == "exalted":
            return div_value * (self.ex_per_div or 200.0)
        return self.to_chaos(div_value)

    def from_unit(self, amount: float, unit: str | None = None) -> float:
        """Обратно в дивайны."""
        unit = unit or self.unit
        k = 1.0 if unit == "divine" else (self.ex_per_div or 200.0) if unit == "exalted" else (self.chaos_per_div or 33.0)
        return amount / k

    def fmt(self, div_value: float) -> str:
        unit = self.unit
        if unit == "divine":
            if div_value >= 10:
                return f"{div_value:.0f} div"
            if div_value >= 1:
                return f"{div_value:.1f} div"
            return f"{div_value:.2f} div" if div_value >= 0.01 else "<0.01 div"
        if div_value >= 1:
            return f"{div_value:.1f} div" if div_value < 100 else f"{div_value:.0f} div"
        sym = self.UNITS[unit]
        v = self.to_unit(div_value, unit)
        if v >= 10:
            return f"{v:.0f}{sym}"
        return f"{v:.1f}{sym}" if v >= 0.1 else f"<0.1{sym}"
