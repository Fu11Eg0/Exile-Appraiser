"""Гайд для новичков: показывается при первом запуске, потом — по кнопке на «Главной»."""
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import theme as T

from paths import RES_DIR
from i18n import tr
NAVY = (25, 3, 3)


def make_keys(combo: dict, width=560):
    """Большие клавиши «Alt  +  ]» для гайда."""
    from PIL import Image, ImageDraw
    import render
    keys = [m.capitalize() for m in combo.get("mods", [])] + [
        combo.get("name", "?").upper() if len(combo.get("name", "")) == 1 else combo.get("name", "?").capitalize()]
    f = render.font(30)
    pad, gap, h = 26, 54, 74
    widths = [max(h, int(f.getlength(k)) + 2 * pad) for k in keys]
    total = sum(widths) + gap * (len(keys) - 1)
    img = Image.new("RGBA", (width, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = (width - total) // 2
    for n, (k, w) in enumerate(zip(keys, widths)):
        d.rounded_rectangle((x, 8, x + w, h + 8), 12, fill=(12, 13, 16, 255))              # тень
        d.rounded_rectangle((x, 0, x + w, h), 12, fill=(43, 47, 57, 255), outline=(217, 164, 65, 255), width=2)
        d.rounded_rectangle((x + 6, 5, x + w - 6, h - 12), 9, fill=(52, 57, 69, 255))     # «колпачок»
        d.text((x + w / 2, h / 2 - 4), k, font=f, fill=(236, 238, 242, 255), anchor="mm")
        x += w
        if n < len(keys) - 1:
            d.text((x + gap / 2, h / 2), "+", font=render.font(28), fill=(217, 164, 65, 255), anchor="mm")
            x += gap
    return img


def make_example(app, width=560):
    """Пример окна ритуала с ценами — из настоящих иконок и цен (если они уже скачаны)."""
    import cv2
    import numpy as np
    from PIL import Image
    import render
    from matcher import Matcher

    bg = cv2.imread(str(RES_DIR / "selftest_bg.png"))
    if bg is None:
        return None
    m = Matcher([])
    g = m.grid(bg, 52.6) or {"cell": 52.6, "ox": 3, "oy": 3}
    c, ox, oy = g["cell"], g["ox"], g["oy"]
    cfg = app.cfg
    t = {**{"jackpot_div": 2.0, "good_chaos": 5, "mid_chaos": 1}, **cfg.get("tiers", {})}

    def tier_of(v):
        ch = app.db.to_chaos(v) if app.db else v * 30
        return "jackpot" if v >= t["jackpot_div"] else "good" if ch >= t["good_chaos"] else \
            "mid" if ch >= t["mid_chaos"] else "trash"

    # выбираем по предмету на каждый цвет из скачанных
    picks = []
    if app.matcher:
        by_tier = {}
        for tpl in app.matcher.templates:
            if tpl.cw * tpl.ch > 6 or tpl.entry.get("ambiguous"):
                continue
            by_tier.setdefault(tier_of(tpl.entry["value"]), []).append(tpl)
        for tier in ("jackpot", "good", "mid", "trash"):
            lst = by_tier.get(tier, [])
            big = [x for x in lst if 4 <= x.cw * x.ch <= 6 and x.cw == 2]   # крупные — ценник влезает
            lst = big or lst
            if lst:
                picks.append(sorted(lst, key=lambda x: x.entry["name"])[len(lst) // 2])
    img = bg.copy()
    results, col_x = [], 0.5
    for tpl in picks:
        w, h = int(round(tpl.cw * c)), int(round(tpl.ch * c))
        x, y = int(round(ox + round(col_x) * c)), int(round(oy + 1 * c))
        img[y + 1:y + h - 1, x + 1:x + w - 1] = NAVY
        art = cv2.resize(tpl.rgba, (w, h), interpolation=cv2.INTER_AREA)
        a = art[:, :, 3:4].astype(np.float32) / 255
        roi = img[y:y + h, x:x + w].astype(np.float32)
        img[y:y + h, x:x + w] = (art[:, :, :3] * a + roi * (1 - a)).astype(np.uint8)
        v = tpl.entry["value"]
        tier = tier_of(v)
        text = (app.db.fmt(v) if app.db else f"{v:.2f} div")
        results.append({"x": x, "y": y, "w": w, "h": h, "tier": tier,
                        "text": ("★ " if tier == "jackpot" else "") + text})
        col_x += tpl.cw + (0 if tpl.cw >= 2 else 1)
    if not results:  # иконок ещё нет — рисуем заглушки
        for n, (tier, text) in enumerate((("jackpot", "★ 6.7 div"), ("good", "11c"), ("mid", "1.7c"), ("trash", "0.2c"))):
            x, y = int(round(ox + (n * 2 + 0) * c)), int(round(oy + 1 * c))
            w = h = int(round(2 * c))
            img[y + 1:y + h - 1, x + 1:x + w - 1] = NAVY
            results.append({"x": x, "y": y, "w": w, "h": h, "tier": tier, "text": text})
    base = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).convert("RGBA")
    style = {"colors": cfg.get("colors"), "glow": True, "pulse": False, "label_alpha": cfg.get("label_alpha", 0.82),
             "label_position": cfg.get("label_position", "inside"), "label_font_size": 0}
    H = int(oy + 5 * c)
    top = 44
    canvas = Image.new("RGBA", (base.width, H + top), (11, 12, 16, 255))
    canvas.paste(base.crop((0, 0, base.width, H)), (0, top))
    scene = render.build_scene(canvas.width, canvas.height, (0, top), results,
                               None, style)
    canvas.alpha_composite(scene.frame_at(0.3))
    k = width / canvas.width
    return canvas.resize((width, int(canvas.height * k)), Image.LANCZOS)


class Guide:
    def __init__(self, app):
        from dashboard import combo_label
        self.app = app
        h = app.cfg["hotkeys"]
        k = lambda a: combo_label(h.get(a))
        self.pages = [
            (tr("Добро пожаловать!"),
             tr("Exile Appraiser подписывает цены предметов в окне награды ритуала (Favours) прямо "
             "поверх игры. Сразу видно, что стоит забрать, а что — мусор.\n\n"
             "Цены берутся с poe.ninja и обновляются сами. Программа только смотрит на экран: "
             "в игру и её файлы не вмешивается."), "example"),
            (tr("Шаг 1. Подготовь игру"),
             tr("• В настройках игры: Options → Graphics → Display Mode → Windowed Fullscreen.\n"
                "  В обычном полноэкранном режиме подсказки поверх игры не видны.\n\n"
                "• Окно ритуала программа находит сама — на любом языке игры и при любом разрешении. "
                "Если вдруг не нашла — один раз нажми {sel} и обведи окно мышкой.").format(sel=k("select")), None),
            (tr("Шаг 2. Проверь цены"),
             tr("1. Заверши ритуал и открой награду (Favours).\n"
                "2. Нажми {scan}.\n"
                "3. На каждом предмете появится цена. Нажми {scan} ещё раз или {hide} — подсказки исчезнут.\n\n"
                "Первый раз программа пару секунд подбирает размер клеток — дальше всё мгновенно."
                ).format(scan=k("scan"), hide=k("hide")), "keys"),
            (tr("Что значат цвета"),
             tr("Золото, пульсирует — джекпот, забирай в первую очередь.\n"
             "Зелёный — дорогой предмет.\n"
             "Голубой — средняя цена.\n"
             "Красный — почти ничего не стоит.\n\n"
             "▲▼ — цена за неделю выросла или упала. «?» — на рынке мало лотов, цену стоит перепроверить.\n"
             "Пороги и цвета меняются в панели, вкладка «Вид»."), "example"),
            (tr("Реролл и покупки — сами"),
             tr("• Сделал реролл — старые цены гаснут, через секунду-две встают новые. Ничего нажимать не нужно.\n"
                "• Купил предмет — его цена исчезнет. Закрыл окно — исчезнут все подсказки.\n"
                "• Вещь без подписи или со «?» — наведи на неё курсор: цена встанет по названию из подсказки игры.\n"
                "• Дорогая вещь на красном фоне (не хватает трибьюта) — «ОТЛОЖИ», чтобы не потерять её при реролле.\n"
                "• На джекпот играет тихий звук (меняется в разделе «Звук»)."), None),
            (tr("Ещё четыре режима"),
             tr("Таблички — наведи курсор на табличку в тайнике или инвентаре: под подсказкой игры появится оценка "
                "по лотам трейда (джекпот, хорошая, средняя, обычная) и пометки Irradiated для фарма.\n\n"
                "Экспедиция — нажми {scan} в окне рецептов Runeshape: у каждой награды появится цена. "
                "В логбуке (Uncharted Waters) слухи острова получают оценку.\n\n"
                "Карты — наведи курсор на вейстоун: сводка статов, «для экспедиции», если подходит, "
                "и «⚠ ОПАСНО», если на карте опасные моды.\n\n"
                "Боссы — наведи на фрагмент, ключ или линейный гем: кто босс и что с него дороже всего.\n\n"
                "Текст с экрана читается на языке клиента игры (язык — в «Сервисе»).").format(scan=k("scan")), None),
            (tr("Где всё настроить"),
             tr("Панель открывается ярлыком на рабочем столе, кликом по иконке-ценнику возле часов или клавишей "
                "{settings}.\n\n"
                "Слева в панели — режимы: «Ритуал», «Таблички», «Экспедиция», «Карты». У каждого свой переключатель "
                "и свои настройки; ненужный режим можно выключить.\n\n"
                "Крестик прячет панель в трей — программа продолжает работать. Пока игра не на переднем плане, "
                "она ничего не снимает и не нагружает ПК.\n\n"
                "Этот гайд всегда можно открыть снова: «Главная» → «Гайд для новичков».\n\n"
                "Удачных ритуалов!").format(settings=k("settings")), None),
        ]
        self.i = 0
        self._build()

    def _build(self):
        w = self.win = tk.Toplevel(self.app.root)
        w.title(tr("Как пользоваться — Exile Appraiser"))
        w.configure(bg=T.BG)
        w.resizable(False, False)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.finish)
        T.dark_titlebar(w)
        top = ttk.Frame(w, padding=(22, 18, 22, 0))
        top.pack(fill="x")
        self.step = ttk.Label(top, text="", style="Sub.TLabel")
        self.step.pack(anchor="w")
        self.title = ttk.Label(top, text="", style="Head.TLabel")
        self.title.pack(anchor="w", pady=(2, 8))
        bar = ttk.Frame(w, padding=(22, 8, 22, 18))
        bar.pack(side="bottom", fill="x")          # кнопки — первыми снизу: их никогда не обрежет
        self.dots = tk.Canvas(w, height=18, bg=T.BG, highlightthickness=0)
        self.dots.pack(side="bottom", fill="x", pady=(10, 0))
        card = ttk.Frame(w, style="Card.TFrame", padding=(18, 14))
        card.pack(fill="both", expand=True, padx=22)
        self.text = ttk.Label(card, text="", style="Card.TLabel", wraplength=560, justify="left")
        self.text.pack(anchor="w")
        self.pic = tk.Label(card, bg=T.PANEL, bd=0)
        self.pic.pack(pady=(12, 0))
        self.show_again = tk.BooleanVar(value=not self.app.cfg.get("guide_done", False))
        ttk.Checkbutton(bar, text=tr("Показывать при запуске"), variable=self.show_again,
                        style="TCheckbutton").pack(side="left")
        self.next_btn = ttk.Button(bar, text=tr("Далее"), style="Accent.TButton", command=self.next)
        self.next_btn.pack(side="right")
        self.back_btn = ttk.Button(bar, text=tr("Назад"), command=self.back)
        self.back_btn.pack(side="right", padx=8)
        w.bind("<Right>", lambda e: self.next())
        w.bind("<Left>", lambda e: self.back())
        w.bind("<Escape>", lambda e: self.finish())
        self._example = None
        # высота окна — по самой высокой странице, чтобы при листании ничего не обрезалось
        hh = 0
        for i in range(len(self.pages)):
            self.i = i
            self.render()
            w.update_idletasks()
            hh = max(hh, w.winfo_reqheight())
        self.i = 0
        self.render()
        ww = 640
        hh = min(hh, w.winfo_screenheight() - 80)
        self._height = hh
        w.geometry(f"{ww}x{hh}+{(w.winfo_screenwidth() - ww) // 2}+{max(20, (w.winfo_screenheight() - hh) // 3)}")
        w.focus_force()

    def render(self):
        title, text, pic = self.pages[self.i]
        self.step.config(text=tr("Шаг {n} из {total}").format(n=self.i + 1, total=len(self.pages)))
        self.title.config(text=title)
        self.text.config(text=text)
        if pic == "keys":
            from PIL import ImageTk
            self._keys_img = ImageTk.PhotoImage(make_keys(self.app.cfg["hotkeys"]["scan"]))
            self.pic.config(image=self._keys_img)
            self.pic.pack(pady=(18, 0))
        elif pic == "example":
            if self._example is None:
                try:
                    from PIL import ImageTk
                    img = make_example(self.app)
                    self._example = ImageTk.PhotoImage(img) if img else False
                    if not self.app.matcher:   # цены ещё грузятся — потом нарисуем с настоящими иконками
                        self._example_tmp, self._example = self._example, None
                except Exception:
                    self._example = False
            shown = self._example or getattr(self, "_example_tmp", None)
            self.pic.config(image=shown or "")
            if shown:
                self.pic.pack(pady=(12, 0))
        else:
            self.pic.config(image="")
            self.pic.pack_forget()
        if getattr(self, "_height", None):             # страница выросла (например, догрузились иконки)
            self.win.update_idletasks()
            need = min(self.win.winfo_reqheight(), self.win.winfo_screenheight() - 80)
            if need > self._height:
                self._height = need
                self.win.geometry(f"640x{need}")
        self.back_btn.state(["!disabled"] if self.i else ["disabled"])
        self.next_btn.config(text=tr("Начать") if self.i == len(self.pages) - 1 else tr("Далее"))
        d = self.dots
        d.delete("all")
        n = len(self.pages)
        x0 = 320 - n * 9
        for k in range(n):
            col = T.GOLD if k == self.i else T.BORDER
            d.create_oval(x0 + k * 18, 5, x0 + k * 18 + 8, 13, fill=col, outline="")

    def next(self):
        if self.i < len(self.pages) - 1:
            self.i += 1
            self.render()
        else:
            self.finish()

    def back(self):
        if self.i:
            self.i -= 1
            self.render()

    def finish(self):
        self.app.cfg["guide_done"] = not self.show_again.get()
        self.app.save()
        self.win.destroy()
