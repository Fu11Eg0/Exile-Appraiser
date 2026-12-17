"""Отрисовка оверлея в картинку RGBA (Pillow): сглаженные рамки, свечение, полупрозрачные ценники.

Рисуется один раз на показ (статический слой) + отдельный слой свечения джекпотов,
который при пульсации просто меняет прозрачность — это дёшево, 20+ кадров в секунду.
"""
import math
import re
import os
import sys
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

AUTHOR = "Fu11Eg0"

FONT_CANDIDATES_BOLD = [
    r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


@lru_cache(maxsize=32)
def font(size: int, bold=True):
    for path in (FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def hex_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lighten(rgb, k=0.55):
    return tuple(int(c + (255 - c) * k) for c in rgb)


class Scene:
    """Сцена оверлея. Координаты — в пикселях окна оверлея."""

    def __init__(self, w, h, style):
        self.w, self.h = w, h
        self.style = style
        self.base = Image.new("RGBA", (w, h), (0, 0, 0, 0))   # рамки + ценники
        self.glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))   # свечение обычных рамок
        self.pulse = Image.new("RGBA", (w, h), (0, 0, 0, 0))  # свечение джекпотов (пульсирует)
        self.has_pulse = False

    def _put(self, img, x, y):
        """Накладывает картинку, даже если она частично вылезает за край (старые Pillow на это падают)."""
        x, y = int(x), int(y)
        l, t = max(0, -x), max(0, -y)
        r, b = min(img.width, self.w - x), min(img.height, self.h - y)
        if r > l and b > t:
            self.base.alpha_composite(img.crop((l, t, r, b)), (x + l, y + t))

    # ---------- элементы ----------
    def frame(self, x0, y0, x1, y1, color, tier):
        rgb = hex_rgb(color)
        glow_on = self.style.get("glow", True)
        k = self.style.get("scale", 1.0)                     # размер оверлея (толщина рамок)
        q = lambda v: max(1, int(round(v * k)))
        d = ImageDraw.Draw(self.base)
        r = q(7)
        if tier == "jackpot":
            o = q(3)
            d.rounded_rectangle((x0 - o, y0 - o, x1 + o, y1 + o), r + 2, outline=rgb + (255,), width=q(4))
            d.rounded_rectangle((x0 + 2, y0 + 2, x1 - 2, y1 - 2), max(1, r - 2), outline=lighten(rgb, 0.7) + (170,), width=1)
            # уголки-«ритуальные» засечки
            L = q(14)
            for cx, cy, sx, sy in ((x0 - o, y0 - o, 1, 1), (x1 + o, y0 - o, -1, 1),
                                   (x0 - o, y1 + o, 1, -1), (x1 + o, y1 + o, -1, -1)):
                d.line([(cx, cy + sy * L), (cx, cy), (cx + sx * L, cy)], fill=lighten(rgb, 0.6) + (255,), width=q(3))
            if glow_on:
                g = ImageDraw.Draw(self.pulse)
                e = q(9)
                g.rounded_rectangle((x0 - e, y0 - e, x1 + e, y1 + e), r + q(8), outline=rgb + (255,), width=q(16))
                g.rounded_rectangle((x0 + 3, y0 + 3, x1 - 3, y1 - 3), r, outline=rgb + (150,), width=q(8))
                self.has_pulse = True
        else:
            width = q(2) if tier == "trash" else q(3)
            alpha = 200 if tier == "trash" else 255
            d.rounded_rectangle((x0, y0, x1, y1), r, outline=rgb + (alpha,), width=width)
            if glow_on and tier != "trash":
                g = ImageDraw.Draw(self.glow)
                g.rounded_rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), r + 2, outline=rgb + (150,), width=q(6))

    def pill(self, cx, y, text, color, size, anchor="bottom", extra=None, extra_color=None):
        """Полупрозрачная «таблетка» с ценой. anchor: bottom — y это нижний край, top — верхний."""
        rgb = hex_rgb(color)
        f = font(size)
        # ★ рисуется векторно: в шрифтах Windows (Segoe UI) этого символа нет — был бы пустой квадратик
        star = text.startswith("★")
        if star:
            text = text[1:].lstrip()
        sw = int(size * 0.95) + 4 if star else 0
        tw = f.getlength(text) + sw
        ew = 0
        if extra:
            fe = font(max(8, size - 2))
            ew = fe.getlength(extra) + 4
        asc, desc = f.getmetrics()
        pad = max(5, int(size * 0.55))
        ph = asc + desc + 4
        pw = tw + ew + pad * 2
        x0 = int(cx - pw / 2)
        x0 = max(2, min(x0, int(self.w - pw - 2)))        # ценник у края экрана не обрезается
        y0 = int(y - ph) if anchor == "bottom" else int(y)
        y0 = max(2, min(y0, self.h - ph - 2))
        bg_a = int(255 * self.style.get("label_alpha", 0.82))
        # тень
        sh = Image.new("RGBA", (int(pw) + 16, ph + 16), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((8, 9, pw + 8, ph + 9), ph // 2, fill=(0, 0, 0, 120))
        self._put(sh.filter(ImageFilter.GaussianBlur(4)), x0 - 8, y0 - 8)
        d = ImageDraw.Draw(self.base)
        d.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), ph // 2, fill=(14, 14, 18, bg_a),
                            outline=rgb + (150,), width=1)
        if star:
            r_out = size * 0.48
            scx, scy = x0 + pad + r_out, y0 + ph / 2
            pts = [(scx + (r_out if i % 2 == 0 else r_out * 0.42) * math.sin(i * math.pi / 5),
                    scy - (r_out if i % 2 == 0 else r_out * 0.42) * math.cos(i * math.pi / 5)) for i in range(10)]
            d.polygon(pts, fill=lighten(rgb, 0.15) + (255,))
        d.text((x0 + pad + sw, y0 + 2), text, font=f, fill=lighten(rgb, 0.15) + (255,))
        if extra:
            d.text((x0 + pad + tw + 4, y0 + 2 + (size - max(8, size - 2)) // 2 + 1), extra,
                   font=font(max(8, size - 2)), fill=hex_rgb(extra_color or "#9aa0aa") + (255,))
        return x0, y0, x0 + pw, y0 + ph

    def banner(self, x, y, text, sub=None):
        """Плашка сводки (под окном ритуала) + подпись автора."""
        k = self.style.get("scale", 1.0)
        f, fs = font(max(9, round(14 * k))), font(max(8, round(10 * k)), bold=False)
        sw = fs.getlength(AUTHOR) + 10
        room = self.w - 4 - sw - 28                       # сколько места под текст
        parts = [x.strip() for x in re.split(r"\s+•\s+", text)]
        if f.getlength(text) > room and len(parts) > 2:
            parts = parts[1:]                              # сначала убираем название лиги
            if len(parts) > 2 and len(parts[-1]) < 10:
                parts = parts[:-1]                         # и пометку «авто»
            text = "  •  ".join(parts)
        while f.getlength(text) > room and len(text) > 8:  # остальное — с многоточием
            text = text[:-2].rstrip() + "…"
        tw = f.getlength(text)
        h = round(28 * k)
        w = tw + sw + 28
        sh = Image.new("RGBA", (int(w) + 20, h + 20), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((10, 12, w + 10, h + 12), 9, fill=(0, 0, 0, 140))
        x = max(2, min(x, self.w - w - 2))               # плашка не уезжает за правый край
        self._put(sh.filter(ImageFilter.GaussianBlur(5)), int(x) - 10, int(y) - 10)
        d = ImageDraw.Draw(self.base)
        d.rounded_rectangle((x, y, x + w, y + h), 9, fill=(16, 17, 22, 228), outline=(217, 164, 65, 170), width=1)
        d.rectangle((x + 1, y + 6, x + 3, y + h - 6), fill=(217, 164, 65, 255))
        d.text((x + 12, y + round(5 * k)), text, font=f, fill=(236, 238, 242, 255))
        d.text((x + 16 + tw + 6, y + round(9 * k)), AUTHOR, font=fs, fill=(217, 164, 65, 190))

    # ---------- сборка кадра ----------
    def finish(self):
        """Размывает слои свечения (один раз)."""
        if self.style.get("glow", True):
            self.glow = self.glow.filter(ImageFilter.GaussianBlur(5))
            if self.has_pulse:
                self.pulse = self.pulse.filter(ImageFilter.GaussianBlur(8))
        self._static = Image.alpha_composite(self.glow, self.base)

    def frame_at(self, t: float, fade=1.0):
        """Кадр в момент t (секунды). fade — общая прозрачность для плавного появления."""
        img = self._static
        if self.has_pulse:
            if self.style.get("pulse", True):
                k = 0.15 + 0.85 * (0.5 + 0.5 * math.sin(t * 2 * math.pi / 1.4)) ** 1.5
            else:
                k = 0.8
            p = self.pulse.copy()
            p.putalpha(p.getchannel("A").point(lambda a: int(a * k)))
            img = Image.alpha_composite(p, img)
        if fade < 1.0:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda a: int(a * fade)))
        return img


