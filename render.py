"""Отрисовка оверлея в картинку RGBA (Pillow): сглаженные рамки, свечение, полупрозрачные ценники.

Рисуется один раз на показ (статический слой) + отдельный слой свечения джекпотов,
который при пульсации просто меняет прозрачность — это дёшево, 20+ кадров в секунду.
"""
import math
import os
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


FONT_CANDIDATES_BOLD = [
    r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
# надпись под окном ритуала — шрифтом с засечками, как родные надписи игры
FONT_CANDIDATES_SERIF = [
    r"C:\Windows\Fonts\palab.ttf", r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\timesbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
]
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


@lru_cache(maxsize=16)
def serif(size: int):
    for path in FONT_CANDIDATES_SERIF:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return font(size)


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
        self.mythic = []          # рамки «мификов» (очень дорогие вещи): переливаются радугой
        self.items = []           # (x0, y0, x1, y1, tier, цвет) — для анимации появления
        self.goodglow = Image.new("RGBA", (w, h), (0, 0, 0, 0))   # «дышащее» свечение хороших вещей
        self.has_breath = False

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
        self.items.append((x0, y0, x1, y1, tier, rgb))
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
            if glow_on and tier == "good":
                # хорошая вещь (не джекпот) медленно «дышит» — глаз цепляется, но не кричит
                g = ImageDraw.Draw(self.goodglow)
                g.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), r + 4, outline=rgb + (230,), width=q(9))
                self.has_breath = True

    def pill(self, cx, y, text, color, size, anchor="bottom", extra=None, extra_color=None):
        """Полупрозрачная «таблетка» с ценой. anchor: bottom — y это нижний край, top — верхний,
        left — cx это левый край, y — середина (ценник у строки награды в Экспедиции)."""
        rgb = hex_rgb(color)
        f = font(size)
        # ★ рисуется векторно: в шрифтах Windows (Segoe UI) этого символа нет — был бы пустой квадратик
        star = text.startswith("★")
        hourglass = text.startswith("⏳")              # «отложи»: тоже векторно, этого символа в шрифте нет
        if star or hourglass:
            text = text[1:].lstrip()
        sw = int(size * 0.95) + 4 if (star or hourglass) else 0
        tw = f.getlength(text) + sw
        ew = 0
        if extra:
            fe = font(max(8, size - 2))
            ew = fe.getlength(extra) + 4
        asc, desc = f.getmetrics()
        pad = max(5, int(size * 0.55))
        ph = asc + desc + 4
        pw = tw + ew + pad * 2
        x0 = int(cx) if anchor == "left" else int(cx - pw) if anchor == "right" else int(cx - pw / 2)
        x0 = max(2, min(x0, int(self.w - pw - 2)))        # ценник у края экрана не обрезается
        y0 = int(y - ph) if anchor == "bottom" else int(y - ph / 2) if anchor in ("left", "right", "mid") else int(y)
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
        if hourglass:
            hw, hh = size * 0.36, size * 0.5
            hcx, hcy = x0 + pad + size * 0.48, y0 + ph / 2
            col = (255, 110, 90, 255)
            d.polygon([(hcx - hw, hcy - hh), (hcx + hw, hcy - hh), (hcx, hcy)], outline=col, width=2)
            d.polygon([(hcx - hw * 0.55, hcy + hh * 0.45), (hcx + hw * 0.55, hcy + hh * 0.45),
                       (hcx + hw, hcy + hh), (hcx - hw, hcy + hh)], fill=col)
            d.polygon([(hcx - hw, hcy + hh), (hcx + hw, hcy + hh), (hcx, hcy)], outline=col, width=2)
            d.line([(hcx - hw - 1, hcy - hh), (hcx + hw + 1, hcy - hh)], fill=col, width=2)
            d.line([(hcx - hw - 1, hcy + hh), (hcx + hw + 1, hcy + hh)], fill=col, width=2)
        d.text((x0 + pad + sw, y0 + 2), text, font=f, fill=lighten(rgb, 0.15) + (255,))
        if extra:
            d.text((x0 + pad + tw + 4, y0 + 2 + (size - max(8, size - 2)) // 2 + 1), extra,
                   font=font(max(8, size - 2)), fill=hex_rgb(extra_color or "#9aa0aa") + (255,))
        return x0, y0, x0 + pw, y0 + ph

    def pill_width(self, text, size):
        """Ширина «таблетки» pill() с этим текстом — чтобы понять, влезет ли она в строку."""
        f = font(size)
        icon = text[:1] in ("★", "⏳")
        t = text[1:].lstrip() if icon else text
        return f.getlength(t) + (int(size * 0.95) + 4 if icon else 0) + max(5, int(size * 0.55)) * 2

    def quiet(self, xr, y, text, size):
        """Приглушённая подпись прямо на пергаменте окна (дешёвое, «нет цены», случайный уник):
        тёмные чернила без плашки, прижата правым краем к xr, y — середина строки."""
        f = font(size)
        tw = f.getlength(text)
        _, bt, _, bb = f.getbbox(text)                    # центр самих букв, а не строки шрифта
        d = ImageDraw.Draw(self.base)
        x0, y0 = int(xr - tw), int(y - (bt + bb) / 2)
        d.text((x0, y0), text, font=f, fill=(58, 46, 30, 215))
        return x0

    def quiet_width(self, text, size):
        return font(size).getlength(text)

    def mythic_frame(self, x0, y0, x1, y1):
        """Мифик (по умолчанию от 50 div): поверх золотой рамки — радужное кольцо, которое переливается,
        и яркое белое свечение. Кадры перелива готовятся в finish()."""
        k = self.style.get("scale", 1.0)
        q = lambda v: max(1, int(round(v * k)))
        self.mythic.append((x0, y0, x1, y1))
        g = ImageDraw.Draw(self.pulse)
        e = q(12)
        g.rounded_rectangle((x0 - e, y0 - e, x1 + e, y1 + e), q(14), outline=(255, 250, 235, 255), width=q(14))
        self.has_pulse = True

    def _mythic_frames(self, n=12):
        """n кадров радужного кольца для каждой рамки мифика (оттенок по кругу сдвигается)."""
        k = self.style.get("scale", 1.0)
        q = lambda v: max(1, int(round(v * k)))
        frames = [[] for _ in range(n)]
        for x0, y0, x1, y1 in self.mythic:
            m = q(16)
            bx, by = int(x0 - m), int(y0 - m)
            W, H = int(x1 - x0 + 2 * m), int(y1 - y0 + 2 * m)
            ring = Image.new("L", (W, H), 0)
            o = m - q(8)
            ImageDraw.Draw(ring).rounded_rectangle((o, o, W - o, H - o), q(10), outline=255, width=q(3))
            halo = ring.filter(ImageFilter.GaussianBlur(q(3))).point(lambda a: min(255, int(a * 1.6)))
            alpha = np.maximum(np.asarray(ring, np.float32), np.asarray(halo, np.float32) * 0.8)
            yy, xx = np.mgrid[0:H, 0:W]
            ang = (np.arctan2(yy - H / 2, xx - W / 2) / (2 * np.pi)) % 1.0
            for i in range(n):
                hue = (ang + i / n) % 1.0
                h6 = hue * 6
                c = 0.8                                     # насыщенность: яркие, но не кислотные цвета
                xk = c * (1 - np.abs(h6 % 2 - 1))
                zero = np.zeros_like(h6)
                sec = h6.astype(int) % 6
                r = np.choose(sec, [c, xk, zero, zero, xk, c])
                g = np.choose(sec, [xk, c, c, xk, zero, zero])
                b = np.choose(sec, [zero, zero, xk, c, c, xk])
                base = 1 - c
                rgb = np.stack([r + base, g + base, b + base], -1) * 255
                img = np.dstack([rgb, alpha]).clip(0, 255).astype(np.uint8)
                frames[i].append((Image.fromarray(img, "RGBA"), bx, by))
        return frames

    def caption(self, cx, cy, text, kind="scan"):
        """Надпись под сеткой окна ритуала, по центру (над кнопкой «Offer tribute»): без плашки,
        с мягким свечением, как родные надписи игры. Слева — живой значок: крутящиеся точки
        («Считаю цены…») или песочные часы («Отложи …»)."""
        k = self.style.get("scale", 1.0)
        small = kind == "defer"                   # «отложи» — скромнее, чтобы не перетягивать внимание
        f = serif(max(9, round((13 if small else 16) * k)))
        icon = round((12 if small else 18) * k)
        gap = round((6 if small else 8) * k)
        room = self.w - 12 - icon - gap
        while f.getlength(text) > room and len(text) > 8:
            text = text[:-2].rstrip() + "…"
        tw = f.getlength(text)
        asc, desc = f.getmetrics()
        th = asc + desc
        total = icon + gap + tw
        x0 = max(4, min(cx - total / 2, self.w - total - 4))      # центр всей группы — по центру сетки
        cy = max(th / 2 + 4, min(cy, self.h - th / 2 - 6))       # и по высоте не уходит за край оверлея
        tx, ty = x0 + icon + gap, cy - th / 2
        warm = kind == "defer"
        glow_col = (255, 86, 64) if warm else (217, 164, 65)
        text_col = (255, 222, 212) if warm else (255, 238, 200)
        # мягкая тёмная подложка (почти незаметна на тёмной полосе, но спасает на светлом фоне)
        back = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        ImageDraw.Draw(back).rounded_rectangle((x0 - 14, cy - th / 2 - 6, x0 + total + 14, cy + th / 2 + 6),
                                               round(th / 2 + 6), fill=(0, 0, 0, 120))
        self.base.alpha_composite(back.filter(ImageFilter.GaussianBlur(round(7 * k))))
        # свечение текста
        g = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        ImageDraw.Draw(g).text((tx, ty), text, font=f, fill=glow_col + (255,))
        self.base.alpha_composite(g.filter(ImageFilter.GaussianBlur(round(5 * k))))
        self.base.alpha_composite(g.filter(ImageFilter.GaussianBlur(max(1, round(2 * k)))))
        ImageDraw.Draw(self.base).text((tx, ty), text, font=f, fill=text_col + (255,))
        self._caption_icon = (kind, x0 + icon / 2, cy, icon)
        self.has_pulse = True                                    # значок живой — кадры обновляются

    def caption_defer(self, cx, cy, info, room=None):
        """«Отложи» в две строки: крупное слово (его видно в бою за долю секунды) и под ним мелко —
        название · цена · причина. Не влезает — сокращается только название, цена и причина остаются."""
        k = self.style.get("scale", 1.0)
        f1 = serif(max(10, round(15 * k)))
        f2 = font(max(8, round(11 * k)), bold=False)
        title = info.get("title", "")
        tail = " · ".join(x for x in (info.get("price", ""), info.get("reason", "")) if x)
        if info.get("more"):
            tail += " · " + info["more"]
        name = info.get("name", "")
        room = min(self.w - 24, room or self.w)          # не шире сетки — иначе залезает на рамку окна
        line2 = f"{name} · {tail}" if name else tail
        while f2.getlength(line2) > room and len(name) > 4:
            name = name[:-2].rstrip(" ·,") + "…"
            line2 = f"{name} · {tail}"
        a1, d1 = f1.getmetrics()
        a2, d2 = f2.getmetrics()
        h1, h2, sp = a1 + d1, a2 + d2, round(1 * k)
        block = h1 + sp + h2
        cy = max(block / 2 + 4, min(cy, self.h - block / 2 - 6))
        icon, gap = round(12 * k), round(6 * k)
        w1 = f1.getlength(title) + icon + gap
        w2 = f2.getlength(line2)
        top = cy - block / 2
        x1 = max(4, min(cx - w1 / 2, self.w - w1 - 4))
        x2 = max(4, min(cx - w2 / 2, self.w - w2 - 4))
        wide = max(w1, w2)
        back = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        ImageDraw.Draw(back).rounded_rectangle((cx - wide / 2 - 14, top - 5, cx + wide / 2 + 14, top + block + 5),
                                               round(block / 2), fill=(0, 0, 0, 120))
        self.base.alpha_composite(back.filter(ImageFilter.GaussianBlur(round(7 * k))))
        tx = x1 + icon + gap
        g = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        ImageDraw.Draw(g).text((tx, top), title, font=f1, fill=(255, 86, 64, 255))
        self.base.alpha_composite(g.filter(ImageFilter.GaussianBlur(round(5 * k))))
        self.base.alpha_composite(g.filter(ImageFilter.GaussianBlur(max(1, round(2 * k)))))
        d = ImageDraw.Draw(self.base)
        d.text((tx, top), title, font=f1, fill=(255, 222, 212, 255))
        d.text((x2, top + h1 + sp), line2, font=f2, fill=(228, 208, 194, 235))
        self._caption_icon = ("defer", x1 + icon / 2, top + h1 / 2, icon)
        self.has_pulse = True

    def _draw_caption_icon(self, img, t):
        kind, cx, cy, s = self._caption_icon
        d = ImageDraw.Draw(img)
        if kind == "defer":
            a = int(150 + 105 * (0.5 + 0.5 * math.sin(t * 2 * math.pi / 1.2)))   # часы мягко пульсируют
            col = (255, 110, 90)
            hw, hh = s * 0.36, s * 0.5
            lw = 1 if s < 15 else 2
            d.polygon([(cx - hw, cy - hh), (cx + hw, cy - hh), (cx, cy)], outline=col + (a,), width=lw)
            d.polygon([(cx - hw * .55, cy + hh * .45), (cx + hw * .55, cy + hh * .45),
                       (cx + hw, cy + hh), (cx - hw, cy + hh)], fill=col + (a,))
            d.polygon([(cx - hw, cy + hh), (cx + hw, cy + hh), (cx, cy)], outline=col + (a,), width=lw)
            d.line([(cx - hw - 1, cy - hh), (cx + hw + 1, cy - hh)], fill=col + (a,), width=2)
            d.line([(cx - hw - 1, cy + hh), (cx + hw + 1, cy + hh)], fill=col + (a,), width=2)
        else:
            r = s * 0.4
            for i in range(8):                                   # 8 точек, «хвост» бежит по кругу
                ang = i / 8 * 2 * math.pi + t * 2 * math.pi
                q = (i + 1) / 8
                px, py = cx + r * math.cos(ang), cy + r * math.sin(ang)
                rr = s * (0.05 + 0.08 * q)
                d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=(217, 164, 65, int(50 + 205 * q)))

    # ---------- сборка кадра ----------
    def finish(self):
        """Размывает слои свечения (один раз)."""
        if self.style.get("glow", True):
            self.glow = self.glow.filter(ImageFilter.GaussianBlur(5))
            if self.has_pulse:
                self.pulse = self.pulse.filter(ImageFilter.GaussianBlur(8))
            if self.has_breath:
                self.goodglow = self.goodglow.filter(ImageFilter.GaussianBlur(7))
        self._static = Image.alpha_composite(self.glow, self.base)
        self._myth = self._mythic_frames() if self.mythic else None
        self._prepare_appear()

    # ---------- анимации ----------
    APPEAR = 0.24        # сколько длится появление одной рамки, с
    BURST = 0.75         # «вспышка» вокруг джекпота при появлении, с
    SHEEN_EVERY, SHEEN_LEN = 2.8, 0.7   # блик по рамке джекпота

    def _prepare_appear(self):
        """Карта задержек: каждая рамка со своим ценником проявляется чуть позже соседки выше/левее."""
        self._delay = None
        self._appear_end = 0.0
        self._sheens = []
        if not self.items:
            return
        k = self.style.get("scale", 1.0)
        # плавная волна наискосок от верхнего левого предмета к нижнему правому — без резких границ
        xs0 = min(it[0] for it in self.items); ys0 = min(it[1] for it in self.items)
        xs1 = max(it[2] for it in self.items); ys1 = max(it[3] for it in self.items)
        span = max(1.0, (xs1 - xs0) * 0.6 + (ys1 - ys0))
        spread = min(0.4, 0.06 + 0.035 * len(self.items))      # чем больше вещей, тем длиннее волна
        yy, xx = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        D = np.clip(((xx - xs0) * 0.6 + (yy - ys0)) / span, 0.0, 1.0) * spread
        mx = spread
        for x0, y0, x1, y1, tier, rgb in self.items:
            d = float(np.clip(((x0 - xs0) * 0.6 + (y0 - ys0)) / span, 0.0, 1.0) * spread)
            if tier == "jackpot":
                # маска контура рамки — по ней пробегает блик
                m = int(6 * k)
                bx, by = int(x0) - m, int(y0) - m
                W, H = int(x1 - x0) + 2 * m, int(y1 - y0) + 2 * m
                ring = Image.new("L", (W, H), 0)
                ImageDraw.Draw(ring).rounded_rectangle((m - 3, m - 3, W - m + 3, H - m + 3), int(9 * k),
                                                       outline=255, width=max(2, int(5 * k)))
                ring = ring.filter(ImageFilter.GaussianBlur(1))
                self._sheens.append((np.asarray(ring, np.float32) / 255, bx, by, rgb, d))
        self._delay = D
        self._appear_end = mx + self.APPEAR

    def busy(self, t):
        """Нужно ли сейчас перерисовывать кадры (и как часто, мс). None — картинка застыла."""
        if t < self._appear_end + 0.05 or (self._sheens and t < max(s[4] for s in self._sheens) + self.BURST):
            return 30
        if self.has_pulse or self._sheens or getattr(self, "_myth", None):
            return 45
        if self.has_breath and self.style.get("pulse", True):
            return 80                                      # медленное «дыхание» — редких кадров хватает
        return None

    def _appear_alpha(self, img, t):
        if self._delay is None or t >= self._appear_end:
            return img
        a = np.clip((t - self._delay) / self.APPEAR, 0.0, 1.0)
        a = 1.0 - (1.0 - a) ** 3                            # мягкое торможение в конце
        arr = np.array(img)
        arr[:, :, 3] = (arr[:, :, 3] * a).astype(np.uint8)
        return Image.fromarray(arr, "RGBA")

    def _draw_jackpot_fx(self, img, t):
        """Вспышка-волна при появлении джекпота и блик, который пробегает по его рамке."""
        k = self.style.get("scale", 1.0)
        for mask, bx, by, rgb, d in self._sheens:
            H, W = mask.shape
            # 1) волна: светлый контур расходится наружу и гаснет
            p = (t - d) / self.BURST
            if 0.0 <= p < 1.0:
                e = int((4 + 44 * p) * k)
                lay = Image.new("RGBA", (W + 2 * e, H + 2 * e), (0, 0, 0, 0))
                al = int(255 * (1 - p) ** 2)
                ImageDraw.Draw(lay).rounded_rectangle((2, 2, W + 2 * e - 3, H + 2 * e - 3), int((12 + e) * 0.8),
                                                      outline=lighten(rgb, 0.5) + (al,), width=max(2, int(4 * k * (1 - p) + 1)))
                lay = lay.filter(ImageFilter.GaussianBlur(max(1, int(2 * k))))
                self._put_on(img, lay, bx - e, by - e)
            # 2) блик: светлая полоса наискосок пробегает по контуру раз в несколько секунд
            q = ((t - d - 0.4) % self.SHEEN_EVERY) / self.SHEEN_LEN if t > d + 0.4 else 2.0
            if q < 1.0:
                yy, xx = np.mgrid[0:H, 0:W]
                diag = (xx + yy * 0.6) / (W + H * 0.6)
                band = np.clip(1.0 - np.abs(diag - (q * 1.5 - 0.25)) / 0.09, 0.0, 1.0)
                alpha = (mask * band * 255).astype(np.uint8)
                if alpha.any():
                    col = np.empty((H, W, 4), np.uint8)
                    col[:, :, :3] = lighten(rgb, 0.85)
                    col[:, :, 3] = alpha
                    self._put_on(img, Image.fromarray(col, "RGBA"), bx, by)

    def _put_on(self, img, lay, x, y):
        x, y = int(x), int(y)
        l, tp = max(0, -x), max(0, -y)
        r, b = min(lay.width, self.w - x), min(lay.height, self.h - y)
        if r > l and b > tp:
            img.alpha_composite(lay.crop((l, tp, r, b)), (x + l, y + tp))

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
        if getattr(self, "_myth", None):
            # радуга бежит по кругу: полный оборот оттенков за 2.4 с
            frames = self._myth[int(t / 2.4 * len(self._myth)) % len(self._myth)]
            img = img.copy() if img is self._static else img
            for ring, x, y in frames:
                l, tp = max(0, -x), max(0, -y)
                r, b = min(ring.width, self.w - x), min(ring.height, self.h - y)
                if r > l and b > tp:
                    img.alpha_composite(ring.crop((l, tp, r, b)), (x + l, y + tp))
        if self.has_breath and self.style.get("glow", True):
            # «дыхание» хороших вещей: период 2.4 с, от едва заметного до мягкого свечения
            b = 0.25 + 0.55 * (0.5 + 0.5 * math.sin(t * 2 * math.pi / 2.4)) if self.style.get("pulse", True) else 0.5
            gl = self.goodglow.copy()
            gl.putalpha(gl.getchannel("A").point(lambda a: int(a * b)))
            img = Image.alpha_composite(gl, img)
        if getattr(self, "_sheens", None):
            img = img.copy() if img is self._static else img
            self._draw_jackpot_fx(img, t)
        if getattr(self, "_caption_icon", None):
            img = img.copy() if img is self._static else img
            self._draw_caption_icon(img, t)
        if getattr(self, "_delay", None) is not None:
            return self._appear_alpha(img, t)     # своя волна появления вместо общего fade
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
            "scale": float(cfg.get("overlay_scale", 1.0) or 1.0), "compact": bool(cfg.get("compact_mode")),
            "grid": cfg.get("_grid")}


