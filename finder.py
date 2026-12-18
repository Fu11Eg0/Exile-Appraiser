"""Автопоиск окна награды ритуала (Favours) на экране — без ручного выбора области.

Ищем метки, которые одинаковы в клиенте на любом языке: кнопку реролла, замок (песочные часы)
и череп у счётчика трибьюта (образцы сняты на экране высотой 1079 px). Окно засчитывается, только
если хотя бы две метки стоят точно на своих местах друг относительно друга; потом проверяем сетку 12x10.
Заголовок окна не используем: на каждом языке он свой.
"""
import logging

import cv2
import numpy as np

log = logging.getLogger("finder")
from paths import RES_DIR
REF_H = 1079.0                  # высота экрана, на котором снят образец
CELL = 52.66                    # клетка на экране образца
COLS, ROWS = 12, 10
# Опорные картинки и где от них начинается сетка (в пикселях образца).
# Только то, что не зависит от языка игры: кнопки и череп трибьюта.
ANCHORS = [
    ("anchor_defer.png", -525, 76),      # песочные часы «отложить»
    ("anchor_skull.png", -217, 65),      # череп у счётчика трибьюта
    ("anchor_reroll.png", -49, 76),      # кнопка реролла (бывает красной или серой)
]
_tpls = None


def _templates():
    global _tpls
    if _tpls is None:
        _tpls = []
        for name, dx, dy in ANCHORS:
            img = cv2.imread(str(RES_DIR / name))
            if img is not None:
                _tpls.append((name, cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), dx, dy))
    return _tpls


# Порог «метка на своём месте» для каждой опорной картинки (сравнение в точке, где она должна быть)
CONFIRM = {"anchor_defer.png": 0.6, "anchor_skull.png": 0.6,
           "anchor_reroll.png": 0.55}
PAIR = ("anchor_defer.png", "anchor_reroll.png")   # замок (песочные часы) + реролл — по краям счётчика трибьюта