def style_from_cfg(cfg: dict) -> dict:
    """Настройки внешнего вида оверлея из config.json — одни и те же для игры и предпросмотра."""
    return {"colors": cfg.get("colors"), "glow": cfg.get("overlay_glow", True),
            "pulse": cfg.get("jackpot_pulse", True), "label_alpha": cfg.get("label_alpha", 0.82),
            "label_position": cfg.get("label_position", "inside"),
            "label_font_size": cfg.get("label_font_size", 0),
            "show_trend": cfg.get("show_trend", True), "show_confidence": cfg.get("show_confidence", True),
            "scale": float(cfg.get("overlay_scale", 1.0) or 1.0), "compact": bool(cfg.get("compact_mode"))}


def build_scene(w, h, offset, results, summary, style):
    """offset — где в окне оверлея начинается область ритуала (x, y)."""
    ox, oy = offset
    sc = Scene(w, h, style)
    colors = style["colors"]
    below = style.get("label_position") == "below"
    for r in results:
        col = colors[r["tier"]]
        x0, y0 = ox + r["x"], oy + r["y"]
        x1, y1 = x0 + r["w"], y0 + r["h"]
        sc.frame(x0, y0, x1, y1, col, r["tier"])
    for r in results:  # ценники поверх всех рамок
        col = colors[r["tier"]]
        x0, y0 = ox + r["x"], oy + r["y"]
        x1, y1 = x0 + r["w"], y0 + r["h"]
        size = style.get("label_font_size") or max(10, min(15, int(min(r["w"], 64) / 4.6)))
        size = max(8, round(size * style.get("scale", 1.0)))
        extra, extra_col = None, None
        full = not style.get("compact")    # компактный режим: только рамка и короткая цена
        if full and r.get("trend") is not None and style.get("show_trend", True):
            extra = ("▲" if r["trend"] > 0 else "▼")
            extra_col = "#6fdc8c" if r["trend"] > 0 else "#ff7a7a"
        if full and r.get("lowconf") and style.get("show_confidence", True):
            extra = (extra or "") + "?"
            extra_col = extra_col or "#9aa0aa"
        if below:
            sc.pill((x0 + x1) / 2, y1 + 5, r["text"], col, size, anchor="top", extra=extra, extra_color=extra_col)
        else:
            sc.pill((x0 + x1) / 2, y1 - 3, r["text"], col, size, extra=extra, extra_color=extra_col)
    if summary and not style.get("compact"):
        # под сеткой (на полосе прогресса), чтобы не закрывать счётчик Tribute над ней
        region_h = style.get("region_h")
        if region_h:
            sc.banner(ox, oy + region_h + 2, summary)
        else:
            sc.banner(ox, max(2, oy - round(36 * style.get("scale", 1.0))), summary)
    sc.finish()
    return sc


def build_message(w, h, offset, text, color):
    sc = Scene(w, h, {"glow": False})
    ox, oy = offset
    f = font(13)
    tw = f.getlength(text)
    d = ImageDraw.Draw(sc.base)
    x, y = ox, max(2, oy - 36)
    d.rounded_rectangle((x, y, x + tw + 24, y + 28), 9, fill=(16, 17, 22, 230), outline=hex_rgb(color) + (200,))
    d.text((x + 12, y + 6), text, font=f, fill=hex_rgb(color) + (255,))
    sc.finish()
    return sc
