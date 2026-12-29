"""Поиск иконок предметов в окне награды ритуала (OpenCV template matching)."""
import logging
import os
import statistics
from concurrent.futures import ThreadPoolExecutor

import cv2
import time

import numpy as np

log = logging.getLogger("matcher")

GRID_COARSE = os.environ.get('GRID_COARSE', '1') == '1'   # быстрый грубый отбор по сетке
GRID_COLS = 12  # ширина сетки окна награды ритуала в клетках
SCALES = (0.98, 0.96, 0.94, 1.02)  # запасные масштабы: картинка в игре чуть отличается от иконки


def load_rgba(path: str):
    try:
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    except Exception:
        return None
    if img is None:
        return None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    return img


def declared_size(url: str):
    """В адресе иконки уника зашит его размер в клетках: .../gen/image/<base64 {"w":2,"h":4}>/...
    Возвращает (w, h) или None."""
    import base64
    import json
    try:
        seg = url.split("/gen/image/")[1].split("/")[0]
        info = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))[2]
        return int(info["w"]), int(info["h"])
    except Exception:
        return None


def art_key(url: str) -> str:
    """Ключ картинки: у уников — путь арта внутри адреса, у остального — имя файла."""
    import base64
    import json
    try:
        seg = url.split("/gen/image/")[1].split("/")[0]
        return json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))[2]["f"]
    except Exception:
        return url.split("?")[0].rsplit("/", 1)[-1]


def tier_entries(group: list[dict], base: str) -> dict | None:
    """Chaos / Greater Chaos / Perfect Chaos: картинка одна, но игра пишет внизу I / II / III.
    → {1: обычный, 2: Greater, 3: Perfect} (или None, если группа не такая)."""
    by = {e["name"]: e for e in group}
    out = {}
    for n, pref in ((1, ""), (2, "Greater "), (3, "Perfect ")):
        e = by.get(pref + base)
        if e:
            out[n] = e
    return out if len(out) >= 2 and len(out) == len(by) else None


# Грубый отбор по сетке: допуск ±пикселей (в половинном масштабе). Сетка меряется точно, а точная
# проверка всё равно ищет в ±10 px — ±1 даёт тот же результат, что ±2, но в 3 раза быстрее (24.12.2026)
COARSE_REACH = int(os.environ.get("POE2_COARSE_REACH", "1"))
RED_SLACK = 0.06   # на красном фоне допускаем совпадение чуть хуже (0.74 вместо 0.8)


def merge_same_art(entries: list[dict]) -> list[dict]:
    """Предметы с одинаковой картинкой (Exalted / Greater / Perfect Exalted, камни разных уровней)
    на экране не различить — объединяем в одну запись с диапазоном цен."""
    groups: dict[str, list[dict]] = {}
    for e in entries:
        if e.get("icon"):
            groups.setdefault(art_key(e["icon"]), []).append(e)
    out = []
    for key, g in groups.items():
        if len(g) == 1:
            out.append({**g[0], "_art": key})
            continue
        g = sorted(g, key=lambda e: e["value"])
        names = list(dict.fromkeys(e["name"] for e in g))
        base = min(names, key=len)
        out.append({**g[0],
                    "name": base if len(names) == 1 else f"{base} (+{len(names) - 1} вар.)",
                    "value": g[0]["value"],               # цвет рамки — по самому дешёвому варианту
                    "min": min(e["min"] for e in g), "max": max(e["max"] for e in g),
                    "ambiguous": len(names) > 1, "variants": names,
                    "tiers": tier_entries(g, base),
                    "trend": None, "listings": None, "_art": key})
    return out


def pad_to(rgba, w, h):
    """Кладёт картинку по центру прозрачного холста w x h (как игра рисует узкие посохи в 2 клетки)."""
    ih, iw = rgba.shape[:2]
    if iw >= w and ih >= h:
        return rgba
    out = np.zeros((max(h, ih), max(w, iw), 4), np.uint8)
    y, x = (out.shape[0] - ih) // 2, (out.shape[1] - iw) // 2
    out[y:y + ih, x:x + iw] = rgba
    return out


def composite(rgba, size, bg):
    """Масштабирует иконку и кладёт её на фон окна (вместо прозрачности)."""
    w, h = max(4, int(round(size[0]))), max(4, int(round(size[1])))
    interp = cv2.INTER_AREA if w < rgba.shape[1] else cv2.INTER_CUBIC
    r = cv2.resize(rgba, (w, h), interpolation=interp)
    a = r[:, :, 3:4].astype(np.float32) / 255.0
    out = r[:, :, :3].astype(np.float32) * a + np.array(bg, np.float32) * (1 - a)
    return out.astype(np.uint8)


