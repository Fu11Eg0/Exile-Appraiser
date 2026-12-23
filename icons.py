"""Маленькие линейные иконки для меню панели (рисуются Pillow — одинаково на любой Windows)."""
import math
from functools import lru_cache

from PIL import Image, ImageDraw

S = 160          # холст для рисования; уменьшается до нужного размера со сглаживанием
W = 12           # толщина линий на холсте


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def _home(d, c):
    d.line([(24, 76), (80, 26), (136, 76)], fill=c, width=W, joint="curve")
    d.line([(42, 64), (42, 134), (118, 134), (118, 64)], fill=c, width=W, joint="curve")
    d.rectangle((68, 96, 92, 134), outline=c, width=W)


def _prices(d, c):   # ценник
    d.polygon([(30, 30), (88, 30), (138, 80), (88, 130), (30, 72)], outline=c, width=W)
    d.ellipse((52, 46, 72, 66), outline=c, width=W - 2)


def _keys(d, c):     # клавиатура
    d.rounded_rectangle((16, 42, 144, 122), 16, outline=c, width=W)
    for y in (66, 86):
        for x in (40, 62, 84, 106, 124)[: 5 if y == 66 else 4]:
            d.rectangle((x - 5, y - 5, x + 5, y + 5), fill=c)
    d.line([(52, 106), (108, 106)], fill=c, width=W - 2)


def _scan(d, c):     # прицел
    d.ellipse((34, 34, 126, 126), outline=c, width=W)
    for a, b in (((80, 14), (80, 50)), ((80, 110), (80, 146)), ((14, 80), (50, 80)), ((110, 80), (146, 80))):
        d.line([a, b], fill=c, width=W)
    d.ellipse((72, 72, 88, 88), fill=c)


def _look(d, c):     # палитра
    d.ellipse((20, 24, 140, 136), outline=c, width=W)
    d.ellipse((92, 92, 120, 120), fill=(0, 0, 0, 0), outline=c, width=W - 2)
    for x, y in ((56, 58), (86, 46), (50, 92)):
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=c)


def _overlay(d, c):  # слои
    d.polygon([(80, 24), (140, 58), (80, 92), (20, 58)], outline=c, width=W)
    d.line([(20, 84), (80, 118), (140, 84)], fill=c, width=W, joint="curve")
    d.line([(20, 108), (80, 142), (140, 108)], fill=c, width=W, joint="curve")


def _sound(d, c):    # динамик
    d.polygon([(22, 62), (48, 62), (82, 32), (82, 128), (48, 98), (22, 98)], outline=c, width=W)
    for r in (22, 44):
        d.arc((82 - r + 14, 80 - r - 4, 82 + r + 14, 80 + r + 4), -50, 50, fill=c, width=W)


def _league(d, c):   # щит
    d.line([(80, 18), (134, 38), (128, 92), (80, 142), (32, 92), (26, 38), (80, 18)],
           fill=c, width=W, joint="curve")
    d.line([(80, 48), (80, 110)], fill=c, width=W - 2)
    d.line([(54, 72), (106, 72)], fill=c, width=W - 2)


def _service(d, c):  # шестерёнка
    cx = cy = 80
    for i in range(8):
        a = i * math.pi / 4
        x, y = cx + math.cos(a) * 54, cy + math.sin(a) * 54
        d.line([(cx + math.cos(a) * 36, cy + math.sin(a) * 36), (x, y)], fill=c, width=20)
    d.ellipse((34, 34, 126, 126), outline=c, width=W + 2)
    d.ellipse((64, 64, 96, 96), outline=c, width=W - 2)


def _ritual(d, c):   # круг ритуала: кольцо, вписанный треугольник, огонёк в центре
    d.ellipse((18, 18, 142, 142), outline=c, width=W)
    pts = [(80 + 62 * math.cos(math.radians(a)), 80 + 62 * math.sin(math.radians(a))) for a in (-90, 30, 150)]
    d.line(pts + [pts[0]], fill=c, width=W - 3, joint="curve")
    for x, y in pts:
        d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=c)
    d.polygon([(80, 62), (92, 88), (80, 100), (68, 88)], fill=c)


def _tablets(d, c):  # каменная табличка с гравировкой
    d.rounded_rectangle((34, 20, 126, 142), 22, outline=c, width=W)
    d.line([(56, 54), (104, 54)], fill=c, width=W - 2)
    d.line([(56, 80), (104, 80)], fill=c, width=W - 2)
    d.line([(56, 106), (88, 106)], fill=c, width=W - 2)


def _expedition(d, c):  # компас
    d.ellipse((18, 18, 142, 142), outline=c, width=W)
    d.polygon([(80, 34), (96, 80), (80, 126), (64, 80)], outline=c, width=W - 3)
    d.polygon([(80, 34), (96, 80), (64, 80)], fill=c)
    d.ellipse((74, 74, 86, 86), fill=c)


def _waystones(d, c):  # вейстоун: огранённый камень-ромб с гранями
    d.polygon([(80, 16), (130, 62), (80, 144), (30, 62)], outline=c, width=W)
    d.line([(30, 62), (130, 62)], fill=c, width=W - 3)
    d.line([(56, 62), (80, 144), (104, 62)], fill=c, width=W - 3)
    d.line([(56, 62), (80, 16), (104, 62)], fill=c, width=W - 3)


def _bosses(d, c):  # корона босса
    d.polygon([(24, 120), (24, 48), (56, 84), (80, 32), (104, 84), (136, 48), (136, 120)], outline=c, width=W)
    d.line([(24, 138), (136, 138)], fill=c, width=W)


DRAW = {"bosses": _bosses, "waystones": _waystones, "ritual": _ritual, "tablets": _tablets, "expedition": _expedition, "home": _home, "prices": _prices, "keys": _keys, "scan": _scan, "look": _look,
        "overlay": _overlay, "sound": _sound, "league": _league, "service": _service}


@lru_cache(maxsize=64)
def nav_icon(name: str, color: str, size: int = 20) -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    DRAW[name](ImageDraw.Draw(img), _hex(color))
    return img.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=16)
def dot(color: str, size: int = 12, ring: bool = True) -> Image.Image:
    """Цветной индикатор состояния с мягким ореолом."""
    k = 8
    img = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rgb = _hex(color)[:3]
    if ring:
        d.ellipse((0, 0, size * k - 1, size * k - 1), fill=rgb + (60,))
    m = size * k * 0.22
    d.ellipse((m, m, size * k - m, size * k - m), fill=rgb + (255,))
    return img.resize((size, size), Image.LANCZOS)
