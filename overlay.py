"""Прозрачный оверлей поверх игры (Windows, tkinter) + выбор области мышью."""
import ctypes
import sys
import tkinter as tk
from i18n import tr

TRANSPARENT = "#010101"

COLORS = {
    "jackpot": "#FFC832",  # золото — от 2 div
    "good":    "#35E07A",  # зелёный — от 5c
    "mid":     "#8AB4F8",  # голубой — от 1c
    "trash":   "#FF5050",  # красный — дешевле 1c
}


def _virtual_screen():
    if sys.platform == "win32":
        u = ctypes.windll.user32
        return (u.GetSystemMetrics(76), u.GetSystemMetrics(77),
                u.GetSystemMetrics(78), u.GetSystemMetrics(79))
    return 0, 0, 1920, 1080


def _geom(x, y, w, h):
    return f"{w}x{h}{'+' if x >= 0 else ''}{x}{'+' if y >= 0 else ''}{y}"


def _exclude_from_capture(win) -> bool:
    """Win10 2004+: оверлей не попадает на скриншоты, его не нужно прятать перед сканом."""
    if sys.platform != "win32":
        return False
    try:
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11))
    except Exception:
        return False


def _click_through(win):
    if sys.platform != "win32":
        return
    GWL_EXSTYLE = -20
    flags = 0x80000 | 0x20 | 0x80 | 0x08000000  # LAYERED|TRANSPARENT|TOOLWINDOW|NOACTIVATE
    hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
    style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | flags)


class Overlay:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.vx, self.vy, self.vw, self.vh = _virtual_screen()
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.win.geometry(_geom(self.vx, self.vy, self.vw, self.vh))
        self.canvas = tk.Canvas(self.win, bg=TRANSPARENT, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.win.update_idletasks()
        _click_through(self.win)
        self.capture_safe = _exclude_from_capture(self.win)
        self.win.withdraw()
        self._hide_job = None
        self.visible = False

    def set_show_on_capture(self, show: bool):
        if sys.platform != "win32":
            return
        try:
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id())
            ok = ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x0 if show else 0x11)
            self.capture_safe = (not show) and bool(ok)
        except Exception:
            pass

    def scroll(self, dy):
        """Запасной оверлей не умеет сдвигать ценники — при прокрутке списка просто прячем их."""
        if dy and self.visible:
            self.hide()

    def hide(self):
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
        self.canvas.delete("all")
        self.win.withdraw()
        self.visible = False

    def _show(self, seconds):
        self.visible = True
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        _click_through(self.win)
        if self.capture_safe:
            _exclude_from_capture(self.win)
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
        if seconds:
            self._hide_job = self.root.after(int(seconds * 1000), self.hide)

    def _label(self, x, y, text, color, size=11, anchor="s"):
        t = self.canvas.create_text(x, y, text=text, fill=color, anchor=anchor,
                                    font=("Segoe UI", size, "bold"))
        x0, y0, x1, y1 = self.canvas.bbox(t)
        r = self.canvas.create_rectangle(x0 - 3, y0 - 1, x1 + 3, y1 + 1,
                                         fill="#0D0D0D", outline=color)
        self.canvas.tag_raise(t, r)

    def message(self, region, text, color="#FFFFFF", seconds=4):
        self.canvas.delete("all")
        x = (region[0] if region else self.vx + 40) - self.vx
        y = (region[1] if region else self.vy + 40) - self.vy
        self._label(x, max(20, y - 4), text, color, 12, anchor="sw")
        self._show(seconds)

    def show_results(self, region, results, summary, seconds, cfg=None):
        """results: список dict {x,y,w,h (в координатах области), text, tier}"""
        cfg = cfg or {}
        colors = {**COLORS, **cfg.get("colors", {})}
        below = cfg.get("label_position") == "below"
        self.canvas.delete("all")
        rx, ry = region[0] - self.vx, region[1] - self.vy
        for r in results:
            col = "#CBD2DE" if r.get("silver") else colors[r["tier"]]
            x0, y0 = rx + r["x"], ry + r["y"]
            x1, y1 = x0 + r["w"], y0 + r["h"]
            if r["tier"] == "jackpot":
                self.canvas.create_rectangle(x0 - 3, y0 - 3, x1 + 3, y1 + 3, outline=col, width=4)
                self.canvas.create_rectangle(x0 + 2, y0 + 2, x1 - 2, y1 - 2, outline="#FFF2B0", width=1)
            else:
                self.canvas.create_rectangle(x0, y0, x1, y1, outline=col, width=3)
            size = cfg.get("label_font_size") or max(8, min(13, int(min(r["w"], 60) / 5)))
            size = max(7, round(size * float(cfg.get("overlay_scale", 1.0) or 1.0)))
            if below:
                self._label((x0 + x1) / 2, y1 + 4, r["text"], col, size, anchor="n")
            else:
                self._label((x0 + x1) / 2, y1 - 2, r["text"], col, size)
        if summary:                                  # надпись под сеткой, по центру
            text = summary.get("text", "") if isinstance(summary, dict) else summary
            warm = isinstance(summary, dict) and summary.get("kind") == "defer"
            grid = (cfg or {}).get("_grid")
            cx = rx + (grid[0] + 6.08 * grid[2] if grid else region[2] / 2)
            cy = ry + (grid[1] + 10.7 * grid[2] if grid else region[3] + 12)
            self._label(cx, cy, text, "#FF9C8A" if warm else "#F0D9A8", 12, anchor="center")
        self._show(seconds)


class RegionSelector:
    """Полупрозрачный экран: зажми ЛКМ и обведи окно награды ритуала. Esc — отмена."""

    def __init__(self, root: tk.Tk, on_done):
        self.on_done = on_done
        vx, vy, vw, vh = _virtual_screen()
        self.vx, self.vy = vx, vy
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.35)
        self.win.geometry(_geom(vx, vy, vw, vh))
        self.c = tk.Canvas(self.win, bg="black", cursor="crosshair", highlightthickness=0)
        self.c.pack(fill="both", expand=True)
        self.c.create_text(vw // 2, 60, fill="white", font=("Segoe UI", 18, "bold"),
                           text=tr("Обведи окно награды ритуала мышью  •  Esc — отмена"))
        self.start = None
        self.rect = None
        self.c.bind("<ButtonPress-1>", self._down)
        self.c.bind("<B1-Motion>", self._move)
        self.c.bind("<ButtonRelease-1>", self._up)
        self.win.bind("<Escape>", lambda e: self._finish(None))
        self.win.focus_force()

    def _down(self, e):
        self.start = (e.x, e.y)
        self.rect = self.c.create_rectangle(e.x, e.y, e.x, e.y, outline="#FFC832", width=3)

    def _move(self, e):
        if self.start:
            self.c.coords(self.rect, self.start[0], self.start[1], e.x, e.y)

    def _up(self, e):
        if not self.start:
            return
        x0, x1 = sorted((self.start[0], e.x))
        y0, y1 = sorted((self.start[1], e.y))
        if x1 - x0 < 40 or y1 - y0 < 40:
            return self._finish(None)
        self._finish([x0 + self.vx, y0 + self.vy, x1 - x0, y1 - y0])

    def _finish(self, region):
        self.win.destroy()
        self.on_done(region)
