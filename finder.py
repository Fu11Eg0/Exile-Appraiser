"""Автопоиск окна награды ритуала (Favours) на экране — без ручного выбора области.

Ищем золотой заголовок «FAVOURS» (образец — favours_header.png, снят на экране высотой 1079 px),
от него отсчитываем сетку 12x10 и уточняем её по линиям клеток.
"""
import logging
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger("finder")
from paths import RES_DIR
REF_H = 1079.0                  # высота экрана, на котором снят образец
GRID_DX, GRID_DY = -200, 127    # левый верхний угол сетки относительно заголовка (в пикселях образца)
CELL = 52.66                    # клетка на экране образца
COLS, ROWS = 12, 10
# Опорные картинки и где от них начинается сетка (в пикселях образца).
# Заголовок «FAVOURS» есть только в английском клиенте, а кнопки и череп трибьюта —
# во всех языках, поэтому окно находится на любом языке игры.
ANCHORS = [
    ("favours_header.png", -200, 127),   # заголовок (английский клиент)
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


def _locate(gray, tpl, s0, f):
    best = (0.0, None, None)
    for k in (0.9, 0.95, 1.0, 1.05, 1.1):
        s = s0 * k
        t = cv2.resize(tpl, None, fx=s * f, fy=s * f, interpolation=cv2.INTER_AREA)
        if t.shape[0] < 6 or t.shape[0] >= gray.shape[0] or t.shape[1] >= gray.shape[1]:
            continue
        res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score > best[0]:
            best = (score, loc, s)
    return best


def find(screen_bgr, matcher=None):
    """screen_bgr — снимок всего монитора. Возвращает [x, y, w, h] области или None."""
    H = screen_bgr.shape[0]
    s0 = H / REF_H
    f = 0.5                                                     # ищем на уменьшенной копии — быстро
    gray = cv2.cvtColor(cv2.resize(screen_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY)
    tried = []
    for name, tpl, dx, dy in _templates():
        score, loc, s = _locate(gray, tpl, s0, f)
        tried.append((score, name, loc, s, dx, dy))
    for score, name, loc, s, dx, dy in sorted(tried, key=lambda t: -t[0]):
        if score < 0.55 or loc is None:
            break
        cell = CELL * s
        gx, gy = loc[0] / f + dx * s, loc[1] / f + dy * s
        pad = int(cell * 0.4)
        x, y = max(0, int(gx - pad)), max(0, int(gy - pad))
        w = min(int(COLS * cell + 2 * pad), screen_bgr.shape[1] - x)
        h = min(int(ROWS * cell + 2 * pad), screen_bgr.shape[0] - y)
        if w < cell * 4 or h < cell * 4:
            continue
        if matcher is not None:                                 # проверяем, что там правда сетка
            g = matcher.grid(screen_bgr[y:y + h, x:x + w], cell)
            if not g or g["strength"] < 0.2:
                continue
        log.info("Окно ритуала найдено по «%s» (%.2f), клетка %.1f px", name, score, cell)
        return [x, y, w, h]
    log.info("Окно ритуала не найдено (лучшее совпадение %.2f)", max((t[0] for t in tried), default=0))
    return None
