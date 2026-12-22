"""Тёмная тема для всех окон программы (tkinter / ttk)."""
import tkinter as tk
from tkinter import ttk

# Темы оформления окна программы. Цвета ценников в игре задаются отдельно — палитрой.
THEMES = {
    "dark": {"name": "Тёмная", "dark": True,
             "BG": "#15171c", "PANEL": "#1d2027", "PANEL_2": "#252932", "BORDER": "#323743",
             "TEXT": "#e4e6eb", "MUTED": "#8c919c", "GOLD": "#d9a441", "GOLD_DIM": "#a77b2c",
             "GREEN": "#35e07a", "RED": "#ff5c5c", "ORANGE": "#f0a640", "SIDEBAR": "#101216",
             "HOVER": "#191c22", "SELECT": "#2a2f3a", "ACTIVE": "#2e333d", "GOLD_HOT": "#e6b55a",
             "ON_GOLD": "#1a1408", "OFF": "#5d626d"},
    "graphite": {"name": "Графит (светлее)", "dark": True,
                 "BG": "#24272e", "PANEL": "#2e323a", "PANEL_2": "#3a3f49", "BORDER": "#4f5562",
                 "TEXT": "#f4f5f7", "MUTED": "#b9bec8", "GOLD": "#f0bb52", "GOLD_DIM": "#b8872e",
                 "GREEN": "#4ff08f", "RED": "#ff7070", "ORANGE": "#ffb658", "SIDEBAR": "#1b1e23",
                 "HOVER": "#292d34", "SELECT": "#454b57", "ACTIVE": "#474d59", "GOLD_HOT": "#f7cd78",
                 "ON_GOLD": "#1a1408", "OFF": "#7d838f"},
    "contrast": {"name": "Высокий контраст", "dark": True,
                 "BG": "#000000", "PANEL": "#0c0c0c", "PANEL_2": "#1e1e1e", "BORDER": "#8a8a8a",
                 "TEXT": "#ffffff", "MUTED": "#dcdcdc", "GOLD": "#ffd23f", "GOLD_DIM": "#c9971a",
                 "GREEN": "#44ff90", "RED": "#ff6b6b", "ORANGE": "#ffb84d", "SIDEBAR": "#000000",
                 "HOVER": "#1c1c1c", "SELECT": "#3d3d3d", "ACTIVE": "#333333", "GOLD_HOT": "#ffe07a",
                 "ON_GOLD": "#000000", "OFF": "#9a9a9a"},
    "light": {"name": "Светлая", "dark": False,
              "BG": "#eceef2", "PANEL": "#ffffff", "PANEL_2": "#e4e7ec", "BORDER": "#c3c8d1",
              "TEXT": "#16191f", "MUTED": "#555b66", "GOLD": "#8f600b", "GOLD_DIM": "#c4922c",
              "GREEN": "#13834a", "RED": "#cc2f2f", "ORANGE": "#b35c00", "SIDEBAR": "#e1e4ea",
              "HOVER": "#d6dae1", "SELECT": "#f2e2bd", "ACTIVE": "#d5d9e0", "GOLD_HOT": "#a8741a",
              "ON_GOLD": "#ffffff", "OFF": "#8a909b"},
    "ritual": {"name": "Ритуал (бордовая)", "dark": True,
               "BG": "#1b1013", "PANEL": "#26161a", "PANEL_2": "#341e24", "BORDER": "#55313a",
               "TEXT": "#f3e8e5", "MUTED": "#bfa29e", "GOLD": "#e7b552", "GOLD_DIM": "#a97a2e",
               "GREEN": "#44e083", "RED": "#ff6464", "ORANGE": "#f3a845", "SIDEBAR": "#130a0c",
               "HOVER": "#211216", "SELECT": "#452830", "ACTIVE": "#40242b", "GOLD_HOT": "#f0c674",
               "ON_GOLD": "#1a1006", "OFF": "#7a6064"},
}
DEFAULT = "dark"
CURRENT = DEFAULT
BG = PANEL = PANEL_2 = BORDER = TEXT = MUTED = GOLD = GOLD_DIM = GREEN = RED = ORANGE = ""
SIDEBAR = HOVER = SELECT = ACTIVE = GOLD_HOT = ON_GOLD = OFF = ""
IS_DARK = True


