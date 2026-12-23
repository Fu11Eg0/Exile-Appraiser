"""Отчёт об ошибке одной кнопкой: собирает всё нужное для разбора в один zip на рабочем столе.

Что попадает в архив (и ничего больше):
  • app.log — журнал текущего запуска;
  • config.json — настройки программы (горячие клавиши, пороги, область окна);
  • system.txt — версия программы и Windows, разрешение и масштаб экрана, язык;
  • last_scan.png / last_scan.txt — снимок окна ритуала с последнего скана и что на нём нашлось;
  • последний набор из папки debug (если нажимали клавишу отладки);
  • selftest_report.txt — если запускали самопроверку.
Имя пользователя Windows и пути к папкам заменяются на «~», чтобы в отчёте не было личного.
"""
import json
import logging
import os
import platform
import re
import sys
import time
import zipfile
from pathlib import Path

log = logging.getLogger("report")
MAX_LOG = 2 * 1024 * 1024          # из журнала берём последние 2 МБ


def _scrub(text):
    """Убирает из текста домашнюю папку и имя пользователя Windows."""
    home = str(Path.home())
    user = os.environ.get("USERNAME") or os.environ.get("USER") or Path.home().name
    for variant in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        if variant and len(variant) > 3:
            text = text.replace(variant, "~")
    # имя пользователя — только внутри путей (C:\\Users\\имя, /home/имя), чтобы не портить обычные слова
    text = re.sub(r"(?i)([\\/](?:Users|home)[\\/]+)[^\\/\s\"']+", r"\1<user>", text)
    if user and len(user) >= 3:
        text = re.sub(r"(?i)(?<![\w])" + re.escape(user) + r"(?![\w])", "<user>", text) if len(user) >= 5 else text
    return text


def _screens():
    out = []
    try:
        import mss
        with mss.mss() as s:
            for i, m in enumerate(s.monitors[1:], 1):
                out.append(f"монитор {i}: {m['width']}x{m['height']} (позиция {m['left']},{m['top']})")
    except Exception as e:
        out.append(f"мониторы: не удалось узнать ({e})")
    if sys.platform == "win32":
        try:
            import ctypes
            dpi = ctypes.windll.user32.GetDpiForSystem()
            out.append(f"масштаб Windows: {round(dpi / 96 * 100)}%")
        except Exception:
            pass
    return out


def _system_info(app):
    import status
    cfg = app.cfg
    lines = [
        f"Exile Appraiser {getattr(app, 'version', '?')}",
        f"время отчёта: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Windows: {platform.platform()}",
        f"Python: {platform.python_version()} ({'exe' if getattr(sys, 'frozen', False) else 'исходники'})",
        *_screens(),
        f"игра запущена: {status.game_running()}",
        f"язык программы: {cfg.get('language')}",
        f"тема: {cfg.get('ui_theme')}  палитра: {cfg.get('palette')}",
        f"режим автоскана: {cfg.get('auto_mode')}  точность: {cfg.get('match_threshold')}",
        f"область окна: {cfg.get('region')}  клетка: {cfg.get('cell_px')}",
        f"цены в захвате экрана: {cfg.get('show_on_capture')}  стопки: {cfg.get('read_stacks')}",
    ]
    db = getattr(app, "db", None)
    if db:
        lines.append(f"лига: {db.league}  предметов с ценой: {len(db.entries)}  "
                     f"цены от {time.strftime('%H:%M', time.localtime(db.timestamp)) if db.timestamp else '?'}")
    err = getattr(app, "price_error", None)
    if err:
        lines.append(f"ошибка цен: {err}")
    return "\n".join(lines)


def make_report(app, out_dir=None):
    """Собирает архив и возвращает путь к нему."""
    import cv2
    from paths import DATA_DIR
    out_dir = Path(out_dir) if out_dir else _desktop()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"ExileAppraiser_report_{time.strftime('%Y%m%d_%H%M%S')}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("system.txt", _scrub(_system_info(app)))
        logf = DATA_DIR / "app.log"
        if logf.exists():
            data = logf.read_bytes()[-MAX_LOG:]
            z.writestr("app.log", _scrub(data.decode("utf-8", "replace")))
        cfgf = DATA_DIR / "config.json"
        if cfgf.exists():
            try:
                z.writestr("config.json", _scrub(json.dumps(json.loads(cfgf.read_text("utf-8")),
                                                            ensure_ascii=False, indent=2)))
            except Exception:
                pass
        snap = getattr(app, "last_snapshot", None)
        if snap and snap.get("frame") is not None:
            ok, png = cv2.imencode(".png", snap["frame"])
            if ok:
                z.writestr("last_scan.png", png.tobytes())
            rows = [f"скан в {time.strftime('%H:%M:%S', time.localtime(snap.get('t', 0)))}"]
            for r in snap.get("results") or []:
                h = r.get("hit") or r
                name = (h.get("entry") or {}).get("name") or r.get("name", "?")
                rows.append(f"{name}  сходство {h.get('score', 0):.2f}  x={h.get('x')} y={h.get('y')} "
                            f"{h.get('w')}x{h.get('h')}  {r.get('text', '')}")
            z.writestr("last_scan.txt", _scrub("\n".join(rows)))
        dbg = DATA_DIR / "debug"
        if dbg.is_dir():
            files = sorted(dbg.glob("*_*"), key=lambda f: f.stat().st_mtime)
            if files:
                stamp = "_".join(files[-1].name.split("_")[:2])
                for f in dbg.glob(stamp + "_*"):
                    if f.suffix == ".txt":
                        z.writestr("debug/" + f.name, _scrub(f.read_text("utf-8", "replace")))
                    else:
                        z.write(f, "debug/" + f.name)
            rec = dbg / "recent"                 # последние сканы окна ритуала (только это окно)
            if rec.is_dir():
                for f in sorted(rec.glob("*"))[-16:]:
                    if f.suffix == ".txt":
                        z.writestr("recent/" + f.name, _scrub(f.read_text("utf-8", "replace")))
                    elif f.suffix == ".jpg":
                        z.write(f, "recent/" + f.name)
        st = DATA_DIR / "selftest_report.txt"
        if st.exists():
            z.writestr("selftest_report.txt", _scrub(st.read_text("utf-8", "replace")))
    log.info("Отчёт об ошибке сохранён: %s", path.name)
    return path


def _desktop():
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    d = Path.home() / "Desktop"
    return d if d.exists() else Path.home()


def issue_url(repo, version):
    """Страница «новая проблема» на GitHub с заготовкой текста."""
    from urllib.parse import quote
    body = ("Что случилось:\n\n\nЧто ожидал:\n\n\n"
            f"Версия: {version}\n\n"
            "Прикрепи сюда архив ExileAppraiser_report_….zip с рабочего стола (перетащи его в это поле).")
    return f"https://github.com/{repo}/issues/new?title={quote('Ошибка: ')}&body={quote(body)}"
