"""Число предметов в стопке — цифры в левом верхнем углу клетки (как «1» у омена или «5» у валюты).

Читаем встроенным распознаванием текста Windows (Windows.Media.Ocr): работает без интернета
и без установки сторонних программ. Если распознавание недоступно — считаем, что в стопке 1 штука.
"""
import asyncio
import logging
import re
import sys

import cv2
import numpy as np

log = logging.getLogger("stack")
_engine = None
_failed = False


def prepare(cell_bgr):
    """Вырезает угол клетки с числом и делает чёрные цифры на белом фоне, крупно.
    Возвращает картинку или None, если в углу нет похожего на цифры текста."""
    h, w = cell_bgr.shape[:2]
    corner = cell_bgr[1:max(4, int(h * 0.36)), 1:max(4, int(w * 0.62))]
    if corner.size == 0:
        return None
    hsv = cv2.cvtColor(corner, cv2.COLOR_BGR2HSV)
    # цифры в игре светлые и почти без цвета (белые/серые с тёмной обводкой)
    mask = ((hsv[:, :, 2] > 165) & (hsv[:, :, 1] < 70)).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros_like(mask)
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        # цифра: небольшая, вытянута по высоте, не касается низа угла (там уже картинка предмета)
        if 3 <= area <= corner.size and ch >= 0.18 * corner.shape[0] and cw <= ch * 1.6 and y + ch < corner.shape[0] - 1:
            keep[labels == i] = 1
    if keep.sum() < 6:
        return None
    ys, xs = np.where(keep)
    keep = keep[max(0, ys.min() - 1):ys.max() + 2, max(0, xs.min() - 1):xs.max() + 2]
    img = (1 - keep) * 255                       # чёрные цифры на белом
    img = cv2.resize(img.astype(np.uint8), None, fx=5, fy=5, interpolation=cv2.INTER_NEAREST)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    return cv2.copyMakeBorder(img, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)


def _get_engine():
    global _engine, _failed
    if _engine is not None or _failed:
        return _engine
    if sys.platform != "win32":
        _failed = True
        return None
    try:
        from winrt.windows.media.ocr import OcrEngine
        _engine = OcrEngine.try_create_from_user_profile_languages()
        if _engine is None:
            from winrt.windows.globalization import Language
            _engine = OcrEngine.try_create_from_language(Language("en-US"))
    except Exception as e:
        log.info("Распознавание текста Windows недоступно (%s) — количество в стопке не читаю", e)
        _engine = None
    if _engine is None:
        _failed = True
    return _engine


def _ocr(gray) -> str:
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter
    engine = _get_engine()
    if engine is None:
        return ""
    bgra = np.ascontiguousarray(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGRA))
    h, w = bgra.shape[:2]
    try:   # winrt 2.x+: картинку можно передать прямо байтами
        bmp = SoftwareBitmap.create_copy_from_buffer(bgra.tobytes(), BitmapPixelFormat.BGRA8, w, h,
                                                     BitmapAlphaMode.PREMULTIPLIED)
    except TypeError:
        dw = DataWriter()
        dw.write_bytes(bgra.tobytes())
        bmp = SoftwareBitmap.create_copy_from_buffer(dw.detach_buffer(), BitmapPixelFormat.BGRA8, w, h,
                                                     BitmapAlphaMode.PREMULTIPLIED)

    async def run():
        return await engine.recognize_async(bmp)

    return asyncio.run(run()).text or ""


def read_count(cell_bgr):
    """Возвращает число в стопке (2…5000) или None, если числа нет / оно 1 / не прочиталось."""
    img = prepare(cell_bgr)
    if img is None or _failed and _engine is None:
        return None
    try:
        text = _ocr(img)
    except Exception as e:
        log.debug("OCR: %s", e)
        return None
    # частые ошибки распознавания похожих символов
    text = text.translate(str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8"}))
    digits = re.sub(r"\D", "", text)
    if not digits:
        return None
    n = int(digits[:4])
    return n if 2 <= n <= 5000 else None


def available() -> bool:
    """Работает ли распознавание чисел (Windows 10+ с компонентом распознавания текста)."""
    try:
        return _get_engine() is not None
    except Exception:
        return False