def set_theme(name):
    """Включает тему (цвета модуля меняются). Окна после этого нужно перестроить — см. Dashboard.rebuild."""
    global CURRENT, IS_DARK
    t = THEMES.get(name) or THEMES[DEFAULT]
    CURRENT = name if name in THEMES else DEFAULT
    IS_DARK = t["dark"]
    g = globals()
    for k, v in t.items():
        if k.isupper():
            g[k] = v


set_theme(DEFAULT)


def readable(color):
    """Цвет из палитры ценников, но читаемый на фоне текущей темы: на светлой — затемняем,
    пока контраст с белым не станет нормальным (≥ 4.5:1)."""
    if IS_DARK:
        return color
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError):
        return TEXT

    def lum(r, g, b):
        def ch(v):
            v /= 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)
    for _ in range(40):
        if 1.05 / (lum(r, g, b) + 0.05) >= 4.5:
            break
        r, g, b = int(r * 0.92), int(g * 0.92), int(b * 0.92)
    return f"#{r:02x}{g:02x}{b:02x}"

FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI", 10, "bold")
FONT_H = ("Segoe UI Semibold", 13)
FONT_SMALL = ("Segoe UI", 9)


def apply(root: tk.Misc):
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL_2, bordercolor=BORDER,
                 lightcolor=BORDER, darkcolor=BORDER, troughcolor=PANEL_2, font=FONT,
                 focuscolor=GOLD, selectbackground=GOLD_DIM, selectforeground=TEXT,
                 insertcolor=TEXT, arrowcolor=TEXT)
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("Card.TLabel", background=PANEL)
    st.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=FONT_SMALL)
    st.configure("Head.TLabel", background=BG, foreground=TEXT, font=FONT_H)
    st.configure("Sub.TLabel", background=BG, foreground=MUTED, font=FONT_SMALL)
    st.configure("Section.TLabel", background=PANEL, foreground=GOLD, font=FONT_B)

    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 4, 0, 0),
                 bordercolor=BG, lightcolor=BG, darkcolor=BG)
    st.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(14, 7), borderwidth=0,
                 font=FONT, bordercolor=BG, lightcolor=BG, darkcolor=BG, focuscolor=PANEL)
    # одинаковые отступы и без «выдвигания» у выбранной вкладки — иначе она проседает вниз
    st.map("TNotebook.Tab", background=[("selected", PANEL), ("active", PANEL_2)],
           foreground=[("selected", GOLD), ("active", TEXT)],
           lightcolor=[("selected", PANEL)], bordercolor=[("selected", PANEL)],
           padding=[("selected", (14, 7))], expand=[("selected", (0, 0, 0, 0))])

    st.configure("TButton", background=PANEL_2, foreground=TEXT, padding=(12, 6), borderwidth=1,
                 relief="flat")
    st.map("TButton", background=[("pressed", BORDER), ("active", ACTIVE)],
           bordercolor=[("focus", GOLD_DIM)])
    st.configure("Accent.TButton", background=GOLD, foreground=ON_GOLD, font=FONT_B)
    st.map("Accent.TButton", background=[("disabled", PANEL_2), ("pressed", GOLD_DIM), ("active", GOLD_HOT)],
           foreground=[("disabled", OFF)])
    st.map("TButton", foreground=[("disabled", OFF)])
    st.configure("Key.TButton", background=PANEL_2, foreground=GOLD, font=FONT_B, padding=(10, 5),
                 width=18)
    st.map("Key.TButton", background=[("active", ACTIVE)])
    st.configure("Capture.TButton", background=GOLD_DIM, foreground=ON_GOLD, font=FONT_B,
                 padding=(10, 5), width=18)

    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=PANEL, foreground=TEXT, indicatorbackground=PANEL_2,
                     indicatorforeground=GOLD, padding=(2, 3))
        st.map(w, background=[("active", PANEL)], foreground=[("disabled", OFF), ("active", GOLD)],
               indicatorbackground=[("selected", PANEL_2), ("active", BORDER)])
    st.configure("TSpinbox", fieldbackground=PANEL_2, foreground=TEXT, arrowsize=12, padding=4)
    st.configure("TCombobox", fieldbackground=PANEL_2, foreground=TEXT, padding=4)
    st.configure("TEntry", fieldbackground=PANEL_2, foreground=TEXT, insertcolor=TEXT, padding=5)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL_2)], foreground=[("readonly", TEXT)])
    st.configure("Horizontal.TScale", background=GOLD, troughcolor=PANEL_2, bordercolor=PANEL,
                 lightcolor=GOLD, darkcolor=GOLD_DIM, sliderlength=18, sliderthickness=16)
    st.map("Horizontal.TScale", background=[("active", GOLD_HOT)])
    # таблица цен
    st.configure("Price.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=28,
                 borderwidth=0, font=FONT)
    st.map("Price.Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
    st.configure("Price.Treeview.Heading", background=PANEL_2, foreground=MUTED, font=FONT_SMALL,
                 relief="flat", borderwidth=0, padding=(8, 6))
    st.map("Price.Treeview.Heading", background=[("active", BORDER)], foreground=[("active", TEXT)])
    st.layout("Price.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    st.configure("Vertical.TScrollbar", background=PANEL_2, troughcolor=PANEL, bordercolor=PANEL,
                 lightcolor=PANEL_2, darkcolor=PANEL_2, arrowcolor=MUTED, gripcount=0)
    st.map("Vertical.TScrollbar", background=[("active", BORDER)])
    st.configure("Small.TButton", padding=(9, 4), font=FONT_SMALL)
    # Колёсико над выпадающим списком или полем с числом прокручивает страницу,
    # а не меняет лигу / палитру / порог случайно
    for cls in ("TCombobox", "TSpinbox"):
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            root.unbind_class(cls, ev)
    root.option_add("*TCombobox*Listbox.background", PANEL_2)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", GOLD_DIM)
    return st


def dark_titlebar(win: tk.Misc):
    """Заголовок окна в цвет темы (тёмный или светлый) на Windows 10/11."""
    import ctypes
    import sys
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1 if IS_DARK else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (новые и старые сборки)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), 4) == 0:
                break
    except Exception:
        pass


