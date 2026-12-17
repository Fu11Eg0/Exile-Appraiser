"""Горячие клавиши без перехвата клавиатуры.

Программа раз в 25 мс спрашивает у Windows (GetAsyncKeyState), зажаты ли нужные клавиши.
Это не хук и не кейлоггер: нажатия не перехватываются и спокойно доходят до игры,
не нужны права администратора и сторонние библиотеки.
"""
import ctypes
import sys

VK_SHIFT, VK_CTRL, VK_ALT = 0x10, 0x11, 0x12
MOD_VK = {"ctrl": VK_CTRL, "alt": VK_ALT, "shift": VK_SHIFT}
# Клавиши, которые не могут быть основной клавишей комбинации
SKIP = {0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C,
        0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x15, 0x19, 0xE5}

if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _user32.GetAsyncKeyState.restype = ctypes.c_short

    def _down(vk: int) -> bool:
        return bool(_user32.GetAsyncKeyState(vk) & 0x8000)

    def key_name(vk: int) -> str:
        sc = _user32.MapVirtualKeyW(vk, 4)  # MAPVK_VK_TO_VSC_EX
        lparam = ((sc & 0xFF) << 16) | ((1 << 24) if sc & 0xFF00 else 0)
        buf = ctypes.create_unicode_buffer(32)
        if _user32.GetKeyNameTextW(lparam, buf, 32) > 0:
            return buf.value
        return f"VK {vk:#x}"
else:  # чтобы модуль импортировался не на Windows (для тестов)
    def _down(vk: int) -> bool:
        return False

    def key_name(vk: int) -> str:
        return f"VK {vk:#x}"


def current_mods() -> list[str]:
    return sorted(m for m, vk in MOD_VK.items() if _down(vk))


class HotkeyPoller:
    def __init__(self, get_bindings, on_action, on_captured):
        """get_bindings() -> {action: {"mods": [...], "vk": int}}
        on_action(action) — сработала комбинация
        on_captured(binding | None) — записана новая комбинация (None = отмена через Esc)"""
        self.get_bindings = get_bindings
        self.on_action = on_action
        self.on_captured = on_captured
        self.capturing = False
        self._prev: dict[int, bool] = {}

    def _rising(self, vk: int) -> bool:
        now = _down(vk)
        was = self._prev.get(vk, False)
        self._prev[vk] = now
        return now and not was

    def start_capture(self):
        # Запоминаем текущее состояние всех клавиш, чтобы не поймать уже зажатую
        self._prev = {vk: _down(vk) for vk in range(0x08, 0xFF)}
        self.capturing = True

    def poll(self):
        if self.capturing:
            for vk in range(0x08, 0xFF):
                if vk in SKIP:
                    continue
                if self._rising(vk):
                    mods = current_mods()
                    self.capturing = False
                    if vk == 0x1B and not mods:
                        self.on_captured(None)
                    else:
                        self.on_captured({"mods": mods, "vk": vk, "name": key_name(vk)})
                    return
            return
        bindings = {a: b for a, b in self.get_bindings().items() if b and "vk" in b}
        rising = {vk for vk in {b["vk"] for b in bindings.values()} if self._rising(vk)}
        if not rising:
            return
        mods = current_mods()
        for action, b in bindings.items():
            if b["vk"] in rising and mods == sorted(b["mods"]):
                self.on_action(action)
