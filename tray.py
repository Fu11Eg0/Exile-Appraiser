"""Иконка в трее (возле часов) и рисунок иконки программы: ценник-руна (Exile Appraiser)."""
import logging
import threading
from pathlib import Path
from i18n import tr

log = logging.getLogger("tray")



def make_icon_image(size=64):
    """Иконка Exile Appraiser: ценник-руна — тёмная бронза, золотая кайма и светящаяся руна."""
    import math
    from PIL import Image, ImageDraw, ImageFilter
    S = 1024
    small = size <= 32
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ang = math.radians(45)                        # ценник по диагонали: острый конец вверх-влево
    cx, cy = 512, 512

    def rot(pts):
        out = []
        for x, y in pts:
            dx, dy = x - cx, y - cy
            out.append((cx + dx * math.cos(ang) - dy * math.sin(ang), cy + dx * math.sin(ang) + dy * math.cos(ang)))
        return out
    # контур ценника (до поворота — горизонтальный, острый конец слева)
    L, R, T, B = 40, 1010, 300, 724
    tip = 250 if small else 270
    tag = [(L, (T + B) / 2), (tip, T), (R - 40, T), (R, T + 40), (R, B - 40), (R - 40, B), (tip, B)]
    d = ImageDraw.Draw(img)
    # тень
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon([(x + 18, y + 26) for x, y in rot(tag)], fill=(0, 0, 0, 150))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    gold = (226, 172, 72, 255)
    d.polygon(rot(tag), fill=gold)                                    # кайма
    inset = 46 if small else 34
    inner = [(L + inset * 1.9, (T + B) / 2), (tip + inset * 0.5, T + inset), (R - 40 - inset * 0.4, T + inset),
             (R - inset, T + 40 + inset * 0.4), (R - inset, B - 40 - inset * 0.4), (R - 40 - inset * 0.4, B - inset),
             (tip + inset * 0.5, B - inset)]
    d.polygon(rot(inner), fill=(46, 34, 26, 255))                     # тёмная бронза
    # лёгкий объём: верхняя половина светлее
    hi = [p for p in inner]
    top = [hi[0], hi[1], hi[2], hi[3], (R - inset, (T + B) / 2), (L + inset * 1.9, (T + B) / 2)]
    d.polygon(rot(top), fill=(64, 47, 34, 255))
    # отверстие у острого конца
    hx, hy = rot([(tip - 20, (T + B) / 2)])[0]
    r = 54 if small else 46
    d.ellipse((hx - r - 16, hy - r - 16, hx + r + 16, hy + r + 16), fill=gold)
    d.ellipse((hx - r, hy - r, hx + r, hy + r), fill=(0, 0, 0, 0))
    # руна (угловатый знак, как на рунах Aldur): вертикаль + две «ветви» + ромб
    gx, gy = rot([((R + tip) / 2 + 40, (T + B) / 2)])[0]
    w = 34 if not small else 52
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    rune = [
        [(gx, gy - 170), (gx, gy + 170)],
        [(gx, gy - 170), (gx + 110, gy - 70)],
        [(gx, gy - 50), (gx - 110, gy - 150)],
        [(gx - 95, gy + 75), (gx, gy + 170), (gx + 95, gy + 75)],
    ]
    if small:
        rune = rune[:2] + rune[3:]
    for seg in rune:
        g.line(seg, fill=(255, 150, 40, 255), width=w + 34, joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(26 if not small else 18))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    for seg in rune:
        d.line(seg, fill=(255, 214, 120, 255), width=w, joint="curve")
        for p in seg[::max(1, len(seg) - 1)]:
            d.ellipse((p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2), fill=(255, 214, 120, 255))
    return img.resize((size, size), Image.LANCZOS)


def state_icon(state: str, size=64):
    """Иконка трея по состоянию: normal — как есть, grey — игра не запущена, yellow — цены устарели."""
    from PIL import Image, ImageDraw, ImageEnhance
    img = make_icon_image(size)
    if state == "grey":
        a = img.getchannel("A")
        img = ImageEnhance.Brightness(img.convert("L").convert("RGB")).enhance(0.75).convert("RGBA")
        img.putalpha(a)
    elif state == "yellow":
        d = ImageDraw.Draw(img)
        r = size * 0.2
        cx = cy = size - r - 1
        d.ellipse((cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2), fill=(22, 24, 29, 255))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 200, 50, 255))
    return img


def save_ico(path: Path):
    img = make_icon_image(256)
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])


class Tray:
    def __init__(self, app):
        self.app = app
        self.icon = None
        self.state = "normal"

    def start(self):
        try:
            import pystray
        except Exception as e:  # нет библиотеки или нет поддержки трея — программа работает и без иконки
            log.warning("Иконки в трее не будет: %s", e)
            return
        put = lambda kind: (lambda icon, item: self.app.q.put((kind,)))
        menu = pystray.Menu(
            pystray.MenuItem(tr("Открыть панель"), put("settings"), default=True),
            pystray.MenuItem(tr("Показать цены"), put("scan")),
            pystray.MenuItem(tr("Выбрать область"), put("select")),
            pystray.MenuItem(tr("Обновить цены"), put("refresh")),
            pystray.MenuItem(tr("Открыть лог"), lambda i, it: self.app.open_log()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(tr("Выход"), put("quit")),
        )
        try:
            self._create(pystray, menu)
        except Exception as e:
            log.warning("Иконка в трее не запустилась: %s", e)

    def _create(self, pystray, menu):
        self.icon = pystray.Icon("exile_appraiser", make_icon_image(64), "Exile Appraiser — by Fu11Eg0", menu)
        threading.Thread(target=self.icon.run, daemon=True).start()

    def set_state(self, state, text=""):
        """Меняет цвет иконки и подсказку при наведении."""
        if not self.icon or state == self.state:
            return
        self.state = state
        try:
            self.icon.icon = state_icon(state)
            self.icon.title = "Exile Appraiser — " + text if text else "Exile Appraiser — by Fu11Eg0"
        except Exception as e:
            log.debug("Иконка трея не обновилась: %s", e)

    def notify(self, text):
        try:
            if self.icon:
                self.icon.notify(text, "Exile Appraiser")
        except Exception:
            pass

    def stop(self):
        try:
            if self.icon:
                self.icon.stop()
        except Exception:
            pass