def card(parent, title=None, sub=None):
    """Карточка-секция с заголовком."""
    f = ttk.Frame(parent, style="Card.TFrame", padding=(14, 10))
    f.pack(fill="x", pady=(0, 10))
    if title:
        ttk.Label(f, text=title, style="Section.TLabel").pack(anchor="w")
    if sub:
        ttk.Label(f, text=sub, style="Muted.TLabel", wraplength=680, justify="left").pack(anchor="w", pady=(0, 6))
    return f


class ScrollFrame(ttk.Frame):
    """Прокручиваемая страница: колёсико мыши работает, полоса прокрутки видна только при нужде."""

    def __init__(self, parent, bg=None, **kw):
        super().__init__(parent, style="Card.TFrame", **kw)
        self.canvas = tk.Canvas(self, bg=bg or PANEL, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="Card.TFrame", padding=(14, 14))
        self._win = self.canvas.create_window(0, 0, anchor="nw", window=self.inner)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self._update())
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self._update()))
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))

    def _update(self):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        need = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 2
        if need and not self.bar.winfo_ismapped():
            self.bar.pack(side="right", fill="y")
        elif not need and self.bar.winfo_ismapped():
            self.bar.pack_forget()
            self.canvas.yview_moveto(0)

    def _wheel(self, e):
        if self.bar.winfo_ismapped():
            self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")


class Toggle(tk.Canvas):
    """Переключатель-«таблетка» (вкл/выкл) — для главных режимов программы."""
    W, H = 46, 24

    def __init__(self, parent, variable: tk.BooleanVar, command=None, bg=None):
        super().__init__(parent, width=self.W, height=self.H, bg=bg or PANEL, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.var, self.command = variable, command
        self.bind("<Button-1>", self._click)
        self._trace = variable.trace_add("write", lambda *_: self.draw())
        self.bind("<Destroy>", lambda e: self._untrace())
        self.draw()

    def _untrace(self):
        try:
            self.var.trace_remove("write", self._trace)
        except Exception:
            pass

    def _click(self, _e=None):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def draw(self):
        self.delete("all")
        on = bool(self.var.get())
        w, h, r = self.W, self.H, self.H / 2
        fill = GOLD if on else OFF
        self.create_oval(0, 0, h, h, fill=fill, outline=fill)
        self.create_oval(w - h, 0, w, h, fill=fill, outline=fill)
        self.create_rectangle(r, 0, w - r, h, fill=fill, outline=fill)
        x = w - r if on else r
        knob = BG if on else TEXT
        self.create_oval(x - r + 3, 3, x + r - 3, h - 3, fill=knob, outline=knob)
