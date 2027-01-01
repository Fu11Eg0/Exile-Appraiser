"""Главное окно программы (панель): статус, быстрые действия и все настройки.

Открывается кликом по ярлыку, по иконке в трее или горячей клавишей. Крестик прячет окно в трей —
прайс-чекер продолжает работать.
"""
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, ttk

import numpy as np

import theme as T
from i18n import tr

ACTION_LABELS = {
    "scan":     tr("Показать / спрятать цены"),
    "select":   tr("Выбрать область окна ритуала"),
    "hide":     tr("Спрятать цены"),
    "refresh":  tr("Обновить цены с poe.ninja"),
    "settings": tr("Открыть эту панель"),
    "debug":    tr("Отладка: сохранить скрин и совпадения"),
    "copy":     tr("Точная проверка (игра копирует текст предмета, Ctrl+C)"),
    "stash":    tr("Поиск в тайнике: таблички и карты (круговое меню)"),
    "quit":     tr("Выйти из программы"),
}

AUTO_MODES = [
    ("off",          tr("Выключен"), tr("цены только по нажатию клавиши")),
    ("after_hotkey", tr("После нажатия"), tr("нажал один раз — дальше цены обновляются сами после реролла")),
    ("always",       tr("Всегда"), tr("цены появляются сами, как только откроешь окно ритуала")),
]

AUTHOR = "Fu11Eg0"

PALETTES = {
    "ritual":     (tr("Ритуал (по умолчанию)"), {"jackpot": "#FFC832", "good": "#35E07A", "mid": "#8AB4F8", "trash": "#FF5050"}),
    "neon":       (tr("Неон"),                  {"jackpot": "#FFE14D", "good": "#00F5A0", "mid": "#00D1FF", "trash": "#FF3D7F"}),
    "soft":       (tr("Пастель"),               {"jackpot": "#F6D38B", "good": "#9FE2B0", "mid": "#A9C7F5", "trash": "#F2A0A0"}),
    "colorblind": (tr("Для дальтоников"),       {"jackpot": "#E69F00", "good": "#009E73", "mid": "#56B4E9", "trash": "#CC79A7"}),
    "gold":       (tr("Монохром: золото"),      {"jackpot": "#FFE27A", "good": "#D08A2A", "mid": "#B5B5B5", "trash": "#6E6E6E"}),
    "rarity":     (tr("Редкость предметов PoE"), {"jackpot": "#FF8A2A", "good": "#FFFF77", "mid": "#8888FF", "trash": "#C8C8C8"}),
    "blood":      (tr("Кровь и пепел"),         {"jackpot": "#FFD24A", "good": "#FF6B4A", "mid": "#D9B38C", "trash": "#A05252"}),
    "ice":        (tr("Лёд"),                   {"jackpot": "#F2FBFF", "good": "#4FE3FF", "mid": "#7F9BFF", "trash": "#7A8899"}),
    "synth":      (tr("Синтвейв"),              {"jackpot": "#FFD319", "good": "#FF2E97", "mid": "#B26BFF", "trash": "#6B6BB0"}),
    "forest":     (tr("Лес"),                   {"jackpot": "#F4D35E", "good": "#7BD350", "mid": "#6FC2B4", "trash": "#A07C6A"}),
    "contrast":   (tr("Максимальный контраст"), {"jackpot": "#FFFF00", "good": "#00FF66", "mid": "#00E5FF", "trash": "#FF2D2D"}),
}

TIER_LABELS = [("mythic", tr("Мифик")), ("jackpot", tr("Джекпот")), ("good", tr("Дорого")), ("mid", tr("Средне")),
               ("trash", tr("Дёшево"))]
MYTHIC_COLOR = "#E58CFF"     # мифик в таблице цен; в игре у него радужная переливающаяся рамка

EXCHANGE_LABELS = {
    "Ritual": tr("Омены и саги"), "Currency": tr("Валюта"), "Essences": tr("Эссенции"), "SoulCores": tr("Ядра душ"),
    "Runes": tr("Руны"), "Abyss": tr("Кости Бездны"), "Fragments": tr("Фрагменты"), "UncutGems": tr("Неогранённые камни"),
    "Idols": tr("Идолы"), "Breach": tr("Катализаторы"), "Delirium": tr("Жидкие эмоции"), "Expedition": tr("Экспедиция"),
    "LineageSupportGems": tr("Камни родословной"),
    "Verisium": tr("Верисий и сплавы"), "Forgemarks": tr("Кузнечные и кровавые метки"),
}
UNIQUE_LABELS = {
    "UniqueWeapons": tr("Уники: оружие"), "UniqueArmours": tr("Уники: броня"), "UniqueAccessories": tr("Уники: бижутерия"),
    "UniqueFlasks": tr("Уники: флаконы"), "UniqueCharms": tr("Уники: обереги"), "UniqueJewels": tr("Уники: самоцветы"),
    "UniqueSanctumRelics": tr("Уники: реликвии"), "UniqueTablets": tr("Уники: таблички"),
}

STARTUP_LNK = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/Exile Appraiser.lnk"
# программа называлась PoE2 Ritual Pricer (и exe лежал в другой папке): старый ярлык автозапуска убираем,
# а новый создаём заново на текущий exe — см. make_autostart()
_OLD_LNK = STARTUP_LNK.with_name("PoE2 Ritual Pricer.lnk")


def make_autostart(app_dir):
    """Ярлык автозапуска на текущую программу (--tray)."""
    from paths import FROZEN
    q = lambda path: "'" + str(path).replace("'", "''") + "'"  # кавычки в пути не ломают команду
    if FROZEN:
        exe = Path(sys.executable)
        target, args, wd, icon = exe, "--tray", exe.parent, exe
    else:
        d = Path(app_dir)
        target, args, wd, icon = d / ".venv/Scripts/pythonw.exe", "main.py --tray", d, d / "icon.ico"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(STARTUP_LNK)});"
          f"$s.TargetPath={q(target)};$s.Arguments='{args}';"
          f"$s.WorkingDirectory={q(wd)};$s.IconLocation={q(icon)};$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000)


def migrate_autostart(app_dir):
    """Был автозапуск под старым именем → ставим его заново под новым (на новый exe)."""
    try:
        if _OLD_LNK.exists():
            _OLD_LNK.unlink()
            if not STARTUP_LNK.exists():
                make_autostart(app_dir)
    except Exception:
        pass


def combo_label(b: dict | None) -> str:
    if not b:
        return "—"
    parts = [m.capitalize() for m in b.get("mods", [])]
    name = b.get("name", "?")
    parts.append(name.upper() if len(name) == 1 else name.capitalize())
    return " + ".join(parts)


NAV = [
    ("home",       tr("Главная"),    tr("Режимы программы, состояние и быстрые действия")),
    ("ritual",     tr("Ритуал"),     tr("Цены на награды ритуала — прямо на предметах")),
    ("tablets",    tr("Таблички"),   tr("Оценка табличек при наведении и отбор Irradiated для фарма")),
    ("expedition", tr("Экспедиция"), tr("Цены рецептов Runeshape и оценка слухов острова")),
    ("waystones",  tr("Карты"),      tr("Сводка вейстоуна при наведении: экспедиция и опасные моды")),
    ("bosses",     tr("Боссы"),      tr("Что падает с боссов и почём: наведи на фрагмент, ключ или линейный гем")),
    ("prices",     tr("Цены"),       tr("Все цены с poe.ninja: поиск и сортировка")),
    ("keys",       tr("Клавиши"),    tr("Горячие клавиши и проверка, не заняты ли они игрой")),
    ("look",       tr("Вид"),        tr("Тема программы, валюта цен, палитры и цвета рамок")),
    ("overlay",    tr("Оверлей"),    tr("Размер, ценники, эффекты и запись экрана")),
    ("sound",      tr("Звук"),       tr("Звук джекпота")),
    ("league",     tr("Лига"),       tr("Лига, автообновление цен и категории предметов")),
    ("service",    tr("Сервис"),     tr("Язык, обновления, отчёт об ошибке и файлы")),
]
# Меню по группам: режимы (что программа умеет) → общее → редкие настройки в раскрывающемся «Дополнительно».
NAV_GROUPS = [(None, ("home",)), (tr("Режимы"), ("ritual", "tablets", "expedition", "waystones", "bosses")),
              (tr("Общее"), ("prices", "keys", "look"))]
MAIN_NAV = tuple(k for _, keys in NAV_GROUPS for k in keys)
# режим → ключ настройки, который его включает
MODES = {"ritual": "ritual", "tablets": "tablets", "expedition": "expedition", "waystones": "waystones",
         "bosses": "bosses"}
OLD_TABS = {"scan": "ritual"}            # вкладки до разделения на режимы


def level_color(level):
    return {"ok": T.GREEN, "warn": T.ORANGE, "bad": T.RED, "off": T.OFF, "gold": T.GOLD}.get(level, T.MUTED)


