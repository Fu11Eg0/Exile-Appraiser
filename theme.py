"""Тёмная тема для всех окон программы (tkinter / ttk)."""
import tkinter as tk
from tkinter import ttk

BG = "#15171c"        # фон окна
PANEL = "#1d2027"     # карточки / вкладки
PANEL_2 = "#252932"   # поля ввода, кнопки
BORDER = "#323743"
TEXT = "#e4e6eb"
MUTED = "#8c919c"
GOLD = "#d9a441"      # акцент — золото ритуала
GOLD_DIM = "#a77b2c"
GREEN = "#35e07a"
RED = "#ff5c5c"
ORANGE = "#f0a640"
SIDEBAR = "#101216"   # левое меню
HOVER = "#191c22"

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
    st.map("TButton", background=[("pressed", BORDER), ("active", "#2e333d")],
           bordercolor=[("focus", GOLD_DIM)])
    st.configure("Accent.TButton", background=GOLD, foreground="#1a1408", font=FONT_B)
    st.map("Accent.TButton", background=[("pressed", GOLD_DIM), ("active", "#e6b55a")])
    st.configure("Key.TButton", background=PANEL_2, foreground=GOLD, font=FONT_B, padding=(10, 5),
                 width=18)
    st.map("Key.TButton", background=[("active", "#2e333d")])
    st.configure("Capture.TButton", background=GOLD_DIM, foreground="#ffffff", font=FONT_B,
                 padding=(10, 5), width=18)

    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=PANEL, foreground=TEXT, indicatorbackground=PANEL_2,
                     indicatorforeground=GOLD, padding=(2, 3))
        st.map(w, background=[("active", PANEL)], foreground=[("active", GOLD)],
               indicatorbackground=[("selected", PANEL_2), ("active", BORDER)])
    st.configure("TSpinbox", fieldbackground=PANEL_2, foreground=TEXT, arrowsize=12, padding=4)
    st.configure("TCombobox", fieldbackground=PANEL_2, foreground=TEXT, padding=4)
    st.configure("TEntry", fieldbackground=PANEL_2, foreground=TEXT, insertcolor=TEXT, padding=5)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL_2)], foreground=[("readonly", TEXT)])
    st.configure("Horizontal.TScale", background=GOLD, troughcolor=PANEL_2, bordercolor=PANEL,
                 lightcolor=GOLD, darkcolor=GOLD_DIM, sliderlength=18, sliderthickness=16)
    st.map("Horizontal.TScale", background=[("active", "#e6b55a")])
    # таблица цен
    st.configure("Price.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=28,
                 borderwidth=0, font=FONT)
    st.map("Price.Treeview", background=[("selected", "#2a2f3a")], foreground=[("selected", TEXT)])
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
    """Тёмный заголовок окна на Windows 10/11."""
    import ctypes
    import sys
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1)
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

    def __init__(self, parent, bg=PANEL, **kw):
        super().__init__(parent, style="Card.TFrame", **kw)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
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
