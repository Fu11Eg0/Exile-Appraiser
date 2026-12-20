"""Римская цифра уровня внизу иконки валюты (I / II / III у обычного, Greater и Perfect орба).
У poe.ninja и трейда картинка у всех трёх одна и та же, цифру рисует только сама игра.

count(cell_bgr) → 1, 2, 3 или None, если уверенно найти цифру не вышло (тогда остаётся диапазон).
Цифра — белая надпись в правом нижнем углу клетки (замерено по записи игры: «II» у синих орбов). Внутри неё считаем вертикальные штрихи (стойки):
засечки сверху и снизу у шрифта игры могут склеивать «II» в одно пятно, поэтому считаем
по столбцам, а не по отдельным пятнам."""
import cv2
import numpy as np


def _mask(band):
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2].astype(np.int16)
    sat = hsv[:, :, 1]
    w = band.shape[1]
    local = cv2.blur(v, (max(3, w // 6) | 1, 3))
    # надпись светлее фона вокруг (у цифр игры тёмная обводка), белая или золотистая
    # белая (не цветная — синие и золотые блики самой картинки отсекаются по насыщенности)
    return ((v >= 165) & (sat <= 80) & (v - local >= 20)).astype(np.uint8)


def _stems(m):
    """Число вертикальных стоек в пятне надписи (m — маска её рамки)."""
    h = m.shape[0]
    cov = m.sum(0) / float(h)
    on = cov >= 0.6
    runs, k = [], 0
    while k < len(on):
        if on[k]:
            j = k
            while j < len(on) and on[j]:
                j += 1
            runs.append((k, j))
            k = j
        else:
            k += 1
    return runs


def count(cell_bgr):
    if cell_bgr is None or cell_bgr.size == 0:
        return None
    H, W = cell_bgr.shape[:2]
    if H < 30 or W < 30:
        return None
    y0, x0 = int(H * 0.52), int(W * 0.55)
    band = cell_bgr[y0:H - max(1, H // 40), x0:W - max(1, W // 40)]
    bh, bw = band.shape[:2]
    m = _mask(band)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    # пятна, похожие на часть надписи: высокие, не во всю ширину
    parts = [k for k in range(1, n) if st[k][3] >= bh * 0.35 and st[k][2] <= bw * 0.6]
    if not parts or len(parts) > 3:
        return None
    xs0 = min(st[k][0] for k in parts)
    xs1 = max(st[k][0] + st[k][2] for k in parts)
    ys0 = min(st[k][1] for k in parts)
    ys1 = max(st[k][1] + st[k][3] for k in parts)
    th = ys1 - ys0
    # всё остальное светлое внутри рамки надписи — тоже часть цифры (засечки и т.п.)
    box = m[ys0:ys1, xs0:xs1].copy()
    keep = np.isin(lab[ys0:ys1, xs0:xs1], parts)
    box[~keep] = 0
    stems = _stems(box)
    if not 1 <= len(stems) <= 3:
        return None
    sw = [b - a for a, b in stems]
    if max(sw) > max(3, th * 0.32) or max(sw) > 2.2 * max(1, min(sw)):   # стойки тонкие и одинаковые
        return None
    if (xs1 - xs0) > th * 1.6:                                          # «III» не шире ~1.5 высоты
        return None
    if xs1 < bw * 0.6 or th < bh * 0.25:                                # цифра прижата к правому краю
        return None
    return len(stems)
