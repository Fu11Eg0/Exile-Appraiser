"""Состояние программы для главной страницы панели и иконки в трее.

Уровни: ok — всё хорошо, warn — работает, но есть нюанс, bad — не работает, off — выключено / неизвестно.
"""
import ctypes
import sys
import threading
import time

from i18n import tr

_stack_ok = None          # None — ещё проверяется


def game_running():
    """Запущена ли Path of Exile 2. None — не удалось проверить (не Windows)."""
    if sys.platform != "win32":
        return None
    try:
        u = ctypes.windll.user32
        if u.FindWindowW("POEWindowClass", None):
            return True
        # Окно игры называется ровно «Path of Exile 2»; вкладка браузера с вики — нет
        found = []
        buf = ctypes.create_unicode_buffer(256)

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def cb(hwnd, _):
            if u.IsWindowVisible(hwnd) and u.GetWindowTextW(hwnd, buf, 256) and buf.value.strip() in ("Path of Exile 2", "Path of Exile"):
                found.append(hwnd)
                return False
            return True
        u.EnumWindows(cb, None)
        return bool(found)
    except Exception:
        return None


_front = (0.0, True)


def game_front():
    """Окно Path of Exile 2 сейчас активно (на переднем плане)? Пока игра свёрнута или ты в другой
    программе, программа не снимает экран и ничего не распознаёт. Не Windows / не удалось проверить — True."""
    global _front
    now = time.time()
    if now - _front[0] < 0.4:                      # дёшево, но всё равно не чаще пары раз в секунду
        return _front[1]
    ok = True
    if sys.platform == "win32":
        try:
            u = ctypes.windll.user32
            h = u.GetForegroundWindow()
            if h:
                buf = ctypes.create_unicode_buffer(256)
                u.GetClassNameW(h, buf, 256)
                cls = buf.value
                u.GetWindowTextW(h, buf, 256)
                ok = cls == "POEWindowClass" or buf.value.strip() in ("Path of Exile 2", "Path of Exile")
            else:
                ok = False                         # переключение окон / рабочий стол
        except Exception:
            ok = True
    _front = (now, ok)
    return ok


def check_stacks_async():
    def work():
        global _stack_ok
        try:
            import stack
            _stack_ok = stack.available()
        except Exception:
            _stack_ok = False
    threading.Thread(target=work, daemon=True).start()


def prices_stale(app) -> bool:
    db = app.db
    if not db or not db.timestamp:
        return True
    limit = max(30, int(app.cfg.get("refresh_minutes", 10)) * 3) * 60
    return (not getattr(db, "fresh", True)) or time.time() - db.timestamp > limit


def _ago(ts):
    m = int((time.time() - ts) // 60)
    if m < 1:
        return tr("только что")
    if m < 60:
        return tr("{m} мин назад").format(m=m)
    return tr("{h} ч назад").format(h=m // 60)


def compute(app):
    """Список (ключ, название, уровень, текст) для главной страницы."""
    cfg, db = app.cfg, app.db
    rows = []

    g = game_running()
    if g is None:
        rows.append(("game", tr("Игра"), "off", tr("не удалось проверить")))
    else:
        rows.append(("game", tr("Игра"), "ok" if g else "off", tr("запущена") if g else tr("не запущена")))

    if db and db.timestamp:
        t = time.strftime("%H:%M", time.localtime(db.timestamp))
        if prices_stale(app):
            rows.append(("prices", tr("Цены"), "warn",
                         tr("устарели: от {t} ({ago}), poe.ninja не отвечает").format(t=t, ago=_ago(db.timestamp))))
        else:
            rows.append(("prices", tr("Цены"), "ok", tr("свежие: обновлены в {t} ({ago}) • {n} предметов").format(
                t=t, ago=_ago(db.timestamp), n=len(db.entries))))
    elif getattr(app, "price_error", None):
        rows.append(("prices", tr("Цены"), "bad", tr("не загрузились: {e}").format(e=str(app.price_error)[:80])))
    else:
        rows.append(("prices", tr("Цены"), "off", tr("загружаются…")))

    if cfg.get("region"):
        rows.append(("window", tr("Окно ритуала"), "ok", tr("найдено, область сохранена")))
    elif cfg.get("auto_find_window", True):
        rows.append(("window", tr("Окно ритуала"), "warn", tr("найдётся само при первом скане")))
    else:
        rows.append(("window", tr("Окно ритуала"), "bad", tr("не выбрано — нажми «Выбрать область вручную»")))

    if not cfg.get("read_stacks", True):
        rows.append(("stacks", tr("Стопки"), "off", tr("выключено во вкладке «Ритуал»")))
    elif _stack_ok is None:
        rows.append(("stacks", tr("Стопки"), "off", tr("проверяется…")))
    elif _stack_ok:
        rows.append(("stacks", tr("Стопки"), "ok", tr("число в стопке распознаётся")))
    else:
        rows.append(("stacks", tr("Стопки"), "warn", tr("распознавание недоступно на этой Windows — цена за штуку")))

    upd = getattr(app, "update_info", None)
    if upd:
        rows.append(("update", tr("Версия"), "gold", tr("доступна {v} — вкладка «Сервис»").format(v=upd["version"])))
    elif not cfg.get("update_repo"):
        rows.append(("update", tr("Версия"), "off", tr("{v} • обновления не настроены").format(v=app.version)))
    else:
        rows.append(("update", tr("Версия"), "ok", tr("{v} — последняя").format(v=app.version)
                     if getattr(app, "update_checked", False) else app.version))
    return rows


def tray_state(app):
    """grey — игра не запущена, yellow — цены устарели или не загрузились, normal — всё работает."""
    if game_running() is False:
        return "grey", tr("игра не запущена")
    loading = app.db is None and not getattr(app, "price_error", None)
    if not loading and prices_stale(app):
        return "yellow", tr("цены устарели")
    return "normal", tr("всё работает")