SILVER = "#CBD2DE"          # отложенная вещь без цены: заметная, но нейтральная рамка


def _badge(sc, r, ox, oy, col, style):
    """Ценник Экспедиции. Если есть «xmin» — ставим его в строку слева от текста награды
    (между значками рун и текстом), правым краем к r['x']; не влез — короткий текст;
    совсем нет места — справа от окна (r['alt_x']), как раньше."""
    size = max(8, round((style.get("label_font_size") or 13) * style.get("scale", 1.0)))
    y = oy + r["y"]
    pill_col = "#8A8F99" if r.get("noprice") else col
    if r.get("center"):                      # плашка по центру (оценка таблички под тултипом)
        sc.pill(ox + r["x"], y, r["text"], pill_col, size + 1, anchor="mid")
        return
    if "xmin" in r:
        xr, xmin = ox + r["x"], ox + r["xmin"]
        small = max(8, size - 2)
        for text, fs in ((r["text"], size), (r["text"], small), (r.get("short"), size), (r.get("short"), small)):
            if not text:
                continue
            if r.get("quiet"):
                qs = max(8, fs - 1)
                if xr - sc.quiet_width(text, qs) >= xmin:
                    sc.quiet(xr, y, text, qs)
                    return
            elif xr - sc.pill_width(text, fs) >= xmin:
                sc.pill(xr, y, text, pill_col, fs, anchor="right")
                return
        if r.get("quiet") and not r.get("generic"):
            return                       # «нет цены» и места нет — просто не шумим
        cx = ox + r.get("alt_x", r["x"])
    else:
        cx = ox + r["x"]
    x0, y0, x1, y1 = sc.pill(cx, y, r["text"], pill_col, size, anchor="left")
    if r.get("mythic"):
        sc.mythic_frame(x0 - 2, y0 - 2, x1 + 2, y1 + 2)


