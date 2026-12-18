"""Аккуратное уведомление в углу экрана — только о новой версии программы.

Не забирает фокус у игры, само плавно исчезает через 15 секунд.
"""
import ctypes
import sys
import tkinter as tk

import theme as T
from i18n import tr


def _work_area(root):
    """Рабочая область экрана без панели задач."""
    if sys.platform == "win32":
        try:
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 48


class Toast:
    current = None

    def __init__(self, root, title, text, button=None, on_click=None, seconds=15):
        if Toast.current:
            Toast.current.close()
        Toast.current = self
        self.root = root
        w = self.win = tk.Toplevel(root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        try:
            w.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        w.configure(bg=T.GOLD_DIM)                          # тонкая золотая рамка
        body = tk.Frame(w, bg=T.PANEL, padx=14, pady=12)
        body.pack(padx=1, pady=1)

        top = tk.Frame(body, bg=T.PANEL)
        top.pack(fill="x")
        try:
            from PIL import ImageTk
            from tray import make_icon_image
            self._img = ImageTk.PhotoImage(make_icon_image(36))
            tk.Label(top, image=self._img, bg=T.PANEL).pack(side="left", padx=(0, 10))
        except Exception:
            pass
        box = tk.Frame(top, bg=T.PANEL)
        box.pack(side="left", fill="x")
        tk.Label(box, text=title, bg=T.PANEL, fg=T.GOLD, font=T.FONT_B, anchor="w").pack(anchor="w")
        tk.Label(box, text=text, bg=T.PANEL, fg=T.TEXT, font=T.FONT_SMALL, justify="left",
                 wraplength=250, anchor="w").pack(anchor="w")
        x = tk.Label(top, text="✕", bg=T.PANEL, fg=T.MUTED, font=T.FONT_SMALL, cursor="hand2")
        x.pack(side="right", anchor="n", padx=(10, 0))
        x.bind("<Button-1>", lambda e: self.close())

        if button:
            row = tk.Frame(body, bg=T.PANEL)
            row.pack(fill="x", pady=(10, 0))
            for text_, cmd, accent in ((button, on_click, True), (tr("Позже"), None, False)):
                b = tk.Label(row, text=text_, padx=12, pady=4, cursor="hand2", font=T.FONT_B if accent else T.FONT,
                             bg=T.GOLD if accent else T.PANEL_2, fg=T.ON_GOLD if accent else T.TEXT)
                b.pack(side="left", padx=(0, 8))
                b.bind("<Button-1>", lambda e, c=cmd: (self.close(), c and c()))

        w.update_idletasks()
        l, t, r, b = _work_area(root)
        ww, hh = w.winfo_reqwidth(), w.winfo_reqheight()
        w.geometry(f"+{r - ww - 16}+{b - hh - 16}")
        self._no_activate()
        w.deiconify()
        self._alpha = 0.0
        self._fade(+1)
        self._timer = root.after(seconds * 1000, lambda: self._fade(-1))

    def _no_activate(self):
        """Окно не забирает фокус у игры и не появляется на панели задач."""
        if sys.platform != "win32":
            return
        try:
            u = ctypes.windll.user32
            hwnd = u.GetAncestor(self.win.winfo_id(), 2) or self.win.winfo_id()   # GA_ROOT
            ex = u.GetWindowLongW(hwnd, -20)                                       # GWL_EXSTYLE
            u.SetWindowLongW(hwnd, -20, ex | 0x08000000 | 0x00000080)              # NOACTIVATE | TOOLWINDOW
        except Exception:
            pass

    def _fade(self, direction):
        if not self.win:
            return
        self._alpha = max(0.0, min(0.97, self._alpha + 0.12 * direction))
        try:
            self.win.attributes("-alpha", self._alpha)
        except tk.TclError:
            pass
        if direction > 0 and self._alpha < 0.97:
            self.root.after(20, lambda: self._fade(+1))
        elif direction < 0:
            if self._alpha <= 0:
                self.close()
            else:
                self.root.after(30, lambda: self._fade(-1))

    def close(self):
        if self.win:
            try:
                self.root.after_cancel(self._timer)
            except Exception:
                pass
            self.win.destroy()
            self.win = None
        if Toast.current is self:
            Toast.current = None