def _peaks(gray, tpl, s0, f, n=3):
    """Несколько лучших мест для опорной картинки по всему экрану (разные масштабы)."""
    out = []
    for k in (0.9, 0.95, 1.0, 1.05, 1.1):
        s = s0 * k
        t = cv2.resize(tpl, None, fx=s * f, fy=s * f, interpolation=cv2.INTER_AREA)
        if t.shape[0] < 6 or t.shape[0] >= gray.shape[0] or t.shape[1] >= gray.shape[1]:
            continue
        res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
        for _ in range(n):
            _, score, _, loc = cv2.minMaxLoc(res)
            if score < 0.45:
                break
            out.append((score, loc, s))
            x, y = loc
            res[max(0, y - t.shape[0] // 2):y + t.shape[0] // 2 + 1,
                max(0, x - t.shape[1] // 2):x + t.shape[1] // 2 + 1] = -1
    out.sort(key=lambda t: -t[0])
    return out[:n]


def _locate(gray, tpl, s0, f):
    """Лучшее место для опорной картинки: (сходство, (x, y), масштаб) — для самопроверки."""
    p = _peaks(gray, tpl, s0, f, 1)
    return p[0] if p else (0.0, None, None)


def _check_local(gray, tpl, s, f, ex, ey, rad):
    """Сходство картинки в окрестности того места, где она должна быть: (сходство, x, y, масштаб)."""
    best = (0.0, ex, ey, s)
    for k in (0.97, 1.0, 1.03):
        t = cv2.resize(tpl, None, fx=s * k * f, fy=s * k * f, interpolation=cv2.INTER_AREA)
        x0, y0 = int(ex - rad), int(ey - rad)
        if x0 < 0 or y0 < 0:
            continue
        win = gray[y0:y0 + t.shape[0] + 2 * rad, x0:x0 + t.shape[1] + 2 * rad]
        if win.shape[0] < t.shape[0] or win.shape[1] < t.shape[1] or t.shape[0] < 6:
            continue
        res = cv2.matchTemplate(win, t, cv2.TM_CCOEFF_NORMED)
        _, sc, _, (lx, ly) = cv2.minMaxLoc(res)
        if sc > best[0]:
            best = (sc, x0 + lx, y0 + ly, s * k)
    return best


def _verify(gray, tpls, gx, gy, s, f):
    """Проверяет гипотезу «сетка начинается в (gx, gy) при масштабе s»: какие метки стоят на своих местах.
    Возвращает (подтверждённые метки, уточнённое начало сетки, масштаб)."""
    rad = max(4, int(CELL * s * f * 0.3))
    ok = {}
    for name, tpl, dx, dy in tpls:
        ex, ey = (gx - dx * s) * f, (gy - dy * s) * f
        sc, x, y, ss = _check_local(gray, tpl, s, f, ex, ey, rad)
        if sc >= CONFIRM.get(name, 0.6):
            ok[name] = (sc, x / f + dx * ss, y / f + dy * ss, ss)
    if not ok:
        return ok, gx, gy, s
    # начало сетки — по меткам рядом с ней (у дальних меток ошибка масштаба сильнее сдвигает точку)
    near = [v for n, v in ok.items() if n != "anchor_defer.png"] or list(ok.values())
    gx = float(np.median([v[1] for v in near]))
    gy = float(np.median([v[2] for v in near]))
    return ok, gx, gy, float(np.median([v[3] for v in ok.values()]))


def _accept(ok):
    """Окно ритуала — только если сходятся хотя бы две метки из трёх (обычно реролл + замок)."""
    return len(ok) >= 2


def find(screen_bgr, matcher=None):
    """screen_bgr — снимок всего монитора. Возвращает [x, y, w, h] области или None."""
    H = screen_bgr.shape[0]
    s0 = H / REF_H
    f = 0.5                                                     # ищем на уменьшенной копии — быстро
    gray = cv2.cvtColor(cv2.resize(screen_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY)
    tpls = _templates()
    hyps = []
    for name, tpl, dx, dy in tpls:
        for score, loc, s in _peaks(gray, tpl, s0, f):
            hyps.append((score, name, loc[0] / f + dx * s, loc[1] / f + dy * s, s))
    hyps.sort(key=lambda t: -t[0])
    tried, best_marks = set(), 0
    for score, name, gx, gy, s in hyps:
        key = (int(gx // (CELL * s * 0.5)), int(gy // (CELL * s * 0.5)))
        if key in tried:
            continue
        tried.add(key)
        ok, gx, gy, s = _verify(gray, tpls, gx, gy, s, f)
        best_marks = max(best_marks, len(ok))
        if not _accept(ok):
            continue
        cell = CELL * s
        pad = int(cell * 0.4)
        x, y = max(0, int(gx - pad)), max(0, int(gy - pad))
        w = min(int(COLS * cell + 2 * pad), screen_bgr.shape[1] - x)
        h = min(int(ROWS * cell + 2 * pad), screen_bgr.shape[0] - y)
        if w < cell * 4 or h < cell * 4:
            continue
        if matcher is not None:                                 # и сетка клеток правда есть
            g = matcher.grid(screen_bgr[y:y + h, x:x + w], cell)
            if not g or g["strength"] < 0.2 or abs(g["cell"] - cell) > cell * 0.12:
                continue
        log.info("Окно ритуала найдено: метки %s, клетка %.1f px",
                 ", ".join(f"{n.split('.')[0].replace('anchor_', '')} {v[0]:.2f}" for n, v in ok.items()), cell)
        return [x, y, w, h]
    log.info("Окно ритуала не найдено (лучшее совпадение %.2f, меток на месте: %d)",
             hyps[0][0] if hyps else 0, best_marks)
    return None


def confirm(crop_bgr, gx, gy, s):
    """Это окно ритуала? Проверяем метки (реролл, замок, череп трибьюта) там, где они должны стоять
    над сеткой, начало которой (gx, gy) внутри crop_bgr, при масштабе s. У торговца, тайника и других
    окон с такой же сеткой этих меток нет. Сетка может быть известна с ошибкой на клетку — пробуем
    соседние положения. Возвращает (да/нет, уточнённые gx, gy)."""
    f = 0.5
    gray = cv2.cvtColor(cv2.resize(crop_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY)
    tpls = _templates()
    c = CELL * s
    for dy in (0, -1, 1):
        for dx in (0, -1, 1):
            ok, x, y, _ = _verify(gray, tpls, gx + dx * c, gy + dy * c, s, f)
            if _accept(ok):
                return True, x, y
    return False, gx, gy
