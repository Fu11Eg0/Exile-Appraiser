"""Журнал игры (logs/Client.txt) — игра сама пишет туда, в какую зону ты зашёл и системные сообщения.
Программа только читает его (ничего не меняет и никуда не отправляет):
  • зона: в городе и убежище ритуала не бывает — окно ритуала там не ищем, меньше нагрузка;
  • язык клиента: системные сообщения игра пишет на языке клиента — по ним «Авто» узнаёт язык.
Идея — из Exiled Exchange 2 (MIT, github.com/Kvan7/Exiled-Exchange-2)."""
import ctypes
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("poe2pricer")

ZONE_RE = re.compile(r'Generating level (\d+) area "([^"]+)" with seed')
SYS_RE = re.compile(r"\[[A-Z]+ Client \d+\] : (.+)$")     # системное сообщение (у чата нет « : » сразу после «]»)
TOWN_RE = re.compile(r"hideout|town", re.I)

KNOWN = [
    Path(r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt"),
    Path(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt"),
    Path(r"C:\Program Files\Grinding Gear Games\Path of Exile 2\logs\Client.txt"),
]

# слова системных сообщений латиницей — чтобы отличить немецкий/французский/испанский/португальский
WORDS = {
    "en": {"you", "have", "entered", "is", "now", "level", "has", "been", "slain", "the", "mode"},
    "de": {"ihr", "habt", "betreten", "ist", "jetzt", "stufe", "wurde", "getötet", "der", "die", "das", "modus"},
    "fr": {"vous", "êtes", "etes", "avez", "entré", "entre", "dans", "vient", "passer", "niveau", "été", "tué", "mode"},
    "es": {"has", "entrado", "en", "es", "ahora", "nivel", "sido", "asesinado", "el", "modo"},
    "pt": {"você", "voce", "entrou", "em", "chegou", "ao", "nível", "nivel", "foi", "morto", "modo"},
}

_state = {"path": None, "zone": None, "level": None, "zone_at": 0.0, "lang": None, "votes": []}
_lock = threading.Lock()
_started = False


def script_lang(text):
    """Язык строки по письменности (или по словам, если латиница)."""
    if re.search(r"[а-яё]", text, re.I):
        return "ru"
    if re.search(r"[\uac00-\ud7a3]", text):
        return "ko"
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    if re.search(r"[\u0e00-\u0e7f]", text):
        return "th"
    words = set(re.findall(r"[^\W\d_]+", text.lower()))
    if not words:
        return None
    best = max(WORDS, key=lambda k: len(words & WORDS[k]))
    return best if len(words & WORDS[best]) >= 2 else None


def _game_exe_dir():
    if sys.platform != "win32":
        return None
    try:
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        h = u.FindWindowW("POEWindowClass", None)
        if not h:
            return None
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        ph = k.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not ph:
            return None
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_ulong(1024)
            if k.QueryFullProcessImageNameW(ph, 0, buf, ctypes.byref(n)):
                return Path(buf.value).parent
        finally:
            k.CloseHandle(ph)
    except Exception:
        return None
    return None


def find_log():
    d = _game_exe_dir()
    if d and (d / "logs" / "Client.txt").exists():
        return d / "logs" / "Client.txt"
    for p in KNOWN:
        if p.exists():
            return p
    return None


def _feed(line):
    m = ZONE_RE.search(line)
    if m:
        with _lock:
            _state.update(level=int(m.group(1)), zone=m.group(2), zone_at=time.time())
        return
    m = SYS_RE.search(line)
    if m:
        code = script_lang(m.group(1))
        if code:
            with _lock:
                v = _state["votes"]
                v.append(code)
                del v[:-15]
                top = max(set(v), key=v.count)
                if v.count(top) >= 3 and v.count(top) * 2 > len(v):
                    _state["lang"] = top


def _read_tail(p, nbytes):
    with open(p, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - nbytes))
        data = f.read()
    return data.decode("utf-8", "replace"), size


def _scan_tail(p):
    text, size = _read_tail(p, 512 * 1024)
    for line in text.splitlines()[1:]:
        _feed(line)
    return size


def detect_lang():
    """Язык клиента по последним системным сообщениям журнала (None — не понять)."""
    with _lock:
        if _state["lang"]:
            return _state["lang"]
    p = _state["path"] or find_log()
    if not p:
        return None
    try:
        _state["path"] = p
        _scan_tail(p)
    except Exception:
        return None
    with _lock:
        return _state["lang"]


def zone():
    with _lock:
        return _state["zone"], _state["level"]


def in_town():
    """Последняя загруженная зона — город или убежище (там ритуала не бывает). Журнала нет — False."""
    with _lock:
        z = _state["zone"]
    return bool(z and TOWN_RE.search(z))


def _loop(on_lang):
    pos, last_lang = None, None
    while True:
        try:
            p = _state["path"] or find_log()
            if not p:
                time.sleep(15)
                continue
            if p != _state["path"] or pos is None:
                _state["path"] = p
                pos = _scan_tail(p)
                log.info("Журнал игры: %s (зона %s)", p, _state["zone"])
            size = p.stat().st_size
            if size < pos:                               # игра начала журнал заново
                pos = 0
            if size > pos:
                with open(p, "rb") as f:
                    f.seek(pos)
                    data = f.read(size - pos)
                cut = data.rfind(b"\n") + 1               # недописанную строку дочитаем в следующий раз
                if cut:
                    for line in data[:cut].decode("utf-8", "replace").splitlines():
                        _feed(line)
                    pos += cut
            lang = _state["lang"]
            if lang and lang != last_lang:
                last_lang = lang
                if on_lang:
                    on_lang(lang)
        except Exception as e:
            log.debug("Журнал игры: %s", e)
            pos = None
            time.sleep(5)
        time.sleep(1.0)


def start(on_lang=None):
    """Фоновое чтение журнала. on_lang(code) — когда язык клиента стал известен или сменился."""
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, args=(on_lang,), daemon=True, name="gamelog").start()