def build_scene(w, h, offset, results, summary, style):
    """offset — где в окне оверлея начинается область ритуала (x, y)."""
    ox, oy = offset
    sc = Scene(w, h, style)
    colors = style["colors"]
    below = style.get("label_position") == "below"
    for r in results:
        if r.get("badge"):                 # ценник у строки (Экспедиция): рамка только у лучшего рецепта
            if r.get("box"):
                bx0, by0, bx1, by1 = r["box"]
                # лучшая награда — рамка с уголками и пульсом (как у джекпота), но в цвет своего тира
                sc.frame(ox + bx0, oy + by0, ox + bx1, oy + by1, colors[r["tier"]],
                         "jackpot" if r.get("best") else r["tier"])
                if r.get("mythic"):
                    sc.mythic_frame(ox + bx0, oy + by0, ox + bx1, oy + by1)
            continue
        col = SILVER if r.get("silver") else colors[r["tier"]]
        x0, y0 = ox + r["x"], oy + r["y"]
        x1, y1 = x0 + r["w"], y0 + r["h"]
        sc.frame(x0, y0, x1, y1, col, "mid" if r.get("silver") else r["tier"])
        if r.get("mythic"):
            sc.mythic_frame(x0, y0, x1, y1)
    for r in results:  # ценники поверх всех рамок
        col = SILVER if r.get("silver") else colors[r["tier"]]
        if r.get("badge"):
            _badge(sc, r, ox, oy, col, style)
            continue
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
        info = summary if isinstance(summary, dict) else {"text": summary, "kind": "scan"}
        text, kind = info.get("text", ""), info.get("kind", "scan")
        k = style.get("scale", 1.0)
        grid = style.get("grid")                # (левый край, верх, клетка) сетки внутри области
        region_w, region_h = style.get("region_w"), style.get("region_h")
        if grid:
            gx, gy, cell = grid
            cx = ox + gx + 6.08 * cell          # центр кнопки «Offer tribute»: чуть правее середины сетки 12×10 (6.08 клетки)
            cy = oy + gy + 10.7 * cell          # тёмная полоса между сеткой и кнопкой
        elif region_h:
            cx = ox + (region_w or 0) / 2
            cy = oy + region_h + round(10 * k)
        else:
            cx, cy = ox + 200, max(14, oy - round(20 * k))
        if kind == "defer" and info.get("title"):
            sc.caption_defer(cx, cy, info, room=grid[2] * 11 if grid else (region_w or w) * 0.9)
        else:
            sc.caption(cx, cy, text, kind)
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