class Dashboard:
    TABS = [k for k, _, _ in NAV] + list(OLD_TABS)

    def __init__(self, app):
        self.app = app
        self.cfg = app.cfg
        self.root = app.root
        self.key_buttons: dict[str, ttk.Button] = {}
        self.key_hints: dict[str, ttk.Label] = {}
        self.capturing = None
        self.current = None
        self.previews = []
        self._build()

    # ================= каркас: меню слева + страница справа =================
    def _build(self, rebuild=False):
        r = self.root
        r.title("Exile Appraiser")
        r.configure(bg=T.BG)
        r.minsize(900, 660)
        if not rebuild:
            r.geometry("1000x800")
        r.protocol("WM_DELETE_WINDOW", self.hide)
        from PIL import ImageTk
        try:
            from tray import make_icon_image
            self._icon_big = ImageTk.PhotoImage(make_icon_image(44))
            self._icon_win = ImageTk.PhotoImage(make_icon_image(64))
            r.iconphoto(True, self._icon_win)
        except Exception:
            self._icon_big = None

        # ---------- левое меню ----------
        side = tk.Frame(r, bg=T.SIDEBAR, width=226)
        side.pack(side="left", fill="y")
        self._side = side
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=T.SIDEBAR)
        brand.pack(fill="x", padx=16, pady=(18, 20))
        if self._icon_big:
            tk.Label(brand, image=self._icon_big, bg=T.SIDEBAR).pack(side="left", padx=(0, 10))
        box = tk.Frame(brand, bg=T.SIDEBAR)
        box.pack(side="left")
        tk.Label(box, text="Exile Appraiser", bg=T.SIDEBAR, fg=T.TEXT, font=("Segoe UI Semibold", 12)).pack(anchor="w")
        tk.Label(box, text=f"PoE 2  •  v{self.app.version}", bg=T.SIDEBAR, fg=T.MUTED,
                 font=T.FONT_SMALL).pack(anchor="w")

        import icons
        self.nav = {}
        self.nav_dots = {}
        main_box = tk.Frame(side, bg=T.SIDEBAR)
        main_box.pack(fill="x")
        group_of = {}
        for title, keys in NAV_GROUPS:
            box = tk.Frame(main_box, bg=T.SIDEBAR)
            box.pack(fill="x")
            if title:
                tk.Label(box, text=title.upper(), bg=T.SIDEBAR, fg=T.MUTED, font=("Segoe UI", 8, "bold")
                         ).pack(anchor="w", padx=(25, 0), pady=(12, 3))
            for k in keys:
                group_of[k] = box
        more = tk.Frame(side, bg=T.SIDEBAR, cursor="hand2")
        more.pack(fill="x", padx=10, pady=(10, 1))
        self._more_lbl = tk.Label(more, text="", bg=T.SIDEBAR, fg=T.MUTED, font=T.FONT_SMALL, cursor="hand2")
        self._more_lbl.pack(side="left", padx=(15, 0), pady=4)
        for w in (more, self._more_lbl):
            w.bind("<Button-1>", lambda e: self._toggle_more())
        self._more_box = tk.Frame(side, bg=T.SIDEBAR)
        for key, title, _ in NAV:
            row = tk.Frame(group_of.get(key, self._more_box), bg=T.SIDEBAR, cursor="hand2")
            row.pack(fill="x", padx=10, pady=1)
            bar = tk.Frame(row, width=3, bg=T.SIDEBAR)
            bar.pack(side="left", fill="y")
            imgs = (ImageTk.PhotoImage(icons.nav_icon(key, T.MUTED)), ImageTk.PhotoImage(icons.nav_icon(key, T.GOLD)))
            ic = tk.Label(row, image=imgs[0], bg=T.SIDEBAR)
            ic.pack(side="left", padx=(12, 11), pady=9)
            tx = tk.Label(row, text=title, bg=T.SIDEBAR, fg=T.MUTED, font=T.FONT)
            tx.pack(side="left")
            ws = [row, ic, tx]
            if key in MODES:                    # точка справа: режим включён / выключен
                d = tk.Label(row, bg=T.SIDEBAR)
                d.pack(side="right", padx=(0, 12))
                self.nav_dots[key] = d
                ws.append(d)
            self.nav[key] = (row, bar, ic, tx, imgs)
            for w in ws:
                w.bind("<Button-1>", lambda e, k=key: self.select(k))
                w.bind("<Enter>", lambda e, k=key: self._nav_hover(k, True))
                w.bind("<Leave>", lambda e, k=key: self._nav_hover(k, False))

        self._show_more(bool(self.cfg.get("nav_more", False)), save=False)

        bottom = tk.Frame(side, bg=T.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=18, pady=16)
        self.badge = tk.Label(bottom, text=tr("● работает"), bg=T.SIDEBAR, fg=T.GREEN, font=T.FONT_SMALL,
                              cursor="hand2")
        self.badge.pack(anchor="w")
        self.badge.bind("<Button-1>", lambda e: self.select("home"))
        self._mode_imgs = {}
        tk.Label(bottom, text=f"by {AUTHOR}", bg=T.SIDEBAR, fg=T.GOLD, font=("Segoe UI", 9, "italic")).pack(
            anchor="w", pady=(2, 0))

        # ---------- страница ----------
        main = ttk.Frame(r)
        main.pack(side="left", fill="both", expand=True)
        self._main = main
        head = ttk.Frame(main, padding=(22, 16, 22, 10))
        head.pack(fill="x")
        self.page_title = ttk.Label(head, text="", style="Head.TLabel")
        self.page_title.grid(row=0, column=0, sticky="w")
        self.status = ttk.Label(head, text=tr("Загружаю цены…"), style="Sub.TLabel", anchor="e")
        self.status.grid(row=0, column=1, sticky="e")
        self.page_sub = ttk.Label(head, text="", style="Sub.TLabel")
        self.page_sub.grid(row=1, column=0, columnspan=2, sticky="w")
        head.columnconfigure(1, weight=1)

        body = ttk.Frame(main, style="Card.TFrame")
        body.pack(fill="both", expand=True, padx=(0, 14), pady=(0, 14))
        self.frames, self.pages = {}, {}
        for key, _, _ in NAV:
            if key == "prices":       # у таблицы своя прокрутка
                f = ttk.Frame(body, style="Card.TFrame", padding=(14, 14))
                page = f
            else:
                f = T.ScrollFrame(body)
                page = f.inner
            self.frames[key], self.pages[key] = f, page
        self.mode_ui = {}
        self._make_vars()
        self._home(self.pages["home"])
        self._ritual(self.pages["ritual"])
        self._tablets(self.pages["tablets"])
        self._expedition(self.pages["expedition"])
        self._waystones(self.pages["waystones"])
        self._bosses(self.pages["bosses"])
        self._prices(self.pages["prices"])
        self._keys(self.pages["keys"])
        self._look(self.pages["look"])
        self._overlay(self.pages["overlay"])
        self._sound(self.pages["sound"])
        self._league(self.pages["league"])
        self._service(self.pages["service"])
        self.select("home")
        self.refresh_status()
        self.refresh_modes()

    def _show_more(self, on, save=True):
        self._more_open = on
        self._more_lbl.config(text=(tr("Дополнительно") + ("  ▾" if on else "  ▸")).upper())
        if on:
            self._more_box.pack(fill="x", after=self._more_lbl.master)
        else:
            self._more_box.pack_forget()
        if save and bool(self.cfg.get("nav_more", False)) != on:
            self.cfg["nav_more"] = on
            self.app.save()

    def _toggle_more(self):
        if self._more_open and self.current not in MAIN_NAV:
            self.select("home")              # прячем раздел, в котором сейчас стоим, — уходим на главную
        self._show_more(not self._more_open)

    def rebuild(self):
        """Перерисовывает окно целиком — после смены темы оформления. Открытая страница сохраняется."""
        page = self.current or "home"
        self._cancel_capture()
        self._hide_confirm()
        for w in (getattr(self, "_side", None), getattr(self, "_main", None)):
            if w is not None:
                w.destroy()
        self.key_buttons, self.key_hints, self.previews = {}, {}, []
        self.current = None
        self._leagues_loaded = False
        if hasattr(self, "_prev_scene"):
            del self._prev_scene
        T.apply(self.root)
        self._build(rebuild=True)
        self.select(page)
        if self.root.winfo_viewable():
            T.dark_titlebar(self.root)
            if page == "league":
                self._load_leagues()

    def _set_ui_theme(self):
        names = {tr(v["name"]): k for k, v in T.THEMES.items()}
        key = names.get(self.ui_theme_var.get())
        if not key or key == T.CURRENT:
            return
        self.cfg["ui_theme"] = key
        self.app.save()
        T.set_theme(key)
        self.root.after(10, self.rebuild)       # после того как список закроется

    def _nav_hover(self, key, on):
        if key == self.current:
            return
        row, bar, ic, tx, _ = self.nav[key]
        bg = T.HOVER if on else T.SIDEBAR
        for w in (row, bar, ic, tx) + ((self.nav_dots[key],) if key in self.nav_dots else ()):
            w.config(bg=bg)
        tx.config(fg=T.TEXT if on else T.MUTED)

    def select(self, key):
        key = OLD_TABS.get(key, key)
        if key not in self.frames:
            return
        if key not in MAIN_NAV and not getattr(self, "_more_open", True):
            self._show_more(True)            # открыли раздел из «Дополнительно» (например, из уведомления)
        if self.current == key:
            return
        if self.current:
            self.frames[self.current].pack_forget()
        self.current = key
        for k, (row, bar, ic, tx, imgs) in self.nav.items():
            active = k == key
            bg = T.PANEL if active else T.SIDEBAR
            for w in (row, ic, tx) + ((self.nav_dots[k],) if k in self.nav_dots else ()):
                w.config(bg=bg)
            bar.config(bg=T.GOLD if active else bg)
            ic.config(image=imgs[1] if active else imgs[0])
            tx.config(fg=T.GOLD if active else T.MUTED, font=T.FONT_B if active else T.FONT)
        title, sub = next((t, s) for k, t, s in NAV if k == key)
        self.page_title.config(text=title)
        self.page_sub.config(text=sub)
        self.frames[key].pack(fill="both", expand=True)
        if key == "prices":
            self.refresh_table()
        elif key == "league" and not getattr(self, "_leagues_loaded", False):
            self._load_leagues()
        elif key == "home":
            self.refresh_indicators()
        elif key == "bosses":
            self._bosses_fill()
        if key in MODES or key == "home":
            self.refresh_modes()

    def show(self, tab=None):
        self.root.deiconify()
        T.dark_titlebar(self.root)
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(200, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()
        if tab in self.TABS:
            self.select(tab)
        self.refresh_modes()
        if tab == "league" or not getattr(self, "_leagues_loaded", False):
            self._load_leagues()
        self.refresh_status()

    def hide(self):
        self._cancel_capture()
        self._hide_confirm()
        self.root.withdraw()

    def save(self, what=None):
        self.app.save()
        self.app.on_settings_changed(what)

    # ================= Главная =================
    def _home(self, p):
        c = T.card(p, tr("Режимы"), tr("Что умеет программа. Нажми на режим — откроются его настройки."))
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill="x", pady=(4, 0))
        self.mode_tiles = {}
        for n, key in enumerate(MODES):
            title, sub = next((t, s_) for k, t, s_ in NAV if k == key)
            tile = tk.Frame(grid, bg=T.PANEL_2, padx=11, pady=12, cursor="hand2",
                            highlightthickness=1, highlightbackground=T.BORDER)
            col = n % 3                                  # три плитки в ряд — названия не обрезаются
            tile.grid(row=n // 3, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0),
                      pady=(0 if n < 3 else 8, 0))
            grid.columnconfigure(col, weight=1, uniform="tiles")
            top = tk.Frame(tile, bg=T.PANEL_2)
            top.pack(fill="x")
            ic = tk.Label(top, image=self._mode_img(key, 24), bg=T.PANEL_2)
            ic.pack(side="left")
            name = tk.Label(top, text=title, bg=T.PANEL_2, fg=T.TEXT, font=("Segoe UI Semibold", 11))
            name.pack(side="left", padx=(8, 0))
            st = tk.Label(tile, text="", bg=T.PANEL_2, fg=T.MUTED, font=T.FONT_SMALL, compound="left", padx=0)
            st.pack(anchor="w", pady=(8, 2))
            info = tk.Label(tile, text="", bg=T.PANEL_2, fg=T.MUTED, font=T.FONT_SMALL, justify="left",
                            anchor="w", wraplength=200)
            info.pack(anchor="w", fill="x")
            ws = (tile, top, ic, name, st, info)
            self.mode_tiles[key] = (tile, st, info, ws)
            for w in ws:
                w.bind("<Button-1>", lambda e, k=key: self.select(k))
                w.bind("<Enter>", lambda e, k=key: self._tile_hover(k, True))
                w.bind("<Leave>", lambda e, k=key: self._tile_hover(k, False))
        grid.bind("<Configure>", lambda e: [t[2].config(wraplength=max(110, e.width // 3 - 36))
                                            for t in self.mode_tiles.values()])

        c = T.card(p, tr("Состояние"))
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill="x", pady=(4, 0))
        self.indicators = {}
        for n, key in enumerate(("game", "prices", "window", "stacks", "update")):
            dot = tk.Label(grid, bg=T.PANEL)
            dot.grid(row=n, column=0, padx=(0, 10), pady=4)
            name = ttk.Label(grid, text="", style="Card.TLabel", font=T.FONT_B, width=14)
            name.grid(row=n, column=1, sticky="w")
            text = ttk.Label(grid, text="", style="Card.TLabel")
            text.grid(row=n, column=2, sticky="w")
            self.indicators[key] = (dot, name, text)
        grid.columnconfigure(2, weight=1)

        c = T.card(p, tr("Последний скан ритуала"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(6, 0))
        self.snap_img = tk.Label(row, bg=T.PANEL_2, width=46, height=12, bd=0)
        self.snap_img.pack(side="left")
        self.snap_info = ttk.Label(row, text="", style="Card.TLabel", justify="left")
        self.snap_info.pack(side="left", anchor="n", padx=(16, 0))
        self.update_snapshot()

        c = T.card(p, tr("Быстрые действия"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text=tr("Проверить цены"), style="Accent.TButton",
                   command=lambda: self._act("scan")).pack(side="left")
        ttk.Button(row, text=tr("Обновить цены"), command=lambda: self._act("refresh")).pack(side="left", padx=8)
        ttk.Button(row, text=tr("Гайд для новичков"), command=self.app.open_guide).pack(side="left")
        ttk.Label(c, text=tr("Крестик прячет панель в трей — прайс-чекер продолжает работать."),
                  style="Muted.TLabel").pack(anchor="w", pady=(8, 0))

    def _tile_hover(self, key, on):
        tile = self.mode_tiles[key][0]
        tile.config(highlightbackground=T.GOLD_DIM if on else T.BORDER)

    # ================= Режимы: общие детали страниц =================
    def _mode_img(self, key, size, color=None):
        k = (key, size, color or T.GOLD)
        if k not in self._mode_imgs:
            import icons
            from PIL import ImageTk
            self._mode_imgs[k] = ImageTk.PhotoImage(icons.nav_icon(key, color or T.GOLD, size))
        return self._mode_imgs[k]

    def _make_vars(self):
        """Переменные настроек, которые встречаются на нескольких страницах (режимы, оверлей)."""
        g = self.cfg.get
        self.mode_vars = {k: tk.BooleanVar(value=g(cfg_key, True)) for k, cfg_key in MODES.items()}
        self.glow = tk.BooleanVar(value=g("overlay_glow", True))
        self.pulse = tk.BooleanVar(value=g("jackpot_pulse", True))
        self.scan_status = tk.BooleanVar(value=g("scan_status", True))
        self.defer_hint = tk.BooleanVar(value=g("defer_hint", True))
        self.hide_trash = tk.BooleanVar(value=g("hide_trash", False))
        self.show_trend = tk.BooleanVar(value=g("show_trend", True))
        self.show_conf = tk.BooleanVar(value=g("show_confidence", True))
        self.read_stacks = tk.BooleanVar(value=g("read_stacks", True))
        self.rumours = tk.BooleanVar(value=g("rumours", True))
        self.hover_price = tk.BooleanVar(value=g("hover_price", True))
        self.tablet_farm = tk.BooleanVar(value=g("tablet_farm", True))
        self.tablet_farm_exp = tk.BooleanVar(value=g("tablet_farm_exp", True))
        self.waystone_exp = tk.BooleanVar(value=g("waystone_exp", True))
        self.waystone_danger = tk.BooleanVar(value=g("waystone_danger", True))
        self.mark_unknown = tk.BooleanVar(value=g("mark_unknown", False))
        self._dyn_steps = []

    def _mode_hero(self, p, key):
        """Шапка страницы режима: значок, название, описание и переключатель «включено»."""
        title, sub = next((t, s_) for k, t, s_ in NAV if k == key)
        hero = ttk.Frame(p, style="Card.TFrame", padding=(14, 8, 14, 14))
        hero.pack(fill="x")
        tk.Label(hero, image=self._mode_img(key, 40), bg=T.PANEL).pack(side="left", padx=(0, 14))
        T.Toggle(hero, self.mode_vars[key], command=lambda: self._toggle_mode(key)).pack(side="right")
        mid = ttk.Frame(hero, style="Card.TFrame")
        mid.pack(side="left", fill="x", expand=True)
        state = ttk.Label(mid, text="", style="Card.TLabel", font=("Segoe UI Semibold", 13))
        state.pack(anchor="w")
        status = ttk.Label(mid, text="", style="Muted.TLabel", wraplength=540, justify="left")
        status.pack(anchor="w", pady=(2, 0))
        tk.Frame(p, bg=T.BORDER, height=1).pack(fill="x", padx=14, pady=(0, 12))
        body = ttk.Frame(p, style="Card.TFrame")
        body.pack(fill="both", expand=True)
        self.mode_ui[key] = (status, state, body)
        return body

    def _steps(self, p, title, steps):
        """Карточка «как это работает»: пронумерованные шаги. Возвращает (карточку, подписи шагов)."""
        c = T.card(p, title)
        labels = []
        for n, text in enumerate(steps, 1):
            row = ttk.Frame(c, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            cv = tk.Canvas(row, width=24, height=24, bg=T.PANEL, highlightthickness=0, bd=0)
            cv.create_oval(1, 1, 23, 23, fill=T.PANEL_2, outline=T.GOLD_DIM)
            cv.create_text(12, 12, text=str(n), fill=T.GOLD, font=("Segoe UI", 9, "bold"))
            cv.pack(side="left", anchor="n", padx=(0, 10))
            lbl = ttk.Label(row, text=text, style="Card.TLabel", wraplength=640, justify="left")
            lbl.pack(side="left", anchor="w", fill="x")
            labels.append(lbl)
        return c, labels

    @staticmethod
    def _checks(c, items, command):
        for var, text in items:
            ttk.Checkbutton(c, text=text, variable=var, command=command).pack(anchor="w")

    def _toggle_mode(self, key):
        self.cfg[MODES[key]] = bool(self.mode_vars[key].get())
        self.save("modes")
        self.refresh_modes()

    @staticmethod
    def _set_enabled(w, on):
        for ch in w.winfo_children():
            if isinstance(ch, ttk.Widget) and not isinstance(ch, (ttk.Frame, ttk.Label)):
                try:
                    ch.state(["!disabled"] if on else ["disabled"])
                except tk.TclError:
                    pass
            Dashboard._set_enabled(ch, on)

    def _mode_summary(self, key):
        """(короткий статус для плитки, подробная строка для шапки страницы)."""
        h = self.cfg["hotkeys"]
        scan = combo_label(h.get("scan"))
        if key == "ritual":
            modes = {v: t for v, t, _ in AUTO_MODES}
            win = tr("окно найдено") if self.cfg.get("region") else tr("окно найдётся само")
            auto = modes.get(self.cfg.get("auto_mode", "after_hotkey"), "")
            return (tr("{k} — цены • {win}").format(k=scan, win=win),
                    tr("Клавиша цен: {k}  •  автоскан: {a}  •  {win}").format(k=scan, a=auto.lower(), win=win))
        if key == "tablets":
            import tablet_market as M
            from paths import DATA_DIR
            src = M.market_text(DATA_DIR, "tablets") or tr("цены по встроенной таблице")
            farm = tr("пометка фарма включена") if self.cfg.get("tablet_farm", True) else tr("пометка фарма выключена")
            return (tr("наведи на табличку • {src}").format(src=src),
                    tr("Оценка при наведении курсора  •  {src}  •  {farm}").format(src=src, farm=farm))
        if key == "waystones":
            import tablet_market as M
            from paths import DATA_DIR
            return (tr("наведи на карту • экспедиция и опасные моды"),
                    tr("Сводка при наведении курсора  •  годится ли для экспедиции и опасные моды"))
        if key == "bosses":
            return (tr("наведи на фрагмент, ключ или линейный гем"),
                    tr("Плашка при наведении: кто босс, где найти и что с него дороже всего"))
        rum = tr("слухи острова: да") if self.cfg.get("rumours", True) else tr("слухи острова: нет")
        return (tr("{k} — в окне рецептов • {rum}").format(k=scan, rum=rum),
                tr("Клавиша цен: {k} в окне Runeshape Combinations  •  {rum}").format(k=scan, rum=rum))

    def refresh_modes(self):
        import icons
        from PIL import ImageTk
        self._dots = getattr(self, "_dots", {})

        def dot(col):
            if col not in self._dots:
                self._dots[col] = ImageTk.PhotoImage(icons.dot(col, 10))
            return self._dots[col]
        for key, cfg_key in MODES.items():
            on = bool(self.cfg.get(cfg_key, True))
            if self.mode_vars[key].get() != on:
                self.mode_vars[key].set(on)
            try:
                short, long_ = self._mode_summary(key)
            except Exception:
                short = long_ = ""
            col = T.GREEN if on else T.OFF
            if key in self.nav_dots:
                self.nav_dots[key].config(image=dot(col))
            if key in getattr(self, "mode_tiles", {}):
                _, st, info, _ = self.mode_tiles[key]
                st.config(image=dot(col), compound="left",
                          text="  " + (tr("Включён") if on else tr("Выключен")),
                          fg=T.GREEN if on else T.MUTED)
                info.config(text=short if on else tr("не работает — включи на странице режима"))
            if key in self.mode_ui:
                status, state, body = self.mode_ui[key]
                status.config(text=long_ if on else tr("Программа не показывает этот режим и не тратит на него "
                                                        "время. Включи переключателем справа."))
                state.config(text=tr("Режим включён") if on else tr("Режим выключен"),
                             foreground=T.GREEN if on else T.MUTED)
                self._set_enabled(body, on)

    def refresh_indicators(self):
        import icons
        import status
        try:
            rows = status.compute(self.app)
        except Exception:
            return
        self._dots = getattr(self, "_dots", {})
        worst = "ok"
        for key, name, level, text in rows:
            if key not in self.indicators:
                continue
            col = level_color(level)
            if col not in self._dots:
                from PIL import ImageTk
                self._dots[col] = ImageTk.PhotoImage(icons.dot(col, 14))
            dot, nl, tl = self.indicators[key]
            dot.config(image=self._dots[col])
            nl.config(text=name)
            tl.config(text=text, foreground=T.TEXT if level != "off" else T.MUTED)
            if key in ("prices", "window") and level in ("warn", "bad"):
                worst = "bad" if level == "bad" or worst == "bad" else "warn"
        if self.app.update_info:
            self.badge.config(text=tr("● доступно обновление {v}").format(v=self.app.update_info["version"]), fg=T.GOLD)
        elif worst == "ok":
            self.badge.config(text=tr("● работает"), fg=T.GREEN)
        else:
            self.badge.config(text=tr("● есть что проверить"), fg=T.ORANGE if worst == "warn" else T.RED)

    def update_snapshot(self):
        snap = self.app.last_snapshot
        if not snap:
            self.snap_img.config(image="", text=tr("Здесь появится\nснимок последнего скана"),
                                 fg=T.MUTED, font=T.FONT_SMALL, width=46, height=12)
            self.snap_info.config(text=tr("Открой награду ритуала в игре\nи нажми {k}.").format(
                k=combo_label(self.cfg["hotkeys"].get("scan"))))
            return
        try:
            from PIL import Image, ImageTk
            import render
            img = Image.fromarray(snap["frame"][:, :, ::-1]).convert("RGBA")
            style = render.style_from_cfg(self.cfg)
            scene = render.build_scene(img.width, img.height, (0, 0), snap["results"], None, style)
            img.alpha_composite(scene.frame_at(0.35))
            img.thumbnail((400, 180), Image.LANCZOS)
            self._snap_photo = ImageTk.PhotoImage(img)
            self.snap_img.config(image=self._snap_photo, text="", width=img.width, height=img.height)
        except Exception:
            pass
        db = self.app.db
        lines = [tr("Скан в {t}").format(t=time.strftime("%H:%M", time.localtime(snap["t"]))),
                 tr("Предметов с ценой: {n}").format(n=len(snap["results"]))]
        if db:
            lines.append(tr("Итого ≈ {v}").format(v=db.fmt(snap["total"])))
        if snap.get("best"):
            lines.append(tr("Лучший: {name}").format(name=snap["best"]["name"]))
            lines.append("    " + snap["best"]["text"])
        self.snap_info.config(text="\n".join(lines))

    def _find_now(self):
        self.hide()

        def work():
            import time as _t
            _t.sleep(0.25)
            ok = self.app._auto_find()
            if not ok:
                self.app.q.put(("msg", tr("Окно ритуала не найдено — открой награду ритуала и попробуй ещё раз"),
                                "#FFC832", 4))
        threading.Thread(target=work, daemon=True).start()

    def _act(self, action):
        self.hide()  # чтобы панель не попала на скриншот области
        self.root.after(150, lambda: self.app.q.put((action,)))

    def refresh_status(self):
        db = self.app.db
        if db:
            upd = time.strftime("%H:%M", time.localtime(db.timestamp)) if db.timestamp else "?"
            ex = f" = {db.ex_per_div:.0f}ex" if db.ex_per_div else ""
            self.status.config(text=tr("{league}  •  1 div = {c}c{ex}  •  цены от {t}").format(
                league=db.league, c=f"{db.chaos_per_div:.0f}", ex=ex, t=upd))
        else:
            self.status.config(text=tr("Загружаю цены…"))
        self._refresh_steps()
        self._table_dirty = True
        if self.current == "prices":
            self.refresh_table()
        self.refresh_indicators()
        self.refresh_modes()

    def _refresh_steps(self):
        """Шаги на страницах режимов называют текущие клавиши — обновляем после их смены."""
        scan = combo_label(self.cfg["hotkeys"].get("scan"))
        for lbl, text in getattr(self, "_dyn_steps", []):
            lbl.config(text=text.format(scan=scan))

    # ================= Цены =================
    def _prices(self, p):
        top = ttk.Frame(p, style="Card.TFrame")
        top.pack(fill="x")
        self.search_var = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.search_var, width=34)
        e.pack(side="left")
        self._search_hint = tr("Поиск по названию…")
        self._placeholder(e, self.search_var, self._search_hint)
        self.search_var.trace_add("write", lambda *_: self._filter_soon())
        self.cat_filter = tk.StringVar(value=tr("Все категории"))
        cats = [tr("Все категории"), tr("Омены и саги"), tr("Вся валюта и расходники"), tr("Все уники")] + \
            [v for k, v in EXCHANGE_LABELS.items() if k != "Ritual"] + list(UNIQUE_LABELS.values())
        box = ttk.Combobox(top, textvariable=self.cat_filter, values=cats, state="readonly", width=26)
        box.pack(side="left", padx=10)
        box.bind("<<ComboboxSelected>>", lambda e: self._fill_table())
        self.table_info = ttk.Label(top, text="", style="Muted.TLabel")
        self.table_info.pack(side="right")

        wrap = ttk.Frame(p, style="Card.TFrame")
        wrap.pack(fill="both", expand=True, pady=(10, 0))
        cols = ("cat", "price", "trend", "listings")
        tv = self.table = ttk.Treeview(wrap, columns=cols, style="Price.Treeview", selectmode="browse")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._heads = {"#0": tr("Предмет"), "cat": tr("Категория"), "price": tr("Цена"),
                       "trend": tr("За неделю"), "listings": tr("Лотов")}
        for col, w, anchor in (("#0", 290, "w"), ("cat", 160, "w"), ("price", 100, "e"),
                               ("trend", 90, "e"), ("listings", 64, "e")):
            tv.heading(col, text=self._heads[col], anchor=anchor, command=lambda c=col: self._sort_by(c))
            tv.column(col, width=w, minwidth=50, anchor=anchor, stretch=col == "#0")
        tv.bind("<Double-1>", self._copy_item_name)
        self._sort = ("price", True)
        self._table_dirty = True
        self._icon_cache, self._icon_photos = {}, {}
        self._rows, self._shown_state = None, None
        ttk.Label(p, text=tr("Клик по заголовку — сортировка. Двойной клик по строке — скопировать название "
                             "(вставь в поиск тайника или на трейд)."), style="Muted.TLabel",
                  wraplength=720, justify="left").pack(anchor="w", pady=(8, 0))

    @staticmethod
    def _placeholder(entry, var, hint):
        def show(_e=None):
            if not var.get():
                var.set(hint)
                entry.configure(foreground=T.MUTED)

        def hide(_e=None):
            if var.get() == hint:
                var.set("")
            entry.configure(foreground=T.TEXT)
        entry.bind("<FocusIn>", hide)
        entry.bind("<FocusOut>", show)
        show()

    def _filter_soon(self):
        if getattr(self, "_filter_job", None):
            self.root.after_cancel(self._filter_job)
        self._filter_job = self.root.after(180, self._fill_table)

    def refresh_table(self):
        if not getattr(self, "_table_dirty", True) or not self.app.db:
            if not self.app.db:
                self.table_info.config(text=tr("Цены ещё загружаются…"))
            return
        self._table_dirty = False
        self._sync_rows()
        self._load_table_icons()
        self._fill_table()

    def _row_values(self, e):
        db = self.app.db
        v = e.get("value") or 0
        trend = e.get("trend")
        labels = {**EXCHANGE_LABELS, **UNIQUE_LABELS}
        return ((labels.get(e.get("category"), e.get("category", "")), db.fmt(v),
                 f"{trend:+.0f}%" if trend is not None else "—",
                 e.get("listings") if e.get("listings") is not None else "—"),
                self._tier(db.to_chaos(v), v))

    def _sync_rows(self):
        """Строки таблицы создаются один раз. Потом поиск и сортировка только переставляют готовые строки
        (одной командой), а при новых ценах меняются лишь изменившиеся значения. Раньше вся таблица
        (~1150 строк с картинками) пересоздавалась на каждую букву поиска — на Windows это и лагало."""
        tv, db = self.table, self.app.db
        rows = getattr(self, "_rows", None)
        if rows is None:
            rows = self._rows = {}            # ключ предмета -> (iid, значения, тег)
        seen = set()
        for e in db.entries:
            key = (e.get("kind"), e.get("category"), e["name"])
            if key in seen:
                continue
            seen.add(key)
            vals, tag = self._row_values(e)
            old = rows.get(key)
            if old is None:
                iid = tv.insert("", "end", text="  " + e["name"], image=self._icon_for(e.get("icon_path")),
                                values=vals, tags=(tag,))
                rows[key] = [iid, vals, tag, e]
            else:
                if old[1] != vals or old[2] != tag:
                    tv.item(old[0], values=vals, tags=(tag,))
                old[1], old[2], old[3] = vals, tag, e
        for key in [k for k in rows if k not in seen]:    # предмет пропал с poe.ninja
            tv.delete(rows.pop(key)[0])

    def _icons_dir(self):
        d = Path(self.app.cache_dir) / "icons24"
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        return d

    def _load_table_icons(self):
        """Иконки 24 px готовятся в фоне один раз и хранятся на диске (cache/icons24) — дальше
        таблица открывается сразу, без нарезки картинок при каждом запуске."""
        todo = [e["icon_path"] for e in self.app.db.entries
                if e.get("icon_path") and e["icon_path"] not in self._icon_cache]
        if not todo:
            return
        store = self._icons_dir()

        def work():
            from PIL import Image
            out = {}
            for path in dict.fromkeys(todo):
                try:
                    small = store / Path(path).name if store else None
                    if small and small.exists() and small.stat().st_mtime >= Path(path).stat().st_mtime:
                        out[path] = Image.open(small).convert("RGBA")
                        out[path].load()
                        continue
                    im = Image.open(path).convert("RGBA")
                    a = np.asarray(im.getchannel("A"))
                    ys, xs = np.nonzero(a > 8)
                    if len(xs):
                        im = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
                    im.thumbnail((22, 22), Image.LANCZOS)
                    canvas = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
                    canvas.alpha_composite(im, ((24 - im.width) // 2, (24 - im.height) // 2))
                    out[path] = canvas
                    if small:
                        canvas.save(small)
                except Exception:
                    out[path] = None
            self.app.q.put(("call", lambda: self._apply_icons(out)))
        threading.Thread(target=work, daemon=True).start()

    def _apply_icons(self, out):
        self._icon_cache.update(out)
        tv = self.table
        for iid, _vals, _tag, e in getattr(self, "_rows", {}).values():
            if e.get("icon_path") in out and out[e["icon_path"]] is not None:
                tv.item(iid, image=self._icon_for(e["icon_path"]))

    def _icon_for(self, path):
        if path not in self._icon_photos:
            im = self._icon_cache.get(path)
            if im is None:            # пустое место той же ширины — названия стоят ровно
                if "" not in self._icon_photos:
                    from PIL import Image, ImageTk
                    self._icon_photos[""] = ImageTk.PhotoImage(Image.new("RGBA", (24, 24), (0, 0, 0, 0)))
                return self._icon_photos[""]
            from PIL import ImageTk
            self._icon_photos[path] = ImageTk.PhotoImage(im)
        return self._icon_photos[path]

    def _category_match(self, e, cat):
        if cat in (tr("Все категории"), self._search_hint, ""):
            return True
        if cat == tr("Все уники"):
            return e.get("kind") == "unique"
        if cat == tr("Вся валюта и расходники"):
            return e.get("kind") == "exchange" and e.get("category") != "Ritual"
        labels = {**EXCHANGE_LABELS, **UNIQUE_LABELS}
        return labels.get(e.get("category")) == cat

    def _tier(self, chaos, div):
        t = {**{"jackpot_div": 2.0, "good_chaos": 5, "mid_chaos": 1, "mythic_div": 50.0}, **self.cfg.get("tiers", {})}
        if div >= float(t.get("mythic_div") or 50):
            return "mythic"
        return "jackpot" if div >= t["jackpot_div"] else "good" if chaos >= t["good_chaos"] \
            else "mid" if chaos >= t["mid_chaos"] else "trash"

    def _fill_table(self):
        db, tv = self.app.db, self.table
        if not db or not getattr(self, "_rows", None):
            return
        q = self.search_var.get().strip().lower()
        if q == self._search_hint.lower():
            q = ""
        cat = self.cat_filter.get()
        labels = {**EXCHANGE_LABELS, **UNIQUE_LABELS}
        key, rev = self._sort
        state = (q, cat, key, rev, getattr(db, "timestamp", None), getattr(db, "unit", None), len(self._rows),
                 T.CURRENT, repr(self.cfg.get("colors")), repr(self.cfg.get("tiers")))
        if state == getattr(self, "_shown_state", None):
            return                                    # ничего не поменялось — не трогаем таблицу
        self._shown_state = state
        rows = [r for r in self._rows.values()
                if (not q or q in r[3]["name"].lower()) and self._category_match(r[3], cat)]
        getter = {"#0": lambda r: r[3]["name"].lower(), "cat": lambda r: labels.get(r[3].get("category"), ""),
                  "price": lambda r: r[3].get("value") or 0, "trend": lambda r: r[3].get("trend") or 0,
                  "listings": lambda r: r[3].get("listings") or 0}[key]
        rows.sort(key=getter, reverse=rev)
        for col, title in self._heads.items():
            arrow = (" ▼" if rev else " ▲") if col == key else ""
            tv.heading(col, text=title + arrow)
        for tier in ("jackpot", "good", "mid", "trash"):
            tv.tag_configure(tier, foreground=T.readable(self.cfg["colors"][tier]) if tier != "trash" else T.MUTED)
        tv.tag_configure("mythic", foreground=T.readable(MYTHIC_COLOR), font=T.FONT_B)
        tv.set_children("", *[r[0] for r in rows])    # одна команда: нужные строки, в нужном порядке
        if rows:
            tv.yview_moveto(0)
        self.table_info.config(text=tr("Показано {n} из {m}").format(n=len(rows), m=len(self._rows)))

    def _sort_by(self, col):
        key, rev = self._sort
        self._sort = (col, not rev if col == key else col not in ("#0", "cat"))
        self._fill_table()

    def _copy_item_name(self, _e=None):
        sel = self.table.selection()
        if not sel:
            return
        name = self.table.item(sel[0], "text").strip()
        self.root.clipboard_clear()
        self.root.clipboard_append(name)
        self.table_info.config(text=tr("Скопировано: {n}").format(n=name))

    # ================= Клавиши =================
    def _keys(self, p):
        c = T.card(p, tr("Горячие клавиши"),
                   tr("Нажми на кнопку, затем нужную комбинацию. Esc — отмена. Клавиши работают на любой раскладке."))
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill="x", pady=(4, 0))
        for row, (action, label) in enumerate(ACTION_LABELS.items()):
            cell = ttk.Frame(grid, style="Card.TFrame")
            cell.grid(row=row, column=0, sticky="w", pady=3)
            ttk.Label(cell, text=label, style="Card.TLabel").pack(anchor="w")
            hint = ttk.Label(cell, text="", style="Muted.TLabel", foreground=T.ORANGE)
            self.key_hints[action] = hint
            b = ttk.Button(grid, style="Key.TButton", command=lambda a=action: self.start_capture(a))
            b.grid(row=row, column=1, sticky="e", pady=3, padx=(12, 0))
            self.key_buttons[action] = b
            if action != "settings":            # панель должна открываться хоть как-то — её клавишу не снимаем
                x = ttk.Button(grid, text="✕", width=3, style="Small.TButton",
                               command=lambda a=action: self._clear_key(a))
                x.grid(row=row, column=2, sticky="e", pady=3, padx=(6, 0))
        grid.columnconfigure(0, weight=1)

        # подтверждение, если комбинация занята игрой
        self.key_confirm = tk.Frame(c, bg=T.PANEL_2, padx=12, pady=10)
        self.key_confirm_lbl = tk.Label(self.key_confirm, text="", bg=T.PANEL_2, fg=T.ORANGE, font=T.FONT,
                                        justify="left", wraplength=600, anchor="w")
        self.key_confirm_lbl.pack(anchor="w")
        row = tk.Frame(self.key_confirm, bg=T.PANEL_2)
        row.pack(anchor="w", pady=(8, 0))
        ttk.Button(row, text=tr("Всё равно назначить"), style="Accent.TButton",
                   command=self._confirm_key).pack(side="left")
        ttk.Button(row, text=tr("Выбрать другую"), command=self._retry_key).pack(side="left", padx=8)
        self._pending_key = None

        self.key_status = ttk.Label(c, text="", style="Muted.TLabel")
        self.key_status.pack(anchor="w", pady=(8, 0))
        ttk.Button(c, text=tr("Сбросить все клавиши"), command=self.reset_keys).pack(anchor="w", pady=(6, 0))

        T.card(p, tr("Проверка конфликтов"),
               tr("Программа знает стандартные клавиши Path of Exile 2 и системные сочетания Windows. "
                  "Сочетания Windows (Alt + Tab, Alt + F4…) назначить нельзя. Если комбинация занята игрой, "
                  "программа предупредит и спросит. Оранжевая подсказка у клавиши — она тоже что-то делает в игре. "
                  "Безопаснее всего F-клавиши без Alt и Ctrl (F2–F7, F9–F12): игра их почти не использует, "
                  "и они не пересекаются с другими программами вроде Awakened/Exiled Exchange (у них Alt + D и Ctrl + D). "
                  "✕ — снять клавишу совсем: редкие действия есть кнопками в панели."))
        self.refresh_keys()

    def _clear_key(self, action):
        """Снять клавишу: действие остаётся доступным кнопкой в панели."""
        self.cfg["hotkeys"][action] = None
        self.app.save()
        self.refresh_keys()
        self.key_status.config(text=tr("Клавиша снята: «{a}»").format(a=ACTION_LABELS.get(action, action)),
                               foreground=T.MUTED)

    def refresh_keys(self):
        import keyconflicts
        for action, b in self.key_buttons.items():
            binding = self.cfg["hotkeys"].get(action)
            b.config(text=combo_label(binding), style="Key.TButton")
            level, msg = keyconflicts.check(binding)
            hint = self.key_hints[action]
            if level:
                hint.config(text="⚠ " + msg)
                hint.pack(anchor="w")
            else:
                hint.pack_forget()

    def start_capture(self, action):
        self._hide_confirm()
        self.capturing = action
        self.refresh_keys()
        self.key_buttons[action].config(text=tr("нажми комбинацию…"), style="Capture.TButton")
        self.key_status.config(text="", foreground=T.MUTED)
        self.app.capture_target = self
        self.app.hotkeys.start_capture()

    def _cancel_capture(self):
        if self.capturing:
            self.capturing = None
            self.app.capture_target = None
            self.app.hotkeys.capturing = False
            self.refresh_keys()

    def on_captured(self, binding):
        import keyconflicts
        action, self.capturing = self.capturing, None
        if action is None:
            return
        if binding is None:
            self.key_status.config(text=tr("Отменено"), foreground=T.MUTED)
        else:
            same = lambda b: b and b.get("vk") == binding["vk"] and sorted(b["mods"]) == sorted(binding["mods"])
            busy = [a for a, b in self.cfg["hotkeys"].items() if a != action and same(b)]
            level, msg = keyconflicts.check(binding)
            if busy:
                self.key_status.config(text=tr("{k} уже занято: «{a}»").format(
                    k=combo_label(binding), a=ACTION_LABELS.get(busy[0], busy[0])), foreground=T.RED)
            elif level == "block":
                self.key_status.config(text=f"{combo_label(binding)}: {msg}", foreground=T.RED)
            elif level == "warn":
                self._pending_key = (action, binding)
                self.key_confirm_lbl.config(text=tr("⚠  {k}: {m}.\nНазначить на «{a}» всё равно?").format(
                    k=combo_label(binding), m=msg[:1].lower() + msg[1:], a=ACTION_LABELS.get(action, action)))
                self.key_confirm.pack(fill="x", pady=(10, 0), before=self.key_status)
            else:
                self._assign_key(action, binding)
        self.refresh_keys()
        self.refresh_status()

    def _assign_key(self, action, binding):
        self.cfg["hotkeys"][action] = binding
        self.save("keys")
        self.key_status.config(text=tr("Сохранено: {k}").format(k=combo_label(binding)), foreground=T.GREEN)
        self.refresh_keys()
        self.refresh_status()

    def _hide_confirm(self):
        self._pending_key = None
        self.key_confirm.pack_forget()

    def _confirm_key(self):
        if self._pending_key:
            action, binding = self._pending_key
            self._hide_confirm()
            self._assign_key(action, binding)

    def _retry_key(self):
        if self._pending_key:
            action = self._pending_key[0]
            self._hide_confirm()
            self.start_capture(action)

    def reset_keys(self):
        self._hide_confirm()
        self.cfg["hotkeys"] = self.app.default_hotkeys()
        self.save("keys")
        self.refresh_keys()
        self.refresh_status()
        self.key_status.config(text=tr("Клавиши сброшены по умолчанию"), foreground=T.GREEN)

    # ================= Скан =================
    # ================= Ритуал =================
    def _ritual(self, p):
        body = self._mode_hero(p, "ritual")
        c, steps = self._steps(body, tr("Как это работает"), [
            tr("Заверши ритуал и открой награду (Favours). Окно программа найдёт сама — на любом языке игры."),
            tr("Нажми {scan} — на каждом предмете появится рамка и цена. Ещё раз — спрятать."),
            tr("Предмет остался без цены или с «?» — наведи на него курсор: цена найдётся по названию из "
               "подсказки игры."),
        ])
        self._dyn_steps = getattr(self, "_dyn_steps", []) + [(steps[1], steps[1].cget("text"))]
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text=tr("Проверить цены"), style="Accent.TButton",
                   command=lambda: self._act("scan")).pack(side="left")
        ttk.Button(row, text=tr("Найти окно ритуала"), command=self._find_now).pack(side="left", padx=8)

        c = T.card(body, tr("Автоскан"), tr("Что делать, когда награда в окне ритуала меняется (реролл, покупка)."))
        self.auto = tk.StringVar(value=self.cfg.get("auto_mode", "after_hotkey"))
        for value, title, hint in AUTO_MODES:
            row = ttk.Frame(c, style="Card.TFrame")
            row.pack(fill="x")
            ttk.Radiobutton(row, text=title, value=value, variable=self.auto,
                            command=self._save_scan).pack(side="left")
            ttk.Label(row, text=f"— {hint}", style="Muted.TLabel").pack(side="left", padx=6)

        c = T.card(body, tr("Что показывать на предметах"))
        self._checks(c, (
            (self.read_stacks, tr("Учитывать количество в стопке: «×5 1.2 div» — цена всей стопки")),
            (self.hover_price, tr("Цена по наведению — для предмета без цены или с «?» (по подсказке игры)")),
            (self.defer_hint, tr("⏳ и плашка «Отложи…» — дорогая вещь на красном фоне (не хватает трибьюта)")),
            (self.show_trend, tr("▲▼ — цена за неделю выросла или упала больше чем на 15%")),
            (self.show_conf, tr("? — мало лотов на рынке, цена может быть неточной")),
            (self.mark_unknown, tr("Серая рамка «наведи ?» на неузнанных вещах (обычные базы без цены тоже её получат)")),
            (self.hide_trash, tr("Не рисовать рамки у дешёвых предметов")),
        ), self._save_overlay)

        c = T.card(body, tr("Окно ритуала"))
        self.auto_find = tk.BooleanVar(value=self.cfg.get("auto_find_window", True))
        ttk.Checkbutton(c, text=tr("Искать окно ритуала на экране автоматически (на любом языке игры)"),
                        variable=self.auto_find, command=self._save_scan).pack(anchor="w", pady=(4, 0))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=tr("Выбрать область заново"), command=lambda: self._act("select")).pack(side="left")
        ttk.Button(row, text=tr("Сбросить определение окна"), command=self._reset_window).pack(side="left", padx=8)
        ttk.Label(c, text=tr("Если цены встают криво, долго ищутся или окно находится не там — сбрось: программа "
                             "забудет сохранённую область и размер клеток и найдёт окно ритуала заново."),
                  style="Muted.TLabel", wraplength=640, justify="left").pack(anchor="w", pady=(6, 0))

        c = T.card(body, tr("Тонкая настройка"))
        ttk.Label(c, text=tr("Точность распознавания"), style="Card.TLabel", font=T.FONT_B).pack(anchor="w")
        ttk.Label(c, text=tr("Выше — меньше ложных рамок, но предметы под курсором могут не находиться. "
                             "По умолчанию 0.80."), style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w")
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(2, 8))
        self.thr = tk.DoubleVar(value=self.cfg.get("match_threshold", 0.8))
        self.thr_lbl = ttk.Label(row, text="", style="Card.TLabel", width=5)
        ttk.Scale(row, from_=0.70, to=0.92, variable=self.thr, command=lambda _: self._save_scan()
                  ).pack(side="left", fill="x", expand=True)
        self.thr_lbl.pack(side="left", padx=(10, 0))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text=tr("Время показа"), style="Card.TLabel", font=T.FONT_B).pack(side="left")
        self.secs = tk.IntVar(value=self.cfg.get("overlay_seconds", 20))
        ttk.Spinbox(row, from_=3, to=120, textvariable=self.secs, width=6,
                    command=self._save_scan).pack(side="left", padx=10)
        ttk.Label(row, text=tr("Сколько секунд держать цены, если автоскан выключен."),
                  style="Muted.TLabel").pack(side="left")
        self._save_scan(init=True)

    # ================= Таблички =================
    def _tablets(self, p):
        body = self._mode_hero(p, "tablets")
        self._steps(body, tr("Как это работает"), [
            tr("Наведи курсор на табличку — в инвентаре, тайнике или у торговца."),
            tr("Под подсказкой игры появится оценка: джекпот (от 1 div, со звуком), хорошая (от 0.3 div) "
               "или обычная — и примерная цена."),
            tr("Цена считается по реальным лотам трейда с такими же модами — и с учётом их силы: "
               "10% Crystal не сравнивается с 6%."),
        ])

        c = T.card(body, tr("Цены табличек"),
                   tr("Обновляются сами раз в сутки: цены собираются по лотам трейда с мгновенным выкупом "
                      "(по каждому ценному сочетанию модов) и скачиваются программой с GitHub. "
                      "Ничего запускать не нужно. Лоты старше двух недель и подозрительно дешёвые "
                      "(приманки, опечатки) в расчёт не идут."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=tr("Проверить свежие цены"),
                   command=lambda: self.app.tablet_refresh()).pack(side="left")
        self.tab_info = ttk.Label(row, text="", style="Muted.TLabel")
        self.tab_info.pack(side="left", padx=10)
        self.refresh_tablets_info()

        c = T.card(body, tr("Фарм Irradiated"),
                   tr("Две разные цели — две пометки. Помечаются только подходящие таблички."))
        ttk.Checkbutton(c, text=tr("Для фарма табличек (Maxroll): Waystones 25%+ и Effectiveness 5%+"),
                        variable=self.tablet_farm, command=self._save_overlay).pack(anchor="w")
        ttk.Checkbutton(c, text=tr("Для Экспедиции (Fubgun): +мод карты и эффект / редкость монстров / рарки"),
                        variable=self.tablet_farm_exp, command=self._save_overlay).pack(anchor="w")
        ttk.Label(c, text=tr("Дешёвый вариант для Экспедиции — 2 из 3: эффективность монстров, редкость монстров, "
                             "больше редких монстров."), style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w", padx=(24, 0))
        row2 = ttk.Frame(c, style="Card.TFrame")
        row2.pack(fill="x", pady=(8, 0))
        ttk.Button(row2, text=tr("Поиск: фарм табличек"),
                   command=lambda: self._copy_farm_search("tablets")).pack(side="left")
        ttk.Button(row2, text=tr("Поиск: Экспедиция"),
                   command=lambda: self._copy_farm_search("exp")).pack(side="left", padx=8)
        ttk.Label(c, text=tr("Кнопка копирует строку поиска — вставь её в поиск тайника (Ctrl+F), подсветятся "
                             "подходящие таблички."), style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(c, text=tr("Быстрее — клавиша «Поиск в тайнике» (по умолчанию F9): у курсора появится круговое "
                             "меню — механики лиги и карты; наведи на механику, рядом появятся ценные поиски с ценой "
                             "с трейда, выбранный программа сама впишет в поиск тайника."), style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w", pady=(4, 0))

    # ================= Экспедиция =================
    def _expedition(self, p):
        body = self._mode_hero(p, "expedition")
        c, steps = self._steps(body, tr("Как это работает"), [
            tr("Открой окно рецептов Runeshape Combinations."),
            tr("Нажми {scan} — справа от каждого рецепта появится цена награды. При прокрутке списка "
               "ценники едут вместе со строками. В режиме автоскана «Всегда» цены появятся сами."),
            tr("Открой логбук Uncharted Waters — программа оценит слухи острова: «Cold as ice…» → "
               "A+ Old Expedition, с заметками по гайду Fubgun."),
        ])
        self._dyn_steps = getattr(self, "_dyn_steps", []) + [(steps[1], steps[1].cget("text"))]

        c = T.card(body, tr("Награды рецептов"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text=tr("Награда от"), style="Card.TLabel").pack(side="left")
        self.exp_keep = tk.DoubleVar(value=float(self.cfg.get("exp_keep_div", 1.0) or 0))
        ttk.Spinbox(row, from_=0, to=50, increment=0.5, textvariable=self.exp_keep, width=6,
                    command=self._save_exp_keep).pack(side="left", padx=8)
        ttk.Label(row, text=tr("div — джекпот со звуком (по Fubgun такие карты стоит оставлять; 0 — выключить)"),
                  style="Muted.TLabel").pack(side="left")
        self.exp_keep.trace_add("write", lambda *_: self._save_exp_keep())

        c = T.card(body, tr("Слухи острова"))
        ttk.Checkbutton(c, text=tr("Оценивать слухи в логбуке Uncharted Waters"),
                        variable=self.rumours, command=self._save_overlay).pack(anchor="w")
        ttk.Label(c, text=tr("Рядом с оценкой — короткие заметки по гайду Fubgun: боссы Stardrinker, Origin of the Fall, "
                             "The Last to Fall, End of the Circle — «стоит брать»; из уникальных карт хороша только "
                             "Fallen Skies (гарантирован Perfect Flux), остальные — «не стоит»."), style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w", pady=(6, 0))

    def _save_exp_keep(self):
        try:
            v = max(0.0, float(self.exp_keep.get()))
        except (tk.TclError, ValueError):
            return
        if v != self.cfg.get("exp_keep_div"):
            self.cfg["exp_keep_div"] = v
            self.save("look")

    # ================= Карты =================
    def _waystones(self, p):
        body = self._mode_hero(p, "waystones")
        self._steps(body, tr("Как это работает"), [
            tr("Наведи курсор на карту (вейстоун) — в инвентаре, тайнике или у торговца."),
            tr("Под подсказкой игры появится сводка: тир и главные статы карты (эффективность и редкость "
               "монстров, редкость предметов, размер групп)."),
            tr("Ниже — годится ли карта для Экспедиции (гайд Fubgun) и есть ли на ней опасные моды."),
        ])
        c = T.card(body, tr("Экспедиция"))
        ttk.Checkbutton(c, text=tr("Помечать карты «для экспедиции»"),
                        variable=self.waystone_exp, command=self._save_overlay).pack(anchor="w")
        ttk.Label(c, text=tr("✓ — 8 модов, или эффективность монстров 15%+, или редкость монстров 20%+. "
                             "★ — 8 модов и эффективность 15%+."), style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w", padx=(24, 0))
        c = T.card(body, tr("Опасные карты"))
        ttk.Checkbutton(c, text=tr("Помечать опасные карты «⚠ ОПАСНО» (красная строка под сводкой)"),
                        variable=self.waystone_danger, command=self._save_overlay).pack(anchor="w")
        ttk.Label(c, text=tr("Что считать опасным для твоего билда — сними галочки с того, что не мешает:"),
                  style="Muted.TLabel", wraplength=640, justify="left").pack(anchor="w", padx=(24, 0), pady=(8, 2))
        import waystones as WS
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(anchor="w", padx=(24, 0))
        off = set(self.cfg.get("danger_off", []))
        self.danger_vars = {}

        def dsave():
            self.cfg["danger_off"] = [k for k, v in self.danger_vars.items() if not v.get()]
            self.save()
        for n, (key, label) in enumerate(WS.DANGER_KEYS):
            v = tk.BooleanVar(value=key not in off)
            self.danger_vars[key] = v
            ttk.Checkbutton(grid, text=tr(label), variable=v, command=dsave).grid(
                row=n // 2, column=n % 2, sticky="w", padx=(0, 18), pady=1)

    # ================= Боссы =================
    def _bosses(self, p):
        body = self._mode_hero(p, "bosses")
        self._steps(body, tr("Как это работает"), [
            tr("Наведи курсор на фрагмент или ключ босса (Breachlord Sac, Kulemak's Invitation, фрагменты "
               "Calamity…) или на линейный гем поддержки (Rakiata's Flow и другие)."),
            tr("Под подсказкой игры появится плашка: какой это босс, где его найти и что с него дороже всего "
               "по текущим ценам."),
            tr("Шансов выпадения GGG не публикует — поэтому только список добычи и цены, без процентов."),
        ])
        self.boss_card = T.card(body, tr("Боссы и их добыча"))
        self.boss_body = ttk.Frame(self.boss_card, style="Card.TFrame")
        self.boss_body.pack(fill="x")
        ttk.Label(body, text=tr("Список добычи — из открытого проекта Exiled Exchange 2 (MIT)."),
                  style="Muted.TLabel").pack(anchor="w", padx=14, pady=(4, 0))
        self._bosses_fill()

    def _bosses_fill(self):
        import bosses as BS
        for w in self.boss_body.winfo_children():
            w.destroy()
        db = self.app.db
        if not db:
            ttk.Label(self.boss_body, text=tr("Цены ещё загружаются…"), style="Muted.TLabel").pack(anchor="w")
            return
        rows = []
        for b in BS.load()["bosses"]:
            items = [(n, v, ok) for n, v, ok in BS.priced(b, db) if v is not None]
            if items:                                    # мелочь рядом с дорогим не показываем
                items = [items[0]] + [t for t in items[1:] if t[1] >= min(items[0][1] * 0.03, 0.5)]
            rows.append((items[0][1] if items else 0, b, items))
        rows.sort(key=lambda r: -r[0])
        for best, b, items in rows:
            box = ttk.Frame(self.boss_body, style="Card.TFrame")
            box.pack(fill="x", pady=(0, 10))
            head = ttk.Frame(box, style="Card.TFrame")
            head.pack(fill="x")
            ttk.Label(head, text=b["name"], style="Card.TLabel", font=("Segoe UI Semibold", 11)).pack(side="left")
            ttk.Label(head, text="  " + BS.where(b), style="Muted.TLabel").pack(side="left")
            text = "   ".join(f"{n} — {db.fmt(v)}" + ("" if ok else "?") for n, v, ok in items[:6]) or tr("цен нет")
            col = T.GOLD if best >= 20 else T.GREEN if best >= 2 else T.MUTED
            tk.Label(box, text=text, bg=T.PANEL, fg=col, font=T.FONT, wraplength=660, justify="left",
                     anchor="w").pack(fill="x", pady=(2, 0))

    def _save_scan(self, init=False):
        self.thr_lbl.config(text=f"{self.thr.get():.2f}")
        if init:
            return
        self.cfg["auto_mode"] = self.auto.get()
        self.cfg["auto_find_window"] = bool(self.auto_find.get())
        self.cfg["match_threshold"] = round(self.thr.get(), 2)
        try:
            self.cfg["overlay_seconds"] = max(3, int(self.secs.get()))
        except (tk.TclError, ValueError):
            pass
        self.save("scan")
        self.refresh_status()

    def _reset_window(self):
        """Забыть всё, что программа выучила об окне ритуала, и найти его заново."""
        self.cfg["region"] = None
        self.cfg["cell_px"] = None
        self.save("scan")
        app = self.app
        app.need_baseline = True
        app._window_seen = app._user_hidden = False
        app.last_frame = None
        app.q.put(("auto_hide",))
        import logging
        logging.getLogger("main").info("Определение окна сброшено пользователем")
        self.app.q.put(("msg", tr("Определение окна сброшено — ищу окно ритуала заново"), "#35E07A", 3))
        self.refresh_status()
        self._find_now()

    # ================= Вид =================
    def _look(self, p):
        c = T.card(p, tr("Оформление программы"),
                   tr("Цвета этого окна. Ценники в игре настраиваются ниже — палитрой."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        labels = [tr(v["name"]) for v in T.THEMES.values()]
        self.ui_theme_var = tk.StringVar(value=tr(T.THEMES[T.CURRENT]["name"]))
        box = ttk.Combobox(row, textvariable=self.ui_theme_var, values=labels, state="readonly", width=24)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda e: self._set_ui_theme())
        sw = tk.Frame(row, bg=T.PANEL)
        sw.pack(side="left", padx=12)
        for col in (T.BG, T.PANEL, T.TEXT, T.GOLD):
            tk.Frame(sw, bg=col, width=18, height=18, highlightthickness=1,
                     highlightbackground=T.BORDER).pack(side="left", padx=2)

        c = T.card(p, tr("Валюта цен"), tr("В режимах «Хаосы» и «Экзальты» цена от 1 div всё равно пишется в дивайнах — так короче."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(2, 0))
        self.currency = tk.StringVar(value=self.cfg.get("price_currency", "chaos"))
        for value, text in (("chaos", tr("Хаосы (12c)")), ("exalted", tr("Экзальты (80ex)")), ("divine", tr("Дивайны (0.40 div)"))):
            ttk.Radiobutton(row, text=text, value=value, variable=self.currency,
                            command=self._save_currency).pack(side="left", padx=(0, 18))

        c = T.card(p, tr("Палитра"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        self.palette_var = tk.StringVar(value=self._palette_name())
        self.palette_box = ttk.Combobox(row, textvariable=self.palette_var, state="readonly", width=28)
        self.palette_box.pack(side="left")
        self.palette_box.bind("<<ComboboxSelected>>", lambda e: self._apply_palette())
        self.palette_del = ttk.Button(row, text=tr("Удалить"), style="Small.TButton", command=self._delete_palette)
        ttk.Label(row, text=tr("или нажми на цветной кружок ниже — палитра станет «Своя»"),
                  style="Muted.TLabel").pack(side="left", padx=10)
        self._palette_values()
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(10, 0))
        ttk.Label(row, text=tr("Поделиться:"), style="Card.TLabel").pack(side="left", padx=(0, 8))
        for text, cmd in ((tr("Скопировать код"), self._copy_palette_code),
                          (tr("Вставить код"), self._paste_palette_code),
                          (tr("Сохранить в файл…"), self._export_palette),
                          (tr("Загрузить из файла…"), self._import_palette)):
            ttk.Button(row, text=text, style="Small.TButton", command=cmd).pack(side="left", padx=(0, 6))
        self.palette_msg = ttk.Label(c, text=tr("Код палитры — короткая строка, её можно скинуть другу в Discord."),
                                     style="Muted.TLabel")
        self.palette_msg.pack(anchor="w", pady=(6, 0))

        c = T.card(p, tr("Цвета рамок и пороги"), tr("Пороги — цена за штуку."))
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill="x", pady=(4, 0))
        self.swatches = {}
        self.tier_vars = {"mythic": tk.DoubleVar(), "jackpot": tk.DoubleVar(), "good": tk.DoubleVar(),
                          "mid": tk.DoubleVar()}
        self.unit_labels = {}
        self._load_tiers()
        units = {"mythic": (tr("от"), "div"), "jackpot": (tr("от"), "div"), "good": (tr("от"), self._unit_sym()), "mid": (tr("от"), self._unit_sym())}
        for row, (tier, label) in enumerate(TIER_LABELS):
            sw = tk.Canvas(grid, width=26, height=26, bg=T.PANEL, highlightthickness=0,
                           cursor="hand2" if tier != "mythic" else "")
            sw.grid(row=row, column=0, pady=3)
            if tier == "mythic":                 # цвет не выбирается: радуга поверх золотой рамки
                for i, col in enumerate(("#ff6b6b", "#ffd36b", "#7dff8a", "#6bd6ff", "#b07bff", "#ff7be0")):
                    sw.create_arc(3, 3, 23, 23, start=i * 60, extent=60, fill=col, outline="")
            else:
                sw.bind("<Button-1>", lambda e, k=tier: self._pick_color(k))
                self.swatches[tier] = sw
            ttk.Label(grid, text=label, style="Card.TLabel", width=10).grid(row=row, column=1, sticky="w", padx=8)
            if tier in self.tier_vars:
                ttk.Label(grid, text=units[tier][0], style="Card.TLabel").grid(row=row, column=2)
                ttk.Spinbox(grid, from_=0, to=5000, increment={"jackpot": 0.5, "mythic": 5}.get(tier, 1),
                            textvariable=self.tier_vars[tier], width=6,
                            command=self._save_look).grid(row=row, column=3, padx=6)
                lbl = ttk.Label(grid, text=units[tier][1], style="Card.TLabel")
                lbl.grid(row=row, column=4, sticky="w")
                self.unit_labels[tier] = lbl
            else:
                ttk.Label(grid, text=tr("всё что дешевле «Средне»"), style="Muted.TLabel").grid(
                    row=row, column=2, columnspan=3, sticky="w")
        for v in self.tier_vars.values():
            v.trace_add("write", lambda *_: self._save_look())

        self._add_preview(p)
        self._preview_t0 = time.time()
        if getattr(self, "_preview_loop", False):     # окно перестроено: цикл анимации уже идёт
            self._draw_preview(static=True)
        else:
            self._preview_loop = True
            self._draw_preview()

    def _add_preview(self, p):
        c = T.card(p, tr("Предпросмотр"))
        lbl = tk.Label(c, bg=T.PANEL, bd=0)
        lbl.pack(fill="x", pady=(4, 0))
        self.previews.append(lbl)

    # ---------- валюта ----------
    def _unit_sym(self):
        return {"chaos": "c", "exalted": "ex", "divine": "div"}.get(self.cfg.get("price_currency", "chaos"), "c")

    def _chaos_to_unit(self, chaos):
        db, u = self.app.db, self.cfg.get("price_currency", "chaos")
        cpd = (db.chaos_per_div if db else 0) or 33.0
        if u == "divine":
            return chaos / cpd
        if u == "exalted":
            return chaos / cpd * ((db.ex_per_div if db else 0) or 200.0)
        return chaos

    def _unit_to_chaos(self, amount):
        one = self._chaos_to_unit(1.0)
        return amount / one if one else amount

    @staticmethod
    def _nice(v):
        return round(v, 2) if v < 1 else round(v, 1) if v < 10 else round(v)

    def _load_tiers(self):
        t = {**{"jackpot_div": 2.0, "good_chaos": 5, "mid_chaos": 1, "mythic_div": 50.0}, **self.cfg.get("tiers", {})}
        self._loading = True
        self.tier_vars["mythic"].set(t.get("mythic_div") or 50.0)
        self.tier_vars["jackpot"].set(t["jackpot_div"])
        self.tier_vars["good"].set(self._nice(self._chaos_to_unit(t["good_chaos"])))
        self.tier_vars["mid"].set(self._nice(self._chaos_to_unit(t["mid_chaos"])))
        self._loading = False

    def _save_currency(self):
        self.cfg["price_currency"] = self.currency.get()
        self._load_tiers()
        for lbl in self.unit_labels.values():
            lbl.config(text=self._unit_sym())
        self.save("look")
        self._draw_preview(static=True)

    # ---------- палитры ----------
    def _all_palettes(self):
        """[(ключ, имя, цвета)] — встроенные, затем свои/загруженные."""
        out = [(k, n, c) for k, (n, c) in PALETTES.items()]
        import palettes
        for n, c in list(self.cfg.get("custom_palettes", {}).items()):
            ok = palettes._colors(c)
            if ok:
                out.append(("user:" + n, n, ok))
            else:                                     # кто-то испортил config.json руками
                self.cfg["custom_palettes"].pop(n, None)
        return out

    def _palette_name(self):
        cur = {k: v.lower() for k, v in self.cfg["colors"].items()}
        for key, name, cols in self._all_palettes():
            if {k: v.lower() for k, v in cols.items()} == cur:
                return name
        return tr("Своя")

    def _palette_values(self):
        self.palette_box.config(values=[n for _, n, _ in self._all_palettes()] + [tr("Своя")])
        name = self._palette_name()
        self.palette_var.set(name)
        if name in self.cfg.get("custom_palettes", {}):
            self.palette_del.pack(side="left", padx=(8, 0), after=self.palette_box)
        else:
            self.palette_del.pack_forget()

    def _apply_palette(self):
        for key, name, cols in self._all_palettes():
            if name == self.palette_var.get():
                self.cfg["colors"] = dict(cols)
                self.cfg["palette"] = key
                self._save_look()
                return

    def _delete_palette(self):
        name = self.palette_var.get()
        if self.cfg.get("custom_palettes", {}).pop(name, None):
            self.save("look")
            self._palette_values()
            self._palette_info(tr("Палитра «{n}» удалена из списка").format(n=name))

    def _palette_info(self, text, ok=True):
        self.palette_msg.config(text=text, foreground=T.GREEN if ok else T.RED)

    def _current_palette_label(self):
        name = self._palette_name()
        return name if name != tr("Своя") else tr("Моя палитра")

    def _add_palette(self, name, colors):
        """Сохраняет загруженную палитру в список и включает её."""
        import palettes
        builtin = {n for _, (n, _) in PALETTES.items()} | {tr("Своя")}
        name = palettes.clean_name(name) or tr("Палитра")
        base, n = name, 2
        while name in builtin or (name in self.cfg.setdefault("custom_palettes", {})
                                  and self.cfg["custom_palettes"][name] != colors):
            name, n = f"{base} ({n})", n + 1
        self.cfg["custom_palettes"][name] = colors
        self.cfg["colors"] = dict(colors)
        self.cfg["palette"] = "user:" + name
        self._save_look()
        self._palette_values()
        self._palette_info(tr("Палитра «{n}» добавлена и включена").format(n=name))

    def _copy_palette_code(self):
        import palettes
        code = palettes.to_code(self._current_palette_label(), self.cfg["colors"])
        self.root.clipboard_clear()
        self.root.clipboard_append(code)
        self._palette_info(tr("Скопировано: {c}").format(c=code))

    def _paste_palette_code(self):
        import palettes
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        res = palettes.from_code(text)
        if not res:
            self._palette_info(tr("В буфере обмена нет кода палитры. Скопируй строку вида RITUAL-PALETTE:…"), ok=False)
            return
        self._add_palette(*res)

    def _export_palette(self):
        from tkinter import filedialog
        import palettes
        name = self._current_palette_label()
        f = filedialog.asksaveasfilename(parent=self.root, title=tr("Сохранить палитру"),
                                         initialfile=palettes.clean_name(name) + ".palette.json",
                                         defaultextension=".json", filetypes=[(tr("Палитра"), "*.json")])
        if f:
            try:
                palettes.save_file(f, Path(f).name.split(".")[0] or name, self.cfg["colors"])
                self._palette_info(tr("Сохранено: {f}").format(f=Path(f).name))
            except OSError as e:
                self._palette_info(tr("Не удалось сохранить: {e}").format(e=e), ok=False)

    def _import_palette(self):
        from tkinter import filedialog
        import palettes
        f = filedialog.askopenfilename(parent=self.root, title=tr("Загрузить палитру"),
                                       filetypes=[(tr("Палитра"), "*.json")])
        if not f:
            return
        res = palettes.load_file(f)
        if not res:
            self._palette_info(tr("Это не файл палитры или он повреждён"), ok=False)
            return
        self._add_palette(*res)

    def _pick_color(self, tier):
        cur = self.cfg["colors"][tier]
        res = colorchooser.askcolor(color=cur, title=tr("Цвет рамки"), parent=self.root)
        if res and res[1]:
            self.cfg["colors"][tier] = res[1]
            self.cfg["palette"] = "custom"
            self._save_look()

    def _save_look(self):
        if getattr(self, "_loading", False):
            return
        try:
            self.cfg["tiers"] = {"mythic_div": max(0.1, float(self.tier_vars["mythic"].get())),
                                 "jackpot_div": float(self.tier_vars["jackpot"].get()),
                                 "good_chaos": round(self._unit_to_chaos(float(self.tier_vars["good"].get())), 3),
                                 "mid_chaos": round(self._unit_to_chaos(float(self.tier_vars["mid"].get())), 3)}
        except (tk.TclError, ValueError):
            return
        if hasattr(self, "palette_box"):
            self._palette_values()
        self.save("look")
        self._draw_preview(static=True)

    def _draw_preview(self, static=False):
        """Предпросмотр тем же движком, что и настоящий оверлей (со свечением и пульсацией)."""
        if not static and not (self.root.winfo_viewable() and self.current in ("look", "overlay")):
            self.root.after(500, self._draw_preview)   # не видно — не тратим процессор
            return
        for k, sw in self.swatches.items():
            sw.delete("all")
            sw.create_oval(3, 3, 23, 23, fill=self.cfg["colors"][k], outline="")
        try:
            from PIL import Image, ImageDraw, ImageTk
            import render
        except Exception:
            return
        if static or not hasattr(self, "_prev_scene"):
            k = max(1.0, float(self.cfg.get("overlay_scale", 1.0) or 1.0))
            W, H, box = 680, int(130 + 46 * (k - 1)), 64
            bg = Image.new("RGBA", (W, H), (11, 12, 16, 255))
            d = ImageDraw.Draw(bg)
            gap = (W - 5 * box) / 6
            results = []
            db = self.app.db
            f = db.fmt if db else (lambda v: f"{v * 30:.1f}c" if v < 1 else f"{v:.1f} div")
            samples = [("mythic", "★ " + f(74), None, None), ("jackpot", "★ " + f(6.7), 12, None),
                       ("good", f(0.37), -20, None), ("mid", f(0.057), None, True), ("trash", f(0.0067), None, None)]
            if self.cfg.get("compact_mode"):
                samples = [(t, x.replace("★ ", ""), tr_, lo) for t, x, tr_, lo in samples]
            for n, (tier, text, trend, low) in enumerate(samples):
                mythic = tier == "mythic"
                tier = "jackpot" if mythic else tier
                x0 = int(gap + n * (box + gap))
                y0 = 34
                d.rounded_rectangle((x0, y0, x0 + box, y0 + box), 4, fill=(18, 24, 52, 255))
                if tier == "trash" and self.cfg.get("hide_trash"):
                    continue
                results.append({"x": x0, "y": y0, "w": box, "h": box, "tier": tier, "text": text,
                                "trend": trend, "lowconf": low, "mythic": mythic})
            style = render.style_from_cfg(self.cfg)
            self._prev_bg = bg
            self._prev_scene = render.build_scene(W, H, (0, 0), results, None, style)
        frame = self._prev_bg.copy()
        # предпросмотр раз в 4.2 с заново «проигрывает» появление рамок — видно, как они встают в игре
        frame.alpha_composite(self._prev_scene.frame_at((time.time() - self._preview_t0) % 4.2))
        self._prev_img = ImageTk.PhotoImage(frame)
        for lbl in self.previews:
            lbl.config(image=self._prev_img)
        if not static and self.root.winfo_viewable() \
                and self.current in ("look", "overlay"):
            self.root.after(60, self._draw_preview)
        elif not static:
            self.root.after(500, self._draw_preview)

    # ================= Оверлей =================
    def _overlay(self, p):
        c = T.card(p, tr("Размер и режим"),
                   tr("Размер меняет толщину рамок, шрифт ценников и плашку сводки — удобно на 4K и маленьких экранах."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 2))
        ttk.Label(row, text=tr("Размер оверлея:"), style="Card.TLabel").pack(side="left")
        self.scale_var = tk.DoubleVar(value=float(self.cfg.get("overlay_scale", 1.0) or 1.0))
        ttk.Scale(row, from_=0.7, to=1.6, variable=self.scale_var,
                  command=lambda _: self._scale_moved()).pack(side="left", fill="x", expand=True, padx=10)
        self.scale_lbl = ttk.Label(row, text="", style="Card.TLabel", width=5)
        self.scale_lbl.pack(side="left")
        ttk.Button(row, text=tr("Сбросить"), style="Small.TButton",
                   command=lambda: (self.scale_var.set(1.0), self._scale_moved())).pack(side="left", padx=(8, 0))
        self.compact = tk.BooleanVar(value=self.cfg.get("compact_mode", False))
        ttk.Checkbutton(c, text=tr("Компактный режим: только рамка и короткая цена "
                                   "(без сводки, диапазонов и значков ★ ▲▼ ?)"),
                        variable=self.compact, command=self._save_overlay).pack(anchor="w", pady=(6, 0))
        self._scale_moved(init=True)
        self._add_preview(p)

        c = T.card(p, tr("Ценники"))
        self.font_size = tk.IntVar(value=self.cfg.get("label_font_size", 0))
        self.label_pos = tk.StringVar(value=self.cfg.get("label_position", "inside"))
        self.label_alpha = tk.DoubleVar(value=self.cfg.get("label_alpha", 0.82))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 2))
        ttk.Label(row, text=tr("Размер шрифта (0 — авто):"), style="Card.TLabel").pack(side="left")
        ttk.Spinbox(row, from_=0, to=24, textvariable=self.font_size, width=4,
                    command=self._save_overlay).pack(side="left", padx=8)
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=tr("Где писать цену:"), style="Card.TLabel").pack(side="left")
        ttk.Radiobutton(row, text=tr("внизу предмета"), value="inside", variable=self.label_pos,
                        command=self._save_overlay).pack(side="left", padx=(8, 0))
        ttk.Radiobutton(row, text=tr("под предметом"), value="below", variable=self.label_pos,
                        command=self._save_overlay).pack(side="left", padx=8)
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=tr("Непрозрачность подложки ценника:"), style="Card.TLabel").pack(side="left")
        ttk.Scale(row, from_=0.3, to=1.0, variable=self.label_alpha,
                  command=lambda _: self._save_overlay()).pack(side="left", fill="x", expand=True, padx=8)

        c = T.card(p, tr("Эффекты"))
        self._checks(c, (
            (self.glow, tr("Мягкое свечение рамок")),
            (self.pulse, tr("Пульсация золотой рамки у джекпота")),
            (self.scan_status, tr("Плашка «Считаю цены…» под окном, пока ищутся цены — видно, что программа работает")),
        ), self._save_overlay)
        ttk.Label(c, text=tr("Что показывать на предметах и в каких окнах — на страницах режимов: "
                             "«Ритуал», «Таблички», «Экспедиция»."), style="Muted.TLabel",
                  wraplength=640, justify="left").pack(anchor="w", pady=(6, 0))

        c = T.card(p, tr("Запись и стрим"),
                   tr("По умолчанию оверлей скрыт от записи экрана — его не видно в OBS и на скриншотах. "
                   "Включи, если хочешь, чтобы зрители видели цены. Тогда перед каждым сканом "
                   "оверлей на долю секунды прячется."))
        self.on_capture = tk.BooleanVar(value=self.cfg.get("show_on_capture", False))
        ttk.Checkbutton(c, text=tr("Показывать оверлей на записи и в стриме (OBS)"), variable=self.on_capture,
                        command=self._save_capture).pack(anchor="w")
        self.font_size.trace_add("write", lambda *_: self._save_overlay())

    def _copy_farm_search(self, kind="tablets"):
        import tablets as TB
        self.root.clipboard_clear()
        self.root.clipboard_append(TB.EXP_SEARCH if kind == "exp" else TB.FARM_SEARCH)
        try:
            self.tab_info.config(text=tr("поиск скопирован"))
            self.root.after(4000, self.refresh_tablets_info)
        except Exception:
            pass

    def refresh_tablets_info(self, msg=None):
        import tablet_market as M
        from paths import DATA_DIR
        try:
            self.tab_info.config(text=msg or M.market_text(DATA_DIR, "tablets") or tr("пока по встроенной таблице"))
        except Exception:
            pass


    def _scale_moved(self, init=False):
        v = round(float(self.scale_var.get()) * 20) / 20           # шаг 5%
        self.scale_lbl.config(text=f"{v * 100:.0f}%")
        if init or abs(v - float(self.cfg.get("overlay_scale", 1.0) or 1.0)) < 0.001:
            return
        self.cfg["overlay_scale"] = v
        self.save("look")
        self._draw_preview(static=True)

    def _save_overlay(self):
        try:
            self.cfg["label_font_size"] = int(self.font_size.get())
        except (tk.TclError, ValueError):
            return
        self.cfg["label_position"] = self.label_pos.get()
        self.cfg["label_alpha"] = round(float(self.label_alpha.get()), 2)
        self.cfg["overlay_glow"] = bool(self.glow.get())
        self.cfg["read_stacks"] = bool(self.read_stacks.get())
        self.cfg["rumours"] = bool(self.rumours.get())
        self.cfg["hover_price"] = bool(self.hover_price.get())
        self.cfg["tablet_farm"] = bool(self.tablet_farm.get())
        self.cfg["tablet_farm_exp"] = bool(self.tablet_farm_exp.get())
        self.cfg["waystone_exp"] = bool(self.waystone_exp.get())
        self.cfg["waystone_danger"] = bool(self.waystone_danger.get())
        self.cfg["mark_unknown"] = bool(self.mark_unknown.get())
        self.cfg["jackpot_pulse"] = bool(self.pulse.get())
        self.cfg["scan_status"] = bool(self.scan_status.get())
        self.cfg["defer_hint"] = bool(self.defer_hint.get())
        self.cfg["hide_trash"] = bool(self.hide_trash.get())
        self.cfg["show_trend"] = bool(self.show_trend.get())
        self.cfg["show_confidence"] = bool(self.show_conf.get())
        self.cfg["compact_mode"] = bool(self.compact.get())
        self.save("look")
        self._draw_preview(static=True)
        self.refresh_modes()

    def _save_capture(self):
        self.cfg["show_on_capture"] = bool(self.on_capture.get())
        self.save("capture")
        self.refresh_status()

    # ================= Звук =================
    def _sound(self, p):
        c = T.card(p, tr("Звук джекпота"), tr("Играет один раз, когда в награде появляется предмет с золотой рамкой."))
        self.snd_on = tk.BooleanVar(value=self.cfg.get("sound_enabled", True))
        ttk.Checkbutton(c, text=tr("Включить звук"), variable=self.snd_on, command=self._save_sound).pack(anchor="w")
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 2))
        ttk.Label(row, text=tr("Громкость:"), style="Card.TLabel").pack(side="left")
        self.snd_vol = tk.DoubleVar(value=self.cfg.get("sound_volume", 0.6))
        ttk.Scale(row, from_=0.05, to=1.0, variable=self.snd_vol,
                  command=lambda _: self._save_sound()).pack(side="left", fill="x", expand=True, padx=8)

        c = T.card(p, tr("Какой звук"), tr("Свой звук — любой файл .wav (короткий, до пары секунд)."))
        self.snd_lbl = ttk.Label(c, text="", style="Card.TLabel")
        self.snd_lbl.pack(anchor="w", pady=(4, 6))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text=tr("▶  Прослушать"), style="Accent.TButton",
                   command=lambda: self.app.play_jackpot(force=True)).pack(side="left")
        ttk.Button(row, text=tr("Выбрать свой .wav…"), command=self._pick_sound).pack(side="left", padx=8)
        ttk.Button(row, text=tr("Стандартный"), command=self._default_sound).pack(side="left")
        self._sound_label()

    def _sound_label(self):
        f = self.cfg.get("sound_file")
        self.snd_lbl.config(text=tr("Сейчас: {f}").format(f=Path(f).name) if f else tr("Сейчас: стандартный мягкий колокольчик"))

    def _save_sound(self):
        self.cfg["sound_enabled"] = bool(self.snd_on.get())
        self.cfg["sound_volume"] = round(float(self.snd_vol.get()), 2)
        self.save("sound")

    def _pick_sound(self):
        from tkinter import filedialog
        f = filedialog.askopenfilename(parent=self.root, title=tr("Звук джекпота"),
                                       filetypes=[(tr("Звук WAV"), "*.wav")])
        if f:
            self.cfg["sound_file"] = f
            self.save("sound")
            self._sound_label()

    def _default_sound(self):
        self.cfg["sound_file"] = ""
        self.save("sound")
        self._sound_label()

    # ================= Лига и цены =================
    def _league(self, p):
        c = T.card(p, tr("Лига"), tr("«Авто» — текущая лига испытаний: новая лига подхватится сама."))
        self.league_var = tk.StringVar(value=self.cfg.get("league", "auto"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        self.league_box = ttk.Combobox(row, textvariable=self.league_var, state="readonly", width=34,
                                       values=["auto"])
        self.league_box.pack(side="left")
        self.league_box.bind("<<ComboboxSelected>>", lambda e: self._save_league())
        ttk.Button(row, text=tr("Обновить цены сейчас"), style="Accent.TButton",
                   command=lambda: self.app.q.put(("refresh",))).pack(side="left", padx=10)

        c = T.card(p, tr("Автообновление цен"),
                   tr("Цены подтягиваются при каждом запуске и потом в фоне, не мешая игре."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x")
        self.refresh_min = tk.IntVar(value=self.cfg.get("refresh_minutes", 10))
        ttk.Label(row, text=tr("Каждые"), style="Card.TLabel").pack(side="left")
        ttk.Spinbox(row, from_=5, to=120, increment=5, textvariable=self.refresh_min, width=5,
                    command=self._save_refresh).pack(side="left", padx=6)
        ttk.Label(row, text=tr("минут"), style="Card.TLabel").pack(side="left")

        c = T.card(p, tr("Что распознавать"),
                   tr("Чем меньше категорий, тем быстрее скан. Изменения применяются после обновления цен."))
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill="x", pady=(4, 0))
        self.cat_vars = {}
        items = [("exchange_types", k, v) for k, v in EXCHANGE_LABELS.items()] + \
                [("unique_types", k, v) for k, v in UNIQUE_LABELS.items()]
        for n, (group, key, label) in enumerate(items):
            var = tk.BooleanVar(value=key in self.cfg.get(group, []))
            self.cat_vars[(group, key)] = var
            ttk.Checkbutton(grid, text=label, variable=var, command=self._save_cats).grid(
                row=n % 7, column=n // 7, sticky="w", padx=(0, 18))
        self.cat_status = ttk.Label(c, text="", style="Muted.TLabel")
        self.cat_status.pack(anchor="w", pady=(6, 0))

    def _load_leagues(self):
        def work():
            try:
                from prices import PriceDB
                leagues = PriceDB(self.cfg, self.app.cache_dir).list_leagues()
                self.app.q.put(("call", lambda: self.league_box.config(values=["auto"] + leagues)))
                self._leagues_loaded = True
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _save_league(self):
        if self.league_var.get() != self.cfg.get("league"):
            self.cfg["league"] = self.league_var.get()
            self.save("league")

    def _save_refresh(self):
        try:
            self.cfg["refresh_minutes"] = max(5, int(self.refresh_min.get()))
            self.save()
        except (tk.TclError, ValueError):
            pass

    def _save_cats(self):
        for group in ("exchange_types", "unique_types"):
            self.cfg[group] = [k for (g, k), v in self.cat_vars.items() if g == group and v.get()]
        self.save()
        self.cat_status.config(text=tr("Сохранено. Нажми «Обновить цены сейчас», чтобы применить."))

    # ================= Сервис =================
    def _make_report(self):
        self.report_info.config(text=tr("Собираю отчёт…"))

        def work():
            try:
                import bugreport
                path = bugreport.make_report(self.app)
            except Exception as e:
                import logging
                logging.getLogger("report").exception("Отчёт не создан")
                msg = tr("Не получилось создать отчёт: {e}").format(e=e)
                self.app.q.put(("call", lambda: self.report_info.config(text=msg)))
                return

            def done():
                self.report_info.config(text=tr("Готово: {name} — на рабочем столе.").format(name=path.name))
                if sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", str(path)])
            self.app.q.put(("call", done))
        threading.Thread(target=work, daemon=True).start()

    def _debug_later(self):
        """Отладка кнопкой (у неё больше нет клавиши): 3 секунды — переключиться в игру на окно ритуала."""
        self.report_info.config(text=tr("Переключись в игру на окно ритуала — снимок через 3 секунды…"))
        self.root.after(3000, lambda: self.app.q.put(("debug",)))
        self.root.after(3600, lambda: self.report_info.config(
            text=tr("Снимок сохранён в папку debug — его же положит в отчёт кнопка «Создать отчёт».")))

    def _open_issue(self):
        import webbrowser
        import bugreport
        repo = (self.cfg.get("update_repo") or "Fu11Eg0/Exile-Appraiser").strip()
        webbrowser.open(bugreport.issue_url(repo, self.app.version))

    def _service(self, p):
        c = T.card(p, tr("Язык / Language"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        langs = [("auto", tr("Авто (как в Windows)")), ("ru", "Русский"), ("en", "English")]
        self.lang_var = tk.StringVar(value=dict(langs).get(self.cfg.get("language", "auto"), langs[0][1]))
        box = ttk.Combobox(row, textvariable=self.lang_var, values=[n for _, n in langs], state="readonly", width=24)
        box.pack(side="left")
        self.lang_btn = ttk.Button(row, text=tr("Перезапустить"), style="Accent.TButton", command=self.app.restart)

        def changed(_e=None):
            self.cfg["language"] = next(k for k, n in langs if n == self.lang_var.get())
            self.save()
            self.lang_btn.pack(side="left", padx=8)
        box.bind("<<ComboboxSelected>>", changed)

        # язык самой игры — на нём читаются подсказки (таблички, вейстоуны, цена по наведению, экспедиция)
        import gamelang
        grow = ttk.Frame(c, style="Card.TFrame")
        grow.pack(fill="x", pady=(10, 0))
        ttk.Label(grow, text=tr("Язык клиента игры:"), style="Card.TLabel").pack(side="left", padx=(0, 8))
        glangs = [("auto", tr("Авто (определит сама)"))] + \
            [(k, v[0]) for k, v in gamelang.LANGS.items()]
        self.glang_var = tk.StringVar(value=dict(glangs).get(self.cfg.get("game_lang", "auto"), glangs[0][1]))
        gbox = ttk.Combobox(grow, textvariable=self.glang_var, values=[n for _, n in glangs], state="readonly",
                            width=26)
        gbox.pack(side="left")
        gnote = ttk.Label(c, text="", style="Muted.TLabel", wraplength=560, justify="left")
        gnote.pack(anchor="w", pady=(4, 0))

        def gshow():
            cur = gamelang.current()
            note = tr("Сейчас: {l}. Предметы ритуала узнаются по картинкам на любом языке; текст подсказок "
                      "читается на языке клиента — для этого в Windows нужно распознавание текста этого языка "
                      "(ставится вместе с языком: Параметры → Время и язык → Язык).").format(
                l=gamelang.LANGS.get(cur, gamelang.LANGS["en"])[0])
            if cur == "th":
                note += " " + tr("Для тайского распознавания текста в Windows нет: читаются только английские "
                                 "названия предметов.")
            gnote.config(text=note)

        def gchanged(_e=None):
            self.cfg["game_lang"] = next(k for k, n in glangs if n == self.glang_var.get())
            self.save()
            gamelang.set_lang(self.cfg["game_lang"])
            gshow()
        gbox.bind("<<ComboboxSelected>>", gchanged)
        gshow()

        self.autostart = tk.BooleanVar(value=STARTUP_LNK.exists())
        ttk.Checkbutton(c, text=tr("Запускать вместе с Windows (тихо, в трей)"), variable=self.autostart,
                        command=self._toggle_autostart).pack(anchor="w", pady=(4, 0))

        c = T.card(p, tr("Отчёт об ошибке"),
                   tr("Что-то работает не так? Нажми — на рабочем столе появится архив с журналом, настройками и "
                      "снимком окна ритуала с последнего скана. Имя пользователя и пути к папкам в нём скрыты. "
                      "Пришли архив автору или прикрепи к проблеме на GitHub."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=tr("Создать отчёт"), style="Accent.TButton", command=self._make_report).pack(side="left")
        ttk.Button(row, text=tr("Сообщить на GitHub"), command=self._open_issue).pack(side="left", padx=8)
        ttk.Button(row, text=tr("Отладочный снимок через 3 с"), command=self._debug_later).pack(side="left")
        self.report_info = ttk.Label(c, text="", style="Muted.TLabel", wraplength=640, justify="left")
        self.report_info.pack(anchor="w", pady=(6, 0))

        c = T.card(p, tr("Обновления"),
                   tr("Новые версии берутся из релизов GitHub и ставятся, только если подпись автора совпала."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text=tr("Репозиторий:"), style="Card.TLabel").pack(side="left")
        self.repo_var = tk.StringVar(value=self.cfg.get("update_repo", ""))
        e = ttk.Entry(row, textvariable=self.repo_var, width=30)
        e.pack(side="left", padx=8)
        e.bind("<FocusOut>", lambda ev: self._save_repo())
        ttk.Button(row, text=tr("Проверить"), command=self._check_update).pack(side="left")
        self.update_btn = ttk.Button(row, text=tr("Установить"), style="Accent.TButton", command=self._install_update)
        self.auto_upd = tk.BooleanVar(value=self.cfg.get("auto_check_updates", True))
        ttk.Checkbutton(c, text=tr("Проверять при запуске"), variable=self.auto_upd,
                        command=self._save_repo).pack(anchor="w", pady=(6, 0))
        self.update_lbl = ttk.Label(c, text=tr("Установлена версия {v}").format(v=self.app.version), style="Muted.TLabel",
                                    wraplength=660, justify="left")
        self.update_lbl.pack(anchor="w", pady=(4, 0))
        self.update_info = None

        c = T.card(p, tr("Самопроверка"),
                   tr("Проверяет распознавание каждого предмета из базы: обычный вид, отложенный предмет "
                   "и под курсором. Займёт несколько минут, результат — в selftest_report.txt."))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=tr("Запустить самопроверку"), command=self._selftest).pack(side="left")
        ttk.Button(row, text=tr("Открыть отчёт"), command=lambda: self._open("selftest_report.txt")).pack(
            side="left", padx=8)

        c = T.card(p, tr("О программе"))
        ttk.Label(c, text=tr("Exile Appraiser v{v}  •  автор: {a}\n"
                             "Цены: poe.ninja. Программа только смотрит на экран — в игру и её память не вмешивается."
                             ).format(v=self.app.version, a=AUTHOR),
                  style="Card.TLabel", justify="left").pack(anchor="w", pady=(4, 0))

        c = T.card(p, tr("Файлы"))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=tr("Папка программы"), command=lambda: self._open(".")).pack(side="left")
        ttk.Button(row, text=tr("Лог"), command=lambda: self._open("app.log")).pack(side="left", padx=8)
        ttk.Button(row, text=tr("Отладка"), command=lambda: self._open("debug")).pack(side="left")
        ttk.Button(row, text=tr("Выйти из программы"), command=lambda: self.app.q.put(("quit",))).pack(side="right")

    def _save_repo(self):
        repo = self.repo_var.get().strip().removeprefix("https://github.com/").strip("/")
        self.repo_var.set(repo)
        self.cfg["update_repo"] = repo
        self.cfg["auto_check_updates"] = bool(self.auto_upd.get())
        self.save()

    def _check_update(self):
        self._save_repo()
        self.update_lbl.config(text=tr("Проверяю…"), foreground=T.MUTED)
        self.app.check_updates(manual=True)

    def show_update(self, info=None, error=None):
        """Вызывается приложением с результатом проверки."""
        self.update_info = info
        if error:
            self.update_lbl.config(text=error, foreground=T.RED)
            self.update_btn.pack_forget()
        elif info:
            notes = f"\n{info['notes'][:400]}" if info.get("notes") else ""
            self.update_lbl.config(text=tr("Доступна версия {new} (у тебя {cur}).").format(new=info["version"], cur=self.app.version) + notes,
                                   foreground=T.GOLD)
            self.update_btn.pack(side="left", padx=8)
            self.badge.config(text=tr("● доступно обновление {v}").format(v=info["version"]), fg=T.GOLD)
        else:
            self.update_lbl.config(text=tr("У тебя последняя версия ({v})").format(v=self.app.version), foreground=T.GREEN)
            self.update_btn.pack_forget()

    def _install_update(self):
        if self.update_info:
            self.update_btn.pack_forget()
            self.update_lbl.config(text=tr("Скачиваю и проверяю подпись…"), foreground=T.MUTED)
            self.app.install_update(self.update_info)

    def _open(self, rel):
        path = self.app.app_dir / rel
        if rel == "debug":
            path.mkdir(exist_ok=True)
        try:
            os.startfile(str(path))
        except Exception:
            pass

    def _selftest(self):
        from paths import FROZEN
        if FROZEN:
            subprocess.Popen([sys.executable, "--selftest"], cwd=self.app.app_dir)
            self.update_lbl.config(text=tr("Самопроверка запущена в фоне — через несколько минут нажми «Открыть отчёт»"),
                                   foreground=T.MUTED)
            return
        bat = self.app.app_dir / "selftest.bat"
        try:
            os.startfile(str(bat))
        except Exception:
            subprocess.Popen([sys.executable, str(self.app.app_dir / "selftest.py")], cwd=self.app.app_dir)

    def _toggle_autostart(self):
        if self.autostart.get():
            make_autostart(self.app.app_dir)
        else:
            try:
                STARTUP_LNK.unlink()
            except FileNotFoundError:
                pass
        self.autostart.set(STARTUP_LNK.exists())
