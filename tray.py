"""Иконка в трее (возле часов) и рисунок иконки: череп лося с рогами-лопатами."""
import logging
import threading
from pathlib import Path
from i18n import tr

log = logging.getLogger("tray")

BONE = (232, 220, 192, 255)
BONE_SHADE = (196, 180, 148, 255)
ANTLER = (222, 204, 166, 255)
ANTLER_SHADE = (176, 156, 118, 255)
HOLE = (24, 18, 16, 255)
BG = (22, 24, 29, 255)
GOLD = (217, 164, 65, 255)
EMBER = (200, 60, 40, 255)


def _mirror(pts):
    return [(1024 - x, y) for x, y in pts]


def _draw_antler(d, side, fill, dy=0, dx=0):
    """Рог лося: ствол + широкая «лопата» + скруглённые отростки (координаты 0..1024)."""
    f = (lambda pts: _mirror(pts)) if side == "left" else (lambda pts: pts)
    sh = lambda pts: [(x + dx, y + dy) for x, y in f(pts)]
    # ствол
    d.line(sh([(560, 390), (610, 350), (660, 330)]), fill=fill, width=46, joint="curve")
    # лопата: гладкий широкий лист, загнутый вверх
    palm = [(630, 360), (700, 352), (780, 330), (850, 292), (905, 240), (930, 196),
            (900, 170), (840, 176), (770, 186), (700, 206), (650, 240), (620, 290)]
    d.polygon(sh(palm), fill=fill)
    # отростки по верхнему краю лопаты: толстые линии со скруглёнными кончиками
    import math
    for (x0, y0), (x1, y1) in [((665, 250), (650, 178)), ((720, 214), (716, 136)),
                               ((780, 196), (794, 118)), ((838, 186), (866, 116)),
                               ((890, 190), (936, 140)), ((918, 214), (970, 200))]:
        (ax, ay), (bx, by) = sh([(x0, y0)])[0], sh([(x1, y1)])[0]
        L = math.hypot(bx - ax, by - ay)
        nx, ny = -(by - ay) / L, (bx - ax) / L          # нормаль к отростку
        wb, wt = 26, 8                                  # толщина у основания и у кончика
        d.polygon([(ax + nx * wb, ay + ny * wb), (bx + nx * wt, by + ny * wt),
                   (bx - nx * wt, by - ny * wt), (ax - nx * wb, ay - ny * wb)], fill=fill)
        d.ellipse((bx - wt, by - wt, bx + wt, by + wt), fill=fill)


def make_icon_image(size=64):
    from PIL import Image, ImageDraw, ImageFilter
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    small = size <= 32

    # фон: тёмный круг с золотым кольцом (как ритуальные метки в игре)
    ring = 60 if small else 34
    d.ellipse((40, 90, S - 40, S - 10), fill=BG, outline=GOLD, width=ring)

    # рога: тень, затем кость
    for side in ("left", "right"):
        _draw_antler(d, side, ANTLER_SHADE, dy=12, dx=6 if side == "right" else -6)
        _draw_antler(d, side, ANTLER)

    # череп лося: широкий лоб, скулы, длинная морда с широким носом
    d.ellipse((380, 300, 644, 540), fill=BONE)                              # лоб
    d.polygon([(372, 470), (420, 430), (604, 430), (652, 470),             # скулы
               (612, 530), (412, 530)], fill=BONE)
    d.polygon([(418, 500), (606, 500), (580, 720), (590, 820),             # морда
               (512, 900), (434, 820), (444, 720)], fill=BONE)
    d.polygon([(560, 520), (606, 500), (580, 720), (590, 820), (540, 860), (556, 700)],
              fill=BONE_SHADE)                                              # тень справа
    d.ellipse((432, 790, 592, 910), fill=BONE)                              # широкий нос лося

    # глазницы с угольками, носовые отверстия, трещина на лбу
    d.polygon([(400, 466), (480, 448), (494, 500), (438, 520)], fill=HOLE)
    d.polygon([(624, 466), (544, 448), (530, 500), (586, 520)], fill=HOLE)
    d.ellipse((438, 470, 462, 494), fill=EMBER)
    d.ellipse((562, 470, 586, 494), fill=EMBER)
    d.ellipse((462, 820, 502, 872), fill=HOLE)
    d.ellipse((522, 820, 562, 872), fill=HOLE)
    if not small:
        d.line([(512, 318), (500, 368), (520, 410), (508, 450)], fill=BONE_SHADE, width=9, joint="curve")

    img = img.filter(ImageFilter.SMOOTH)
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
        self.icon = pystray.Icon("poe2_ritual_pricer", make_icon_image(64), "PoE 2 Ritual Pricer — by Fu11Eg0", menu)
        threading.Thread(target=self.icon.run, daemon=True).start()

    def set_state(self, state, text=""):
        """Меняет цвет иконки и подсказку при наведении."""
        if not self.icon or state == self.state:
            return
        self.state = state
        try:
            self.icon.icon = state_icon(state)
            self.icon.title = "PoE 2 Ritual Pricer — " + text if text else "PoE 2 Ritual Pricer — by Fu11Eg0"
        except Exception as e:
            log.debug("Иконка трея не обновилась: %s", e)

    def notify(self, text):
        try:
            if self.icon:
                self.icon.notify(text, "PoE 2 Ritual Pricer")
        except Exception:
            pass

    def stop(self):
        try:
            if self.icon:
                self.icon.stop()
        except Exception:
            pass
