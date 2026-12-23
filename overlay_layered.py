"""Красивый оверлей: окно Windows с попиксельной прозрачностью (UpdateLayeredWindow).

Картинку рисует render.py (Pillow), окно только показывает её: сквозь него проходят клики,
оно не забирает фокус у игры и (по умолчанию) не попадает на скриншоты и запись экрана.
Если что-то пойдёт не так, main.py возьмёт простой оверлей из overlay.py.
"""
import ctypes
import time
from ctypes import wintypes

import numpy as np
from PIL import Image

import render

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

WS_POPUP = 0x80000000
WS_EX = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000  # LAYERED|TRANSPARENT|TOPMOST|TOOLWINDOW|NOACTIVATE
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST = wintypes.HWND(-1)
SWP_FLAGS = 0x0010 | 0x0040  # NOACTIVATE | SHOWWINDOW
ULW_ALPHA = 2
WDA_NONE, WDA_EXCLUDEFROMCAPTURE = 0x0, 0x11

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


def _setup_types():
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                           ctypes.POINTER(wintypes.SIZE), wintypes.HDC,
                                           ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
                                           ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class LayeredOverlay:
    """Тот же интерфейс, что у overlay.Overlay: visible, capture_safe, hide(), message(), show_results()."""

    def __init__(self, root, show_on_capture=False):
        _setup_types()
        self.root = root
        self.visible = False
        self._job = None
        self._hide_job = None
        self._scene = None
        self._t0 = 0.0
        self._proc = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))  # держим ссылку!
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=hinst,
                         lpszClassName="ExileAppraiserOverlay")
        user32.RegisterClassExW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(WS_EX, "ExileAppraiserOverlay", "Exile Appraiser overlay", WS_POPUP,
                                           0, 0, 1, 1, None, None, hinst, None)
        if not self.hwnd:
            raise OSError("CreateWindowExW failed")
        self.capture_safe = False
        self.set_show_on_capture(show_on_capture)

    def set_show_on_capture(self, show: bool):
        """show=True — оверлей виден в OBS / на записи (перед каждым сканом он прячется на мгновение)."""
        ok = bool(user32.SetWindowDisplayAffinity(self.hwnd, WDA_NONE if show else WDA_EXCLUDEFROMCAPTURE))
        self.capture_safe = (not show) and ok

    # ---------- вывод картинки в окно ----------
    def _blit(self, img, x, y):
        self._last_img, self._last_pos = img, (x, y)
        w, h = img.size
        arr = np.asarray(img, dtype=np.uint16)                  # RGBA
        a = arr[:, :, 3:4]
        bgra = np.empty((h, w, 4), np.uint8)
        bgra[:, :, 0] = (arr[:, :, 2] * a[:, :, 0] // 255)       # премультипликация альфы
        bgra[:, :, 1] = (arr[:, :, 1] * a[:, :, 0] // 255)
        bgra[:, :, 2] = (arr[:, :, 0] * a[:, :, 0] // 255)
        bgra[:, :, 3] = a[:, :, 0]
        screen_dc = user32.GetDC(None)
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        bmi = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h,
                               biPlanes=1, biBitCount=32, biCompression=0)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        try:
            ctypes.memmove(bits, bgra.ctypes.data, bgra.nbytes)
            old = gdi32.SelectObject(mem_dc, hbmp)
            blend = BLENDFUNCTION(0, 0, 255, 1)
            user32.UpdateLayeredWindow(self.hwnd, screen_dc, ctypes.byref(wintypes.POINT(x, y)),
                                       ctypes.byref(wintypes.SIZE(w, h)), mem_dc,
                                       ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA)
            gdi32.SelectObject(mem_dc, old)
        finally:
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)

    CROSS = 0.16          # с: старые рамки гаснут, пока проявляются новые (реролл, новый скан)

    def _frame(self, t, fade=1.0):
        """Кадр сцены; при прокрутке списка Экспедиции — сдвинутый на dy и обрезанный по списку."""
        img = self._scene.frame_at(t, fade)
        prev = getattr(self, "_prev_img", None)
        if prev is not None:
            if t < self.CROSS:
                k = 1.0 - t / self.CROSS
                if prev.size == img.size:
                    old = prev.copy()
                else:                          # другая высота (плашка снизу): угол тот же — кладём в новый размер
                    old = Image.new("RGBA", img.size, (0, 0, 0, 0))
                    old.paste(prev.crop((0, 0, min(prev.width, img.width), min(prev.height, img.height))), (0, 0))
                old.putalpha(old.getchannel("A").point(lambda a: int(a * k)))
                img = Image.alpha_composite(old, img)
            else:
                self._prev_img = None
        dy = int(round(getattr(self, "_dy", 0)))
        if not dy or not getattr(self, "_clip", None):
            return img
        c0, c1 = self._clip
        out = Image.new("RGBA", img.size, (0, 0, 0, 0))
        src = img.crop((0, max(0, c0 - dy), img.width, max(0, min(img.height, c1 - dy))))
        out.paste(src, (0, max(c0, c0 + dy) if dy > 0 else c0))
        return out

    def scroll(self, dy):
        """Список рецептов прокрутили на dy пикселей (от того места, где ценники были построены)."""
        if not self.visible or not self._scene or not getattr(self, "_clip", None):
            return
        if abs(dy) >= self._clip[1] - self._clip[0]:
            self.hide()
            return
        if int(round(dy)) != int(round(getattr(self, "_dy", 0))):
            self._dy = dy
            self._blit(self._frame(time.time() - self._t0), *self._pos)

    def _start(self, scene, x, y, seconds, clip=None):
        self._stop_anim()
        # если на экране уже были цены на этом же месте — плавно гасим их под новыми
        self._prev_img = self._last_img if (self.visible and getattr(self, "_last_pos", None) == (x, y)) else None
        self._scene, self._pos = scene, (x, y)
        self._clip, self._dy = clip, 0
        self._t0 = time.time()
        self._blit(self._frame(0, fade=0.0), x, y)
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, 0x0001 | 0x0002 | SWP_FLAGS)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.visible = True
        self._tick()
        if seconds:
            self._hide_job = self.root.after(int(seconds * 1000), self.hide)

    def _tick(self):
        if not self.visible or not self._scene:
            return
        t = time.time() - self._t0
        fade = min(1.0, t / 0.18)                               # плавное появление (если у сцены нет своего)
        busy = self._scene.busy(t) if hasattr(self._scene, "busy") else (45 if self._scene.has_pulse else None)
        if fade < 1.0 or busy or getattr(self, "_prev_img", None) is not None:
            self._blit(self._frame(t, fade), *self._pos)
            self._job = self.root.after(busy or 30, self._tick)

    def _stop_anim(self):
        for job in (self._job, self._hide_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
        self._job = self._hide_job = None

    # ---------- спрятать на миг (снимок экрана для скана) и вернуть без повторной анимации ----------
    def peek_hide(self):
        if not self.visible:
            return False
        self._stop_anim()
        user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False
        self._peek = True
        return True

    def peek_show(self):
        if not getattr(self, "_peek", False) or not self._scene:
            return False
        self._peek = False
        self._prev_img = None
        # продолжаем с того же места: появление уже было — сразу готовая картинка (пульс идёт дальше)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.visible = True
        self._tick()
        return True

    # ---------- интерфейс как у overlay.Overlay ----------
    def hide(self):
        self._stop_anim()
        user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False
        self._scene = None
        self._prev_img = None
        self._peek = False

    def show_results(self, region, results, summary, seconds, cfg=None):
        cfg = cfg or {}
        style = render.style_from_cfg(cfg)
        k = max(1.0, style["scale"])
        M, TOP = int(40 * k), int(50 * k)   # запас по краям для свечения и ценников «под предметом»
        x, y, w, h = region
        style["region_h"], style["region_w"] = h, w
        BOT = M + (int(34 * k) if summary else 0)   # снизу ещё место под плашку сводки
        W, H = w + 2 * M, h + BOT + TOP
        scene = render.build_scene(W, H, (M, TOP), results, summary, style)
        clip = (TOP, TOP + h) if cfg.get("_scroll_clip") else None   # Экспедиция: ценники едут со списком
        self._start(scene, x - M, y - TOP, seconds, clip)

    def message(self, region, text, color="#FFFFFF", seconds=4):
        x, y = (region[0], region[1]) if region else (40, 80)
        W, H = 900, 90
        scene = render.build_message(W, H, (0, 50), text, color)
        self._start(scene, x, y - 50, seconds)