def tint(bgr, mask=None):
    """Оттенок ярких цветных пикселей (искры, свечение): вектор (cos, sin) среднего тона, вес — насыщенность."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, sat, val = hsv[..., 0] * (2 * np.pi / 180), hsv[..., 1], hsv[..., 2]
    sel = (sat > 90) & (val > 70)
    if mask is not None:
        sel &= mask
    if sel.sum() < 6:
        return None
    w = sat[sel]
    return np.array([(np.cos(h[sel]) * w).sum(), (np.sin(h[sel]) * w).sum()]) / w.sum()


def tint_pick(patch_bgr, ta, tb):
    """Какой из двух похожих шаблонов ближе по оттенку: 0 — первый, 1 — второй, None — не понять."""
    if patch_bgr is None or patch_bgr.size == 0:
        return None
    hh, ww = patch_bgr.shape[:2]
    sig = tint(patch_bgr)
    if sig is None:
        return None
    ds = []
    for t in (ta, tb):
        r = cv2.resize(t.rgba, (ww, hh), interpolation=cv2.INTER_AREA)
        ts = tint(r[..., :3], r[..., 3] > 60)
        if ts is None:
            return None
        ds.append(float(np.linalg.norm(sig - ts)))
    a, b = ds
    if abs(a - b) > 0.15 and max(a, b) > 1.6 * min(a, b):
        return 0 if a < b else 1
    return None


class Template:
    __slots__ = ("entry", "rgba", "cw", "ch")

    def __init__(self, entry, rgba):
        self.entry, self.rgba = entry, rgba
        self.cw = self.ch = 1


class Matcher:
    def __init__(self, entries: list[dict]):
        self.templates: list[Template] = []
        seen = set()
        for e in merge_same_art(entries):
            p = e.get("icon_path")
            if not p or p in seen or not os.path.exists(p):
                continue
            img = load_rgba(p)
            if img is None:
                continue
            seen.add(p)
            self.templates.append(Template(e, img))

        # Иконки на poe.ninja бывают двух масштабов: валюта и омены — 108 px на клетку,
        # уники — 47 px на клетку (как в самой игре). Определяем по размеру картинки.
        def base_of(w, h):
            near = lambda v, b: min(v % b, b - v % b) <= 3
            return 108 if near(w, 108) and near(h, 108) else 47
        for t in self.templates:
            h, w = t.rgba.shape[:2]
            # валюта, омены, руны и прочие из обменника рисуются на poe.ninja по 108 px на клетку,
            # но бывают и меньше (Orb of Annulment — 80 px). Раньше 80 px считалось «2 клетки
            # по 47 px», шаблон делался 2x2 и анмуль в окне ритуала не находился никогда
            b = 108 if t.entry.get("kind") == "exchange" else base_of(w, h)
            t.cw = max(1, round(w / b))
            t.ch = max(1, round(h / b))
            dims = declared_size(t.entry.get("icon") or "")
            if dims and dims != (t.cw, t.ch) and dims[0] >= t.cw and dims[1] >= t.ch:
                # картинка уже, чем предмет в игре — дополняем прозрачными полями по центру
                t.rgba = pad_to(t.rgba, int(round(dims[0] * b)), int(round(dims[1] * b)))
                t.cw, t.ch = dims
        self.art_cell = 47
        self.pool = ThreadPoolExecutor(max(2, (os.cpu_count() or 4)))
        self._cache_key = None
        self._cache = None
        self._scale_cache = {}
        log.info("Шаблонов: %d (клетка арта %.0f px)", len(self.templates), self.art_cell)

    def update_prices(self, entries) -> int:
        """Обновляет цены в уже загруженных шаблонах (без перечитывания картинок).
        Возвращает, сколько появилось новых предметов, которых нет среди шаблонов."""
        fresh = {e["_art"]: e for e in merge_same_art(entries)}
        known = set()
        for t in self.templates:
            key = t.entry.get("_art")
            known.add(key)
            n = fresh.get(key)
            if n:
                t.entry.update({k: v for k, v in n.items() if k != "icon_path"})
        return sum(1 for k, e in fresh.items() if k not in known and e.get("icon_path")
                   and os.path.exists(e["icon_path"]))

    # ---------- вспомогательное ----------
    @staticmethod
    def background(screen):
        """Цвет фона ячеек — тёмные пиксели окна."""
        px = screen.reshape(-1, 3)
        bg = np.percentile(px, 25, axis=0)
        return tuple(int(v // 8 * 8) for v in bg)  # квантуем, чтобы кэш работал

    def _masks(self, cell_px):
        out = []
        for t in self.templates:
            w, h = max(4, int(round(t.cw * cell_px))), max(4, int(round(t.ch * cell_px)))
            a = cv2.resize(t.rgba[:, :, 3], (w, h), interpolation=cv2.INTER_AREA)
            out.append(((a > 128).astype(np.uint8) * 255))
        return out

    def _prepare(self, idxs, cell_px, bg):
        return [composite(self.templates[i].rgba,
                          (self.templates[i].cw * cell_px, self.templates[i].ch * cell_px), bg)
                for i in idxs]

    @staticmethod
    def _peaks(screen, tpl, thr, limit=20):
        H, W = screen.shape[:2]
        h, w = tpl.shape[:2]
        if h > H or w > W:
            return []
        res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        k = max(3, (min(h, w) // 2) | 1)
        dil = cv2.dilate(res, np.ones((k, k), np.uint8))
        ys, xs = np.where((res >= thr) & (res >= dil))
        pts = sorted(((float(res[y, x]), int(x), int(y)) for y, x in zip(ys, xs)), reverse=True)
        return pts[:limit]

    # ---------- сетка окна ----------
    @staticmethod
    def grid(screen, guess: float):
        """Находит сетку ячеек по линиям: {"cell", "ox", "oy", "strength"} или None.
        strength ~0.4–0.6 когда окно ритуала открыто, около нуля — когда нет."""
        gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY).astype(np.float32)
        out = []
        for axis in (0, 1):
            g = cv2.Sobel(gray, cv2.CV_32F, 1 - axis, axis, ksize=3)
            prof = np.abs(g).mean(axis=axis)
            prof = prof - np.convolve(prof, np.ones(31) / 31, "same")
            n = len(prof)
            lo, hi = int(guess * 0.6), min(int(guess * 1.5), n // 3)
            if hi <= lo:
                return None
            f = np.fft.rfft(prof, 2 * n)
            ac = np.fft.irfft(f * np.conj(f))[:n]
            if ac[0] <= 0:
                return None
            lag = lo + int(np.argmax(ac[lo:hi + 1]))
            fine = []
            for m in range(1, max(1, (n // 2) // lag) + 1):
                c = m * lag
                a, b = max(1, c - 3), min(n - 2, c + 3)
                if a >= b:
                    break
                q = a + int(np.argmax(ac[a:b + 1]))
                y0, y1, y2 = ac[q - 1], ac[q], ac[q + 1]
                den = y0 - 2 * y1 + y2
                fine.append((q + (0.5 * (y0 - y2) / den if den else 0)) / m)
            period = float(np.median(fine))
            # смещение сетки: где сумма профиля по линиям максимальна
            best = (-1e9, 0.0)
            for o in np.arange(0, period, 0.5):
                idx = np.round(np.arange(o, n - 1, period)).astype(int)
                v = float(prof[idx].sum())
                if v > best[0]:
                    best = (v, float(o))
            out.append((period, float(ac[lag] / ac[0]), best[1]))
        (px, sx, ox), (py, sy, oy) = out
        if abs(px - py) / px > 0.04:
            return None
        return {"cell": (px + py) / 2, "ox": ox, "oy": oy, "strength": min(sx, sy)}

    # ---------- калибровка размера клетки ----------
    def calibrate(self, screen, guess: float):
        """Подбирает размер клетки в пикселях экрана. Возвращает (cell_px, score)."""
        bg = self.background(screen)
        one = [i for i, t in enumerate(self.templates) if t.cw == 1 and t.ch == 1]
        if not one:
            return None, 0.0
        f = 0.5
        small = cv2.resize(screen, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        lo, hi = int(guess * 0.65), int(guess * 1.45)

        def best_for(cell):
            tpls = self._prepare(one, cell * f, bg)
            best = (0.0, -1)
            for i, tpl in zip(one, tpls):
                pk = self._peaks(small, tpl, 0.3, limit=1)
                if pk and pk[0][0] > best[0]:
                    best = (pk[0][0], i)
            return cell, best

        coarse = list(self.pool.map(best_for, range(lo, hi + 1, 2)))
        cell, (score, ti) = max(coarse, key=lambda c: c[1][0])
        if ti < 0:
            return None, 0.0
        # Уточнение на полном разрешении по лучшему шаблону
        refined = []
        for c in np.arange(cell - 2, cell + 2.01, 0.5):
            tpl = self._prepare([ti], c, bg)[0]
            pk = self._peaks(screen, tpl, 0.3, limit=1)
            refined.append((pk[0][0] if pk else 0.0, float(c)))
        score, cell = max(refined)
        log.info("Калибровка: клетка %.1f px (уверенность %.2f, по «%s»)",
                 cell, score, self.templates[ti].entry["name"])
        return cell, score

    def _scaled(self, idx, tpl, mask, k):
        """Шаблон и маска в масштабе k (кэшируется)."""
        key = (idx, k, tpl.shape)
        hit = self._scale_cache.get(key)
        if hit is None:
            h, w = tpl.shape[:2]
            ws, hs = max(4, int(round(w * k))), max(4, int(round(h * k)))
            hit = (cv2.resize(tpl, (ws, hs), interpolation=cv2.INTER_AREA),
                   cv2.resize(mask, (ws, hs), interpolation=cv2.INTER_NEAREST))
            if len(self._scale_cache) > 4000:
                self._scale_cache.clear()
            self._scale_cache[key] = hit
        return hit

    @staticmethod
    def _occupied_box(screen, grid):
        """Прямоугольник занятых клеток (+ запас). Пустая клетка окна ритуала почти чёрная,
        у предмета — синий фон и картинка."""
        c, ox, oy = grid["cell"], grid["ox"], grid["oy"]
        H, W = screen.shape[:2]
        occ = []
        for i in range(-1, int(W / c) + 2):
            for j in range(-1, int(H / c) + 2):
                x, y = int(round(ox + i * c)), int(round(oy + j * c))
                if x < -2 or y < -2 or x + c > W + 2 or y + c > H + 2:
                    continue
                cell = screen[max(0, y + 5):max(0, y + int(c) - 5), max(0, x + 5):max(0, x + int(c) - 5)]
                if cell.size and float(cell.reshape(-1, 3).mean(0).max()) >= 10:
                    occ.append((i, j))
        if not occ:
            return 0, 0, 0, 0
        pad = int(c * 0.35)
        i0, i1 = min(i for i, _ in occ), max(i for i, _ in occ)
        j0, j1 = min(j for _, j in occ), max(j for _, j in occ)
        return (max(0, int(ox + i0 * c) - pad), max(0, int(oy + j0 * c) - pad),
                min(W, int(ox + (i1 + 1) * c) + pad), min(H, int(oy + (j1 + 1) * c) + pad))

    # ---------- основной поиск ----------
    def scan(self, screen, cell_px: float, thr: float = 0.8, grid=None):
        bg = self.background(screen)
        f = 0.5 if cell_px >= 36 else 1.0
        key = (round(cell_px, 1), bg)
        if self._cache_key != key:
            allidx = range(len(self.templates))
            self._cache = (self._prepare(allidx, cell_px * f, bg), self._prepare(allidx, cell_px, bg),
                           self._masks(cell_px))
            self._cache_key = key
            self._scale_cache = {}
        small_t, full_t, masks = self._cache
        # Ищем только там, где лежат предметы: обычно это 2–4 колонки из 12 — в разы быстрее
        bx0, by0, bx1, by1 = self._occupied_box(screen, grid) if grid else (0, 0, screen.shape[1], screen.shape[0])
        if bx1 <= bx0 or by1 <= by0:
            return []
        part = screen[by0:by1, bx0:bx1]
        small = part if f == 1.0 else cv2.resize(part, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        coarse_thr = thr - 0.15

        def coarse(i):
            return [(s, x + bx0 * f, y + by0 * f, i) for s, x, y in self._peaks(small, small_t[i], coarse_thr)]

        if grid and GRID_COARSE:
            # Быстрый путь: предметы стоят ровно по клеткам — сравниваем иконки только в занятых клетках
            # (и в паре пикселей вокруг), всё сразу матрицами. Результат тот же, что у скольжения по всему окну
            cands = self._coarse_grid(screen, grid, f, small_t, coarse_thr)
        else:
            cands = [c for lst in self.pool.map(coarse, range(len(self.templates))) for c in lst]

        def refine(c):
            _, x, y, i = c
            tpl = full_t[i]
            h, w = tpl.shape[:2]
            m = int(4 / f) + 2
            x0, y0 = max(0, int(x / f) - m), max(0, int(y / f) - m)
            crop = screen[y0:y0 + h + 2 * m, x0:x0 + w + 2 * m]
            if crop.shape[0] < h or crop.shape[1] < w:
                return None
            # Проверка по маске: сравниваем только сам предмет, фон под ним (синий, чёрный) не важен
            try:
                res = cv2.matchTemplate(crop, tpl, cv2.TM_CCOEFF_NORMED, mask=masks[i])
            except cv2.error:
                res = cv2.matchTemplate(crop, tpl, cv2.TM_CCOEFF_NORMED)
            res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
            _, s, _, (dx, dy) = cv2.minMaxLoc(res)
            if s < thr:
                # Картинка в игре бывает на 2–6% меньше иконки с poe.ninja (особенно у длинного оружия) —
                # перепроверяем чуть другим масштабом
                for k in SCALES:
                    t2, m2 = self._scaled(i, tpl, masks[i], k)
                    if t2.shape[0] > crop.shape[0] or t2.shape[1] > crop.shape[1]:
                        continue
                    try:
                        r2 = cv2.matchTemplate(crop, t2, cv2.TM_CCOEFF_NORMED, mask=m2)
                    except cv2.error:
                        r2 = cv2.matchTemplate(crop, t2, cv2.TM_CCOEFF_NORMED)
                    _, s2, _, (dx2, dy2) = cv2.minMaxLoc(np.nan_to_num(r2, nan=0.0, posinf=0.0, neginf=0.0))
                    if s2 > s:
                        # центр уменьшенной картинки совпадает с центром клетки — пересчитываем угол
                        s = s2
                        dx = dx2 - (w - t2.shape[1]) // 2
                        dy = dy2 - (h - t2.shape[0]) // 2
                if s < thr and not (s >= thr - RED_SLACK and self._is_red(crop, masks[i], dx, dy)):
                    return None
            x, y = x0 + dx, y0 + dy
            if grid:  # предметы всегда стоят ровно по клеткам
                c = grid["cell"]
                off = lambda v, o: abs(((v - o + c / 2) % c) - c / 2)
                if off(x, grid["ox"]) > c * 0.22 or off(y, grid["oy"]) > c * 0.22:
                    return None
            return {"score": float(s), "x": x, "y": y, "w": w, "h": h,
                    "entry": self.templates[i].entry}

        hits = [r for r in self.pool.map(refine, cands) if r]
        return self._nms(hits)

    def _coarse_grid(self, screen, grid, f, small_t, thr, reach=None):
        """Грубый отбор по сетке. Для каждого размера (1×1, 2×2, 2×4…) — все места, где этот размер целиком
        лежит на занятых клетках; вырезаем кусок экрана с допуском ±reach пикселей (в уменьшенном масштабе)
        и считаем то же TM_CCOEFF_NORMED, что matchTemplate, но одним умножением матриц для всех иконок.
        → [(сходство, x, y, индекс иконки)] в координатах уменьшенного экрана."""
        c, ox, oy = grid["cell"], grid["ox"], grid["oy"]
        reach = COARSE_REACH if reach is None else reach
        H, W = screen.shape[:2]
        small = cv2.resize(screen, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f != 1.0 else screen
        sH, sW = small.shape[:2]
        occ = set()
        for i in range(-1, int(W / c) + 2):
            for j in range(-1, int(H / c) + 2):
                x, y = int(round(ox + i * c)), int(round(oy + j * c))
                if x < -2 or y < -2 or x + c > W + 2 or y + c > H + 2:
                    continue
                cell = screen[max(0, y + 5):max(0, y + int(c) - 5), max(0, x + 5):max(0, x + int(c) - 5)]
                if cell.size and float(cell.reshape(-1, 3).mean(0).max()) >= 8:
                    occ.add((i, j))
        if not occ:
            return []
        key = id(small_t)
        if getattr(self, "_cg_key", None) != key:
            groups = {}
            for k, t in enumerate(small_t):
                groups.setdefault(t.shape, []).append(k)
            mats = {}
            for shp, ids in groups.items():
                M = np.stack([small_t[k].astype(np.float32).reshape(-1, 3) for k in ids])   # (n, px, 3)
                M -= M.mean(axis=1, keepdims=True)                     # как в TM_CCOEFF: минус среднее по каналу
                M = M.reshape(len(ids), -1)
                nrm = np.linalg.norm(M, axis=1, keepdims=True)
                nrm[nrm == 0] = 1
                mats[shp] = (np.array(ids), (M / nrm).T.copy())       # (dim, n)
            self._cg_key, self._cg_mats = key, mats
        cands = []
        smallf = small.astype(np.float32)
        swv = np.lib.stride_tricks.sliding_window_view
        for (th, tw, _), (ids, MT) in self._cg_mats.items():
            cw, ch = max(1, round(tw / (c * f))), max(1, round(th / (c * f)))
            anchors = [(i, j) for (i, j) in occ
                       if all((i + a, j + b) in occ for a in range(cw) for b in range(ch))]
            if not anchors:
                continue
            P, where, spans = [], [], []
            for (i, j) in anchors:
                ax, ay = int(round((ox + i * c) * f)), int(round((oy + j * c) * f))
                x0, y0 = max(0, ax - reach), max(0, ay - reach)
                x1, y1 = min(sW - tw, ax + reach), min(sH - th, ay + reach)
                if x1 < x0 or y1 < y0:
                    continue
                # все сдвиги ±reach одним «окном»: (сдвиги по y, по x, пиксели, каналы) без цикла в Python
                win = swv(smallf[y0:y1 + th, x0:x1 + tw], (th, tw), axis=(0, 1))   # (ny, nx, 3, th, tw)
                start = len(where)
                P.append(win.transpose(0, 1, 3, 4, 2).reshape(-1, th * tw, 3))
                where += [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
                spans.append((start, len(where)))
            if not P:
                continue
            P = np.concatenate(P)
            P -= P.mean(axis=1, keepdims=True)
            P = P.reshape(len(where), -1)
            nrm = np.sqrt(np.einsum("ij,ij->i", P, P))[:, None]
            nrm[nrm == 0] = 1
            S = (P @ MT) / nrm                                          # (места, иконки)
            # лучшее смещение для каждой пары «клетка × иконка» (сначала отсекаем всё, что ниже порога)
            for a, k in zip(*np.where(np.maximum.reduceat(S, [a0 for a0, _ in spans], axis=0) >= thr)):
                a0, a1 = spans[a]
                b = int(S[a0:a1, k].argmax())
                x, y = where[a0 + b]
                cands.append((float(S[a0 + b, k]), float(x), float(y), int(ids[k])))
        return cands

    @staticmethod
    def _is_red(crop, mask, dx, dy):
        """Предмет на красном фоне (на него не хватает трибьюта): игра заливает клетку красным и
        притемняет саму картинку — совпадение с иконкой чуть ниже обычного. Фон — пиксели вне маски."""
        h, w = mask.shape[:2]
        win = crop[max(0, dy):dy + h, max(0, dx):dx + w]
        mk = mask[max(0, -dy):max(0, -dy) + win.shape[0], max(0, -dx):max(0, -dx) + win.shape[1]]
        if win.shape[:2] != mk.shape[:2] or win.size == 0:
            return False
        bgpx = win[mk == 0]
        if len(bgpx) < 50:
            return False
        b, g, r = (float(v) for v in np.median(bgpx.reshape(-1, 3), 0))
        return r >= 18 and r > 2.0 * max(b, 3) and r > 2.0 * max(g, 3)

    # ---------- «добор»: занятые клетки, которые обычный поиск не узнал ----------
    # Красный фон (не хватает трибьюта): картинка сильно притемнена, совпадение бывает ~0.65.
    RED_MIN, RED_MARGIN = 0.62, 0.25
    # Обычный / серый фон: картинка бывает блёклой (Ungil's Harmony 21.12.2026: в цвете 0.73,
    # в оттенках серого 0.84) — сравниваем и в цвете, и в сером, берём лучшее.
    LEFT_MIN, LEFT_MARGIN = 0.72, 0.18
    # 1 клетка: похожих маленьких картинок много (кольца, валюта) — строже
    SMALL_MIN, SMALL_MARGIN = 0.76, 0.2

    def _leftover_templates(self, c, bg):
        """Иконки для добора: (цвет, серая, маска, серая в половину размера, её маска). Считаются один раз
        для размера клетки и цвета фона — следующие сканы берут готовые."""
        key = (round(c, 1), bg)
        if getattr(self, "_left_key", None) != key:
            masks = self._masks(c)
            out = []
            for k, t in enumerate(self.templates):
                tpl = composite(t.rgba, (t.cw * c, t.ch * c), bg)
                g = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY)
                sg = cv2.resize(g, (max(4, g.shape[1] // 2), max(4, g.shape[0] // 2)), interpolation=cv2.INTER_AREA)
                sm = cv2.resize(masks[k], (sg.shape[1], sg.shape[0]), interpolation=cv2.INTER_NEAREST)
                out.append((tpl, g, masks[k], sg, sm))
            self._left_key, self._left_prep = key, out
        return self._left_prep

    def find_red(self, screen, grid, hits):
        """Совместимость: добор теперь ищет и на красном, и на обычном фоне."""
        return self.find_leftovers(screen, grid, hits)

    def find_leftovers(self, screen, grid, hits):
        """Клетки с предметом (не пустые), на которых нет ни одной подписи. Для каждой такой группы клеток
        сравниваем картинку со ВСЕМИ иконками подходящего размера — в цвете и в оттенках серого — и берём
        лучшую, только если она заметно лучше второй (другая картинка). Незнакомая вещь (обычная база,
        рарка) ни с чем уверенно не совпадёт — и останется без подписи, а не получит чужую цену."""
        c, ox, oy = grid["cell"], grid["ox"], grid["oy"]
        H, W = screen.shape[:2]
        cols, rows = int((W - ox) // c), int((H - oy) // c)
        if cols < 1 or rows < 1:
            return []

        def covered(i, j):
            cx, cy = ox + (i + 0.5) * c, oy + (j + 0.5) * c
            return any(h["x"] <= cx <= h["x"] + h["w"] and h["y"] <= cy <= h["y"] + h["h"] for h in hits)

        kind = {}                       # (i, j) -> "red" / "item"
        for j in range(rows):
            for i in range(cols):
                x, y = int(round(ox + i * c)), int(round(oy + j * c))
                cell = screen[y + 2:y + int(c) - 2, x + 2:x + int(c) - 2]
                if cell.size == 0 or covered(i, j):
                    continue
                b, g, r = (cell[:, :, k].astype(np.int16) for k in range(3))
                redpx = (r >= 18) & (r > 2 * np.maximum(b, 3)) & (r > 2 * np.maximum(g, 3)) & (r < 140)
                # фон клетки — её края (картинка обычно до краёв не доходит)
                edge = np.ones(cell.shape[:2], bool)
                edge[4:-4, 4:-4] = False
                eb, eg, er = (float(v) for v in np.median(cell[edge].reshape(-1, 3), 0))
                if redpx.mean() >= 0.3 or (er >= 18 and er > 2 * max(eb, 3) and er > 2 * max(eg, 3)):
                    kind[(i, j)] = "red"     # не хватает трибьюта: красная заливка (даже если картинка на всю клетку)
                    continue
                inner = screen[y + 5:y + int(c) - 5, x + 5:x + int(c) - 5]
                # пустая клетка окна почти чёрная; у предмета — тёмно-синий фон по краям клетки и картинка.
                # Синий край отсекает подсказку игры и прочее, что могло лечь поверх сетки.
                if (inner.size and float(inner.reshape(-1, 3).mean(0).max()) >= 14
                        and eb >= 14 and eb >= er + 6 and eb >= eg + 6):
                    kind[(i, j)] = "item"
        self.last_unknown = []
        if not kind:
            return []
        bg = self.background(screen)
        gray_screen = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
        small_screen = cv2.resize(gray_screen, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        prep = self._leftover_templates(c, bg)
        sizes = sorted({(t.cw, t.ch) for t in self.templates}, key=lambda s: -s[0] * s[1])
        found, used = [], set()

        def full_score(k, x, y):
            """Точное сравнение в полном размере: в цвете и в сером, лучшее из двух."""
            tpl, tgray, mask = prep[k][0], prep[k][1], prep[k][2]
            th, tw = tpl.shape[:2]
            y0, x0 = max(0, y - 5), max(0, x - 5)
            win = screen[y0:y + th + 5, x0:x + tw + 5]
            if win.shape[0] < th or win.shape[1] < tw:
                return -1.0, (x0, y0)
            sc, loc = -1.0, (0, 0)
            for a, b in ((win, tpl), (gray_screen[y0:y + th + 5, x0:x + tw + 5], tgray)):
                r = np.nan_to_num(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED, mask=mask),
                                  nan=0.0, posinf=0.0, neginf=0.0)
                _, s_, _, l_ = cv2.minMaxLoc(r)
                if s_ > sc:
                    sc, loc = float(s_), l_
            return sc, (x0 + loc[0], y0 + loc[1])

        for (i, j) in sorted(kind, key=lambda ij: (ij[1], ij[0])):
            if (i, j) in used:
                continue
            red = kind[(i, j)] == "red"
            x, y = int(round(ox + i * c)), int(round(oy + j * c))
            # та же картинка на том же месте уже не узнавалась (обычная база) — не тратим время снова
            sig = (i, j, cv2.resize(screen[y:y + int(c), x:x + int(c)], (8, 8),
                                    interpolation=cv2.INTER_AREA).tobytes())
            fails = self.__dict__.setdefault("_left_fail", set())
            if sig in fails:
                continue
            # 1) быстрый отбор: серое, в половину размера — по всем иконкам подходящего размера
            rough = []
            for cw, ch in sizes:
                cells = {(i + a, j + b) for a in range(cw) for b in range(ch)}
                if not cells <= set(kind) or cells & used:
                    continue
                for k, t in enumerate(self.templates):
                    if (t.cw, t.ch) != (cw, ch):
                        continue
                    st = prep[k][3]
                    th, tw = st.shape[:2]
                    sy, sx = max(0, (y - 6) // 2), max(0, (x - 6) // 2)
                    win = small_screen[sy:sy + th + 6, sx:sx + tw + 6]
                    if win.shape[0] < th or win.shape[1] < tw:
                        continue
                    # без маски: прозрачные места иконки уже залиты цветом фона — так в разы быстрее
                    r = np.nan_to_num(cv2.matchTemplate(win, st, cv2.TM_CCOEFF_NORMED),
                                      nan=0.0, posinf=0.0, neginf=0.0)
                    rough.append((float(r.max()), k, cells))
            if not rough:
                continue
            rough.sort(key=lambda b: -b[0])
            # 2) точное сравнение — только лучшие кандидаты
            best = []
            for _, k, cells in rough[:15]:
                sc, (bx, by) = full_score(k, x, y)
                best.append((sc, k, bx, by, cells))
            if not best:
                continue
            best.sort(key=lambda b: -b[0])
            top = best[0]
            t = self.templates[top[1]]
            second = next((b[0] for b in best[1:] if self.templates[b[1]].entry.get("_art") is None
                           or self.templates[b[1]].entry.get("_art") != t.entry.get("_art")), 0.0)
            if t.cw * t.ch == 1:
                need, margin = (max(self.RED_MIN, 0.68), self.RED_MARGIN) if red else (self.SMALL_MIN, self.SMALL_MARGIN)
            else:
                need, margin = (self.RED_MIN, self.RED_MARGIN) if red else (self.LEFT_MIN, self.LEFT_MARGIN)
            if top[0] >= need and top[0] - second >= margin:
                n_w, n_h = int(round(t.cw * c)), int(round(t.ch * c))
                found.append({"entry": t.entry, "x": top[2], "y": top[3], "w": n_w, "h": n_h,
                              "score": top[0], "rescue": True, "red_rescue": red})
                used |= top[4]
                log.info("Добор (%s): %s (%.2f, следующий %.2f)", "красная" if red else "обычная",
                         t.entry["name"], top[0], second)
            else:
                if len(fails) > 2000:
                    fails.clear()
                fails.add(sig)
        # что так и не узнали — группы соседних клеток (рамка «наведи», чтобы вещь не пропала молча)
        rest = set(kind) - used
        groups = []
        while rest:
            stack, comp = [rest.pop()], set()
            while stack:
                a = stack.pop()
                comp.add(a)
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (a[0] + d[0], a[1] + d[1])
                    if n in rest:
                        rest.discard(n)
                        stack.append(n)
            i0, i1 = min(a for a, _ in comp), max(a for a, _ in comp)
            j0, j1 = min(b for _, b in comp), max(b for _, b in comp)
            # сплошной прямоугольник размером с предмет (до 2x4) — одна рамка; иначе где кончается
            # одна вещь и начинается другая, не видно — рамка на каждую клетку
            gw, gh = i1 - i0 + 1, j1 - j0 + 1
            boxes = ([(i0, j0, gw, gh)] if gw <= 2 and gh <= 4 and len(comp) == gw * gh
                     else [(a, b, 1, 1) for a, b in sorted(comp)])
            for bi, bj, bw, bh in boxes:
                groups.append({"x": int(round(ox + bi * c)), "y": int(round(oy + bj * c)),
                               "w": int(round(bw * c)), "h": int(round(bh * c)),
                               "red": any(kind.get((bi + a, bj + b)) == "red" for a in range(bw) for b in range(bh))})
        self.last_unknown = groups
        return found

    # ---------- предметы, частично закрытые курсором / рамкой выделения ----------
    @staticmethod
    def _tile_score(patch, tpl, mask, tile=None):
        """Сравнение по кусочкам ~полклетки: закрытые кусочки (курсор, значок) не портят результат.
        Режем только саму картинку (без прозрачных полей), чтобы узкие посохи и луки тоже работали."""
        ys, xs = np.where(mask > 0)
        if len(ys) == 0:
            return 0.0
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        tile = tile or max(12, int(min(mask.shape) / 4))
        ny, nx = max(1, round((y1 - y0) / tile)), max(1, round((x1 - x0) / tile))
        sc = []
        for a in range(ny):
            for b in range(nx):
                ty0, ty1 = y0 + a * (y1 - y0) // ny, y0 + (a + 1) * (y1 - y0) // ny
                tx0, tx1 = x0 + b * (x1 - x0) // nx, x0 + (b + 1) * (x1 - x0) // nx
                mk = mask[ty0:ty1, tx0:tx1] > 0
                if mk.sum() < 0.25 * mk.size or mk.sum() < 40:
                    continue
                pp = patch[ty0:ty1, tx0:tx1][mk].astype(np.float32)
                tt = tpl[ty0:ty1, tx0:tx1][mk].astype(np.float32)
                pp -= pp.mean()
                tt -= tt.mean()
                den = float(np.sqrt((pp * pp).sum() * (tt * tt).sum()))
                sc.append(float((pp * tt).sum()) / den if den > 0 else 0.0)
        if len(sc) < 3:
            return 0.0
        sc.sort(reverse=True)
        return float(np.mean(sc[:max(3, int(len(sc) * 0.6))]))

    def _occ_prepare(self, c, bg):
        key = (round(c, 1), bg, "occ")
        if getattr(self, "_occ_key", None) == key:
            return
        f = 0.25
        vecs = {}
        for idx, t in enumerate(self.templates):
            img = composite(t.rgba, (t.cw * c * f, t.ch * c * f), bg).astype(np.float32)
            small = img.ravel()
            small -= small.mean()
            n = np.linalg.norm(small)
            vecs.setdefault((t.cw, t.ch), []).append((idx, small / n if n else small, img.shape[:2]))
        # размер уменьшенного шаблона запоминаем: вырез с экрана должен быть ровно таким же
        self._occ = {k: (np.array([i for i, _, _ in v]), np.stack([vv for _, vv, _ in v]), v[0][2])
                     for k, v in vecs.items()}
        self._occ_full = (self._prepare(range(len(self.templates)), c, bg), self._masks(c))
        self._occ_key = key

    def _score_at(self, screen, idx, x, y, scales=(1.0, 0.96, 0.92)):
        """Лучшее совпадение шаблона idx в клетке (x, y) с учётом небольшого разброса масштаба."""
        full, masks = self._occ_full
        tpl0, mask0 = full[idx], masks[idx]
        h, w = tpl0.shape[:2]
        win = screen[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
        if win.shape[0] < h or win.shape[1] < w:
            return 0.0
        best = 0.0
        for k in scales:
            if k == 1.0:
                tpl, mask = tpl0, mask0
            else:
                ws, hs = max(4, int(round(w * k))), max(4, int(round(h * k)))
                tpl = cv2.resize(tpl0, (ws, hs), interpolation=cv2.INTER_AREA)
                mask = cv2.resize(mask0, (ws, hs), interpolation=cv2.INTER_NEAREST)
            try:
                r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
            except cv2.error:
                r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED)
            best = max(best, float(np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0).max()))
        return best

    def refine_small(self, screen, hits, grid, margin=0.025):
        """Перепроверка маленьких предметов (омены, валюта, свитки саг): они бывают очень похожи.
        Сравниваем с самыми похожими кандидатами; если два почти равны — честно помечаем оба."""
        if not grid:
            return hits
        c = grid["cell"]
        self._occ_prepare(c, self.background(screen))
        if (1, 1) not in self._occ:
            return hits
        ids, mat, (th, tw) = self._occ[(1, 1)]
        small_screen = cv2.resize(screen, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA).astype(np.float32)
        for h in hits:
            if abs(h["w"] - c) > c * 0.3 or abs(h["h"] - c) > c * 0.3:
                continue
            # точка клетки по сетке — все кандидаты сравниваются в одном и том же месте
            x = int(round(grid["ox"] + round((h["x"] - grid["ox"]) / c) * c))
            y = int(round(grid["oy"] + round((h["y"] - grid["oy"]) / c) * c))
            sx, sy = int(round(x * 0.25)), int(round(y * 0.25))
            patch = small_screen[max(0, sy):sy + th, max(0, sx):sx + tw]
            if patch.shape[:2] != (th, tw):
                continue
            v = patch.ravel() - patch.mean()
            nv = np.linalg.norm(v)
            if not nv:
                continue
            sc = mat @ (v / nv)
            cand = {int(ids[k]) for k in np.argsort(sc)[-8:]}
            own = {i for i, t in enumerate(self.templates) if t.entry is h["entry"]}
            cand |= own
            scored = sorted(((self._score_at(screen, i, x, y), i) for i in cand), reverse=True)
            (s1, i1), (s2, i2) = scored[0], (scored[1] if len(scored) > 1 else (0.0, None))
            own_score = max((sc for sc, i in scored if i in own), default=0.0)
            if i1 not in own and s1 > own_score + 0.01:   # другой кандидат явно похожее
                h["entry"], h["score"] = self.templates[i1].entry, s1
            pair = i2 is not None and self._tint_pair(i1, i2)
            # пары «та же картинка, другой цвет» по форме почти не различить — решает только цвет
            if i2 is not None and s1 - s2 < (0.08 if pair else margin) and self.templates[i2].entry is not h["entry"]:
                # картинка почти одна, но у оменов разный цвет искр (Resurgence — бирюзовые,
                # Sinistral Erasure — фиолетовые): решаем по оттенку, иначе честно показываем оба
                n = int(round(c))
                patch_full = screen[max(0, y):y + n, max(0, x):x + n]
                ia = next((i for i in cand if self.templates[i].entry is h["entry"]), i1)
                pick = tint_pick(patch_full, self.templates[ia], self.templates[i2])
                if pick == 1:
                    h["entry"] = self.templates[i2].entry
                elif pick is None:
                    h["alt"] = self.templates[i2].entry   # почти одинаково похожи — покажем оба
                    if pair:                              # искры могут вспыхнуть в следующем кадре
                        g = cv2.cvtColor(patch_full, cv2.COLOR_BGR2GRAY).astype(np.float32)
                        g -= g.mean()
                        nr = np.linalg.norm(g)
                        if nr and patch_full.shape[:2] == (n, n):
                            h["_tint"] = (ia, i2, x, y, n, g / nr)
        return hits

    def _tint_pair(self, ia, ib):
        """Шаблоны одной картинки, но разного цвета искр (омены Resurgence / Sinistral Erasure)?"""
        key = (min(ia, ib), max(ia, ib))
        cache = self.__dict__.setdefault("_tint_cache", {})
        if key not in cache:
            ts = []
            for i in key:
                r = self.templates[i].rgba
                ts.append(tint(r[..., :3], r[..., 3] > 60))
            cache[key] = ts[0] is not None and ts[1] is not None and float(np.linalg.norm(ts[0] - ts[1])) > 0.5
        return cache[key]

    def retint(self, screen, hits):
        """Искры у оменов мерцают — в одном кадре их может не быть. Смотрим на новый кадр:
        решилось по цвету — убираем «или». Возвращает, сколько ещё осталось нерешённых."""
        left = 0
        for h in hits:
            t = h.get("_tint")
            if not t or not h.get("alt"):
                continue
            ia, ib, x, y, n, ref = t
            patch = screen[max(0, y):y + n, max(0, x):x + n]
            if patch.shape[:2] != (n, n):
                left += 1
                continue
            g = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32)
            g -= g.mean()
            nr = np.linalg.norm(g)
            if not nr or float((g / nr * ref).sum()) < 0.85:     # в клетке уже другое (реролл) — не трогаем
                continue
            pick = tint_pick(patch, self.templates[ia], self.templates[ib])
            if pick is None:
                left += 1
                continue
            h["entry"] = self.templates[ia if pick == 0 else ib].entry
            h.pop("alt", None)
            h.pop("_tint", None)
        return left

    def find_occluded(self, screen, grid, hits, thr_tiles=0.74, thr_plain=0.35, budget=None):
        """Ищет предметы в занятых клетках, которые обычный поиск пропустил."""
        t_start = time.time()                         # предел времени — на весь этап, вместе с отбором
        c, ox, oy = grid["cell"], grid["ox"], grid["oy"]
        H, W = screen.shape[:2]
        cols = [i for i in range(-3, int(W / c) + 3) if ox + i * c >= -2 and ox + (i + 1) * c <= W + 2]
        rows = [j for j in range(-3, int(H / c) + 3) if oy + j * c >= -2 and oy + (j + 1) * c <= H + 2]
        pos = lambda i, j: (int(round(ox + i * c)), int(round(oy + j * c)))

        means = {}
        for i in cols:
            for j in rows:
                x, y = pos(i, j)
                cell = screen[max(0, y + 5):max(0, y + int(c) - 5), max(0, x + 5):max(0, x + int(c) - 5)]
                # самый яркий канал: у синего фона предмета синий ~25, у пустой клетки всё ~5
                means[(i, j)] = float(cell.reshape(-1, 3).mean(0).max()) if cell.size else 0.0
        empty = {k for k, v in means.items() if v < 8}
        claimed = set()
        for h in hits:
            i0, j0 = round((h["x"] - ox) / c), round((h["y"] - oy) / c)
            claimed |= {(i0 + a, j0 + b) for a in range(round(h["w"] / c)) for b in range(round(h["h"] / c))}
        # Границы сетки окна: строки, где есть хотя бы 3 пустые клетки, плюс найденные предметы
        good_rows = {j for j in rows if sum((i, j) in empty for i in cols) >= 3} | {j for _, j in claimed}
        if not good_rows:
            return []
        empty_cols = {i for i, j in empty if j in good_rows}
        if not empty_cols and not claimed:
            return []
        # Окно Favours — 12 клеток в ширину, предметы лежат слева, пустые клетки справа
        c1 = max(empty_cols | {i for i, _ in claimed})
        c0 = min([c1 - GRID_COLS + 1] + [i for i, _ in claimed])
        r0, r1 = min(good_rows), max(good_rows)
        free = {(i, j) for (i, j), v in means.items()
                if v >= 12 and r0 <= j <= r1 and c0 <= i <= c1 and (i, j) not in claimed}
        if not free:
            return []

        self._occ_prepare(c, self.background(screen))
        small_screen = cv2.resize(screen, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA).astype(np.float32)
        full, masks = self._occ_full

        cands = []
        for (cw, ch), (ids, mat, (th, tw)) in self._occ.items():
            for (i, j) in free:
                if not all((i + a, j + b) in free for a in range(cw) for b in range(ch)):
                    continue
                x, y = pos(i, j)
                sx, sy = int(round(x * 0.25)), int(round(y * 0.25))
                patch = small_screen[max(0, sy):sy + th, max(0, sx):sx + tw]
                if patch.shape[:2] != (th, tw):
                    continue
                v = patch.ravel() - patch.mean()
                nv = np.linalg.norm(v)
                if not nv:
                    continue
                sc = mat @ (v / nv)
                top = 12 if cw * ch <= 1 else 5  # омены похожи друг на друга — берём больше вариантов
                for k in np.argsort(sc)[-top:]:
                    cands.append((float(sc[k]), int(ids[k]), i, j))

        found = []
        plains = {}                                    # (клетка, размер) -> [(сходство, находка)]
        sockets = {}                                   # (клетка, размер) -> (маска гнёзд на win, их число)
        # Точная проверка дорогая (маска, несколько масштабов). Самые похожие по грубому сравнению — первыми,
        # и не дольше budget секунд (если задан): незнакомые вещи (обычные базы без цены) иначе съедают секунды впустую
        seen, order = set(), []
        for sc_, idx, i, j in sorted(cands, key=lambda c: -c[0]):
            if (idx, i, j) not in seen:
                seen.add((idx, i, j))
                order.append((idx, i, j))
        t_end = t_start + (budget if budget else 1e9)
        for n_c, (idx, i, j) in enumerate(order):
            if n_c % 4 == 0 and time.time() > t_end:
                break
            tpl0, mask0 = full[idx], masks[idx]
            h, w = tpl0.shape[:2]
            x, y = pos(i, j)
            win = screen[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
            if win.shape[0] < h or win.shape[1] < w:
                continue
            # маленькие предметы (омены, валюта) пробуем и чуть мельче: при другом разрешении или
            # масштабе интерфейса картинка в клетке бывает на несколько процентов меньше
            t = self.templates[idx]
            best = None
            for k in ((1.0, 0.98, 0.96, 0.94, 0.92) if t.cw * t.ch == 1 else (1.0,) + SCALES[:3]):
                if k == 1.0:
                    tpl, mask = tpl0, mask0
                else:
                    # другие масштабы — только если картинка хоть немного похожа: экономит секунды
                    # (маленькие омены в уменьшенном масштабе с первого взгляда похожи слабее — порог ниже)
                    if best[0] < (0.45 if t.cw * t.ch > 1 else 0.25):
                        break
                    tpl, mask = self._scaled(("occ", idx), tpl0, mask0, k)
                try:
                    r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
                except cv2.error:
                    r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED)
                r = np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0)
                _, plain, _, (dx, dy) = cv2.minMaxLoc(r)
                if best is None or plain > best[0]:
                    best = (plain, dx, dy, tpl, mask)
            plain, dx, dy, tpl, mask = best
            th, tw = tpl.shape[:2]
            gkey = (i, j, t.cw, t.ch)
            n_sock = 0
            if t.cw * t.ch >= 2:
                # гнёзда (дырки) закрывают часть картинки: сравниваем ещё раз без них — для всех
                # вариантов в этой клетке одинаково, так что честно
                if gkey not in sockets:
                    sockets[gkey] = self.find_sockets(win, c)
                smask, n_sock = sockets[gkey]
                if n_sock:
                    m2 = mask.copy()
                    m2[smask[dy:dy + th, dx:dx + tw]] = 0
                    if np.count_nonzero(m2) > 0.4 * np.count_nonzero(mask):
                        r2 = cv2.matchTemplate(win[dy:dy + th, dx:dx + tw], tpl, cv2.TM_CCOEFF_NORMED, mask=m2)
                        plain = max(plain, float(np.nan_to_num(r2).max()))
                        mask = m2
            grouped = t.cw * t.ch >= (2 if n_sock else 4)
            if plain < thr_plain and not grouped:
                continue
            tiles = self._tile_score(win[dy:dy + th, dx:dx + tw], tpl, mask)
            if grouped:
                plains.setdefault(gkey, []).append((max(plain, tiles), None, n_sock))
            if plain < thr_plain:
                continue
            # тонкие картинки (посохи, луки) режутся на слишком мало кусочков — тогда
            # засчитываем полное сравнение по маске, но со строгим порогом
            score = max(tiles, plain if plain >= 0.8 else 0.0)
            hit = {"score": score, "x": max(0, x - 3) + dx - (w - tw) // 2,
                   "y": max(0, y - 3) + dy - (h - th) // 2,
                   "w": w, "h": h, "entry": t.entry, "occluded": True}
            if score >= thr_tiles:
                found.append(hit)
            elif grouped:
                plains[gkey][-1] = (max(plain, tiles), hit, n_sock)
        # Крупный предмет, у которого в игре есть то, чего нет на иконке (гнёзда-дырки, руны),
        # не дотягивает до порога. Но если один вариант явно лучше всех остальных — это он.
        # Во второе место идут все проверенные варианты, даже совсем непохожие, — иначе отрыв завышен.
        for group in plains.values():
            group.sort(key=lambda g: -g[0])
            best, hit, n_sock = group[0]
            if hit is None:
                continue
            second = group[1][0] if len(group) > 1 else 0.0
            # (красный фон «не хватает трибьюта» тоже немного сбивает цвета — для явного лидера порог ниже)
            ok = (best >= 0.72 and best - second >= 0.2) or (best >= 0.68 and best - second >= 0.25)
            # нашли гнёзда: картинка закрыта сильнее, верим явному лидеру и при меньшем сходстве
            if n_sock and best >= 0.4 and best - second >= 0.2:
                ok = True
            if ok:
                hit["score"] = best
                hit["guess"] = best < 0.74          # узнан «по отрыву от остальных», а не по сходству — с «?»
                found.append(hit)
        return self._nms(found)

    def drop_fragments(self, screen, grid, hits, min_score=0.86):
        """Убирает ложные «маленькие» находки на куске большого предмета. Посох или шлем, который не
        узнали целиком, режется на клетки — и в одной из них случайно «находится» омен или амулет
        (так получился «джекпот 3.1 div» на клетке посоха). Признак: у находки 1×1 у края клетки,
        где у иконки пусто (фон), на экране нарисовано что-то ещё — картинка продолжается в соседнюю
        клетку, которую не узнал никто. У настоящего кольца или омена у краёв клетки только фон."""
        c, ox, oy = grid["cell"], grid["ox"], grid["oy"]
        H, W = screen.shape[:2]
        idx_of = {id(t.entry): k for k, t in enumerate(self.templates)}

        def cell_of(h):
            return round((h["x"] - ox) / c), round((h["y"] - oy) / c)

        claimed = set()
        for h in hits:
            i0, j0 = cell_of(h)
            claimed |= {(i0 + a, j0 + b) for a in range(max(1, round(h["w"] / c)))
                        for b in range(max(1, round(h["h"] / c)))}

        def occupied(i, j):
            x, y = int(round(ox + i * c)), int(round(oy + j * c))
            if x < 0 or y < 0 or x + c > W or y + c > H:
                return False
            cell = screen[y + 5:y + int(c) - 5, x + 5:x + int(c) - 5]
            return bool(cell.size) and float(cell.reshape(-1, 3).mean(0).max()) >= 12

        def art_beyond_icon(h, side):
            """Доля пикселей у края `side`, где у иконки фон, а на экране — не фон."""
            k = idx_of.get(id(h["entry"]))
            if k is None:
                return 0.0
            t = self.templates[k]
            mk = cv2.resize(t.rgba[:, :, 3], (h["w"], h["h"]), interpolation=cv2.INTER_AREA) > 60
            win = screen[h["y"]:h["y"] + h["h"], h["x"]:h["x"] + h["w"]]
            if win.shape[:2] != mk.shape or win.size == 0:
                return 0.0
            bgpx = win[~mk]
            if len(bgpx) < 30:
                return 0.0
            bg = np.median(bgpx.reshape(-1, 3), axis=0)
            b = max(3, int(h["w"] * 0.1))               # полоса у края, ~5 px
            band = {(1, 0): np.s_[:, -b:], (-1, 0): np.s_[:, :b], (0, 1): np.s_[-b:, :], (0, -1): np.s_[:b, :]}[side]
            wb, mb = win[band], mk[band]
            free = ~mb
            if free.sum() < 0.5 * mb.size:               # у иконки здесь самой есть картинка — не судим
                return 0.0
            diff = np.abs(wb.astype(np.int16) - bg.astype(np.int16)).max(axis=2)
            return float((diff[free] > 30).mean())

        out = []
        for h in hits:
            small = round(h["w"] / c) <= 1 and round(h["h"] / c) <= 1
            if small and not h.get("deferred") and h.get("score", 1.0) < min_score:
                i, j = cell_of(h)
                if any((i + a, j + b) not in claimed and occupied(i + a, j + b)
                       and art_beyond_icon(h, (a, b)) > 0.3
                       for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    continue
            out.append(h)
        return out

    # ---------- отложенные предметы ----------
    # Отложенный (deferred) предмет игра рисует в ОДНОЙ клетке: вся картинка вещи вписана в квадрат
    # с сохранением пропорций, обесцвечена, в светлой квадратной рамке и со знаком ритуала в правом
    # нижнем углу. Узнаём клетку по знаку, а вещь — сравнивая с уменьшенными серыми картинками базы.
    DEFER_SIGIL_CELL = 52.64          # размер клетки, на которой снят образец знака
    DEFER_SIGIL_MIN = 0.72            # у обычных клеток знак «находится» не выше ~0.56

    def _sigil(self):
        if not hasattr(self, "_sigil_img"):
            from paths import RES_DIR
            img = cv2.imread(str(RES_DIR / "anchor_deferred.png"))
            self._sigil_img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img is not None else None
        return self._sigil_img

    def _defer_thumbs(self, n):
        """Серые уменьшенные картинки всех вещей базы, вписанные в квадрат n×n (как рисует игра)."""
        key = int(n)
        if getattr(self, "_dthumb_key", None) == key:
            return self._dthumbs
        out = []
        for idx, t in enumerate(self.templates):
            h, w = t.rgba.shape[:2]
            k = n / max(h, w)
            tw, th = max(4, int(round(w * k))), max(4, int(round(h * k)))
            r = cv2.resize(t.rgba, (tw, th), interpolation=cv2.INTER_AREA)
            a = r[:, :, 3].astype(np.float32) / 255.0
            g = cv2.cvtColor(r[:, :, :3], cv2.COLOR_BGR2GRAY).astype(np.float32)
            g = g * a + 18 * (1 - a)                       # тёмный фон клетки
            mask = (a > 0.25).astype(np.uint8)
            if mask.sum() < 30:
                continue
            out.append((idx, g, mask))
        self._dthumb_key, self._dthumbs = key, out
        return out

    def find_deferred(self, screen, grid, hits):
        """Отложенные предметы. Возвращает (находки как у скана, клетки отложенных вещей без совпадения)."""
        sig = self._sigil()
        if sig is None or not grid:
            return [], []
        c = grid["cell"]
        n = int(round(c))
        k = c / self.DEFER_SIGIL_CELL
        st = cv2.resize(sig, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
        H, W = gray.shape
        taken = [(h["x"], h["y"], h["x"] + h["w"], h["y"] + h["h"]) for h in hits]
        found, unknown = [], []
        inset = int(round(c * 0.13))                       # внутри светлой рамки
        box = n - 2 * inset
        thumbs = None
        for j in range(-1, 12):
            for i in range(-1, 14):
                x, y = int(round(grid["ox"] + i * c)), int(round(grid["oy"] + j * c))
                if x < 0 or y < 0 or x + n > W or y + n > H:
                    continue
                cx, cy = x + n / 2, y + n / 2
                if any(a <= cx <= b and t <= cy <= d for a, t, b, d in taken):
                    continue
                q = gray[y + int(c * 0.45):y + n + 2, x + int(c * 0.45):x + n + 2]
                if q.std() < 6 or q.shape[0] < st.shape[0] + 2 or q.shape[1] < st.shape[1] + 2:
                    continue
                if float(cv2.matchTemplate(q, st, cv2.TM_CCOEFF_NORMED).max()) < self.DEFER_SIGIL_MIN:
                    continue
                # клетка отложенного предмета — какая это вещь?
                if thumbs is None:
                    thumbs = self._defer_thumbs(box)
                cell = gray[y:y + n, x:x + n].astype(np.float32)
                # знак в углу не сравниваем
                corner = int(c * 0.5)
                scores = []
                for idx, g, mask in thumbs:
                    th, tw = g.shape
                    ox0, oy0 = (n - tw) // 2, (n - th) // 2
                    m = mask.copy()
                    yy0, xx0 = max(0, corner - oy0), max(0, corner - ox0)
                    if yy0 < th and xx0 < tw:
                        m[yy0:, xx0:] = 0
                    if m.sum() < 30:
                        continue
                    pad = 3
                    a0, b0 = max(0, oy0 - pad), max(0, ox0 - pad)
                    win = cell[a0:oy0 + th + pad, b0:ox0 + tw + pad]
                    if win.shape[0] < th or win.shape[1] < tw:
                        continue
                    r = cv2.matchTemplate(win, g, cv2.TM_CCOEFF_NORMED, mask=m)
                    scores.append((float(np.nan_to_num(r, nan=0, posinf=0, neginf=0).max()), idx))
                scores.sort(reverse=True)
                best = scores[0] if scores else (0.0, -1)
                second = scores[1][0] if len(scores) > 1 else 0.0
                # пороги подобраны на опыте: свои вещи ~0.98, чужие — до 0.9, но тогда без отрыва от второй
                if best[0] >= 0.8 and best[0] - second >= 0.15:
                    t = self.templates[best[1]]
                    found.append({"entry": t.entry, "x": x, "y": y, "w": n, "h": n,
                                  "score": best[0], "deferred": True})
                else:
                    unknown.append({"x": x, "y": y, "w": n, "h": n, "deferred": True})
                taken.append((x, y, x + n, y + n))
        return found, unknown

    @staticmethod
    def find_sockets(region, c):
        """Гнёзда (дырки) на предмете: тёмный круг с металлическим ободком, радиус ~29% клетки.
        Возвращает маску (True — пиксели гнезда, их не сравниваем) и число гнёзд."""
        r0 = 15.3 * c / 52.66
        H, W = region.shape[:2]
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
        circles = cv2.HoughCircles(cv2.GaussianBlur(gray, (3, 3), 0), cv2.HOUGH_GRADIENT, dp=1,
                                   minDist=max(4, r0 * 0.5), param1=50, param2=9,
                                   minRadius=int(r0 * 0.8), maxRadius=int(r0 * 1.2) + 1)
        mask = np.zeros((H, W), bool)
        if circles is None:
            return mask, 0
        g = gray.astype(np.float32)
        R = int(r0 * 1.35) + 4
        yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
        dist = np.sqrt(xx ** 2 + yy ** 2)
        ring_id = dist.astype(int).ravel()
        sector = (((np.arctan2(yy, xx) + np.pi) / (np.pi / 4)).astype(int) % 8).ravel()
        lo, hi = int(r0 * 0.85), int(r0 * 1.15) + 1
        found = []
        for cx0, cy0, _ in circles[0][:40]:
            best = None
            for ddx in (-1, 0, 1):
                for ddy in (-1, 0, 1):
                    cx, cy = int(round(cx0)) + ddx, int(round(cy0)) + ddy
                    if cx - R < 0 or cy - R < 0 or cx + R + 1 > W or cy + R + 1 > H:
                        continue
                    sub = g[cy - R:cy + R + 1, cx - R:cx + R + 1].ravel()
                    cnt = np.bincount(ring_id, minlength=2 * R)
                    prof = np.bincount(ring_id, sub, minlength=2 * R) / np.maximum(cnt, 1)
                    rr = lo + int(np.argmax(prof[lo:hi]))
                    ring = prof[rr]
                    inner = sub[dist.ravel() <= rr * 0.65].mean()
                    outer = prof[rr + 2:rr + 5].mean()
                    band = (ring_id >= rr - 1) & (ring_id <= rr + 1)
                    sec = np.bincount(sector[band], sub[band], minlength=8) / np.maximum(
                        np.bincount(sector[band], minlength=8), 1)
                    sc = min(ring - inner, (ring - outer) * 2, sec.min() - inner)
                    if best is None or sc > best[0]:
                        best = (sc, cx, cy, rr + 0.5, ring, inner, outer, sec.min())
            if best is None:
                continue
            _, cx, cy, r, ring, inner, outer, smin = best
            if (ring - inner >= 12 and ring - outer >= 4 and inner <= 32 and smin >= inner + 6
                    and all((cx - a) ** 2 + (cy - b) ** 2 > (r0 * 1.2) ** 2 for a, b in found)):
                found.append((cx, cy))
                Y, X = np.ogrid[:H, :W]
                mask |= (X - cx) ** 2 + (Y - cy) ** 2 <= (r + 2) ** 2
        return mask, len(found)

    @staticmethod
    def _nms(hits):
        hits.sort(key=lambda r: r["score"], reverse=True)
        kept = []
        for r in hits:
            ok = True
            for k in kept:
                ix = max(0, min(r["x"] + r["w"], k["x"] + k["w"]) - max(r["x"], k["x"]))
                iy = max(0, min(r["y"] + r["h"], k["y"] + k["h"]) - max(r["y"], k["y"]))
                inter = ix * iy
                if inter / min(r["w"] * r["h"], k["w"] * k["h"]) > 0.4:
                    ok = False
                    break
            if ok:
                kept.append(r)
        return kept
