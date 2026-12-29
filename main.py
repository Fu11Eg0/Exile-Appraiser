"""Exile Appraiser — price overlay for Path of Exile 2.

Запуск с ярлыка открывает панель со всеми настройками; крестик прячет её в трей.
Клавиши по умолчанию (меняются в панели, вкладка «Клавиши»):
F6        — показать цены (повторное нажатие — спрятать)
F7        — открыть панель
Esc       — спрятать цены
Выбор области, обновление цен, выход и отладка — без клавиш по умолчанию (кнопки в панели,
клавишу можно назначить на странице «Клавиши»).
Alt + End — выйти
"""
import copy
import ctypes
import os
import json
import logging
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from paths import DATA_DIR, FROZEN, RES_DIR
from i18n import tr
from status import game_front

APP_DIR = DATA_DIR                      # настройки, кэш, лог, отладка
CONFIG_FILE = DATA_DIR / "config.json"
CACHE_DIR = DATA_DIR / "cache"


def hk(mods, vk, name):
    return {"mods": mods, "vk": vk, "name": name}


# vk — виртуальный код клавиши Windows (физическая кнопка, на русской раскладке ] — это «ъ»)
# Без Alt: на Alt у игры и у других программ много своего (Awakened/Exiled Exchange — Alt + D, Ctrl + D),
# и комбинации срабатывали случайно. F6/F7 игра не использует. Редкие действия — без клавиш (кнопки в панели).
DEFAULT_HOTKEYS = {
    "scan":     hk([], 0x75, "F6"),
    "select":   None,
    "hide":     hk([], 0x1B, "Esc"),
    "refresh":  None,
    "settings": hk([], 0x76, "F7"),
    "quit":     None,
    "debug":    None,
    "copy":     None,            # точная проверка через Ctrl+C (по желанию; по умолчанию не назначена)
    "stash":    hk([], 0x78, "F9"),   # меню поиска табличек в тайнике (F8 у игры — скриншот)
}
# Старые клавиши по умолчанию (до 1.5.1): кто их не менял — переезжает на новые
OLD_DEFAULT_HOTKEYS = {
    "scan":     hk(["alt"], 0xDD, "]"),
    "select":   hk(["alt"], 0xDB, "["),
    "refresh":  hk(["alt"], 0xDC, "\\"),
    "settings": hk(["alt"], 0xBE, "."),
    "quit":     hk(["alt"], 0x23, "End"),
    "debug":    hk(["alt"], 0x44, "D"),
}

DEFAULT_CONFIG = {
    "league": "auto",
    "region": None,
    "cell_px": None,
    "match_threshold": 0.80,
    "overlay_seconds": 20,
    "refresh_minutes": 10,       # цены подтягиваются при запуске и потом каждые N минут
    # off — только по нажатию; after_hotkey — после нажатия следить за рероллами,
    # пока окно открыто; always — само показывать цены, когда окно ритуала открыто
    "auto_mode": "after_hotkey",
    "auto_interval": 0.25,
    "hotkeys": DEFAULT_HOTKEYS,
    # Цвета: золото от jackpot_div дивайнов, зелёный от good_chaos, голубой от mid_chaos,
    # всё что дешевле mid_chaos — красный
    "tiers": {"jackpot_div": 2.0, "good_chaos": 5, "mid_chaos": 1, "mythic_div": 50.0},
    "price_currency": "chaos",   # в чём писать цены: chaos / exalted / divine
    "read_stacks": True,         # читать число в стопке и умножать цену
    "expedition": True,          # прайсчек Экспедиции: окно рецептов Runeshape Combinations
    "rumours": True,
    "exp_keep_div": 1.0,         # Экспедиция: награда рецепта от стольких div — джекпот со звуком (Fubgun: «оставить»)
    "tablets": True,
    "tablet_farm": True,         # Irradiated: пометка «для фарма табличек» (Waystones 30%+ и Effectiveness 10%+)
    "tablet_farm_exp": True,     # Irradiated: пометка «для Экспедиции» (Fubgun: +мод карты и эффект/редкость/рарки)
    "waystones": True,           # режим «Карты»: цена и оценка вейстоуна при наведении
    "waystone_exp": True,        # пометка «для экспедиции» на картах (8 модов, эффективность монстров)
    "waystone_danger": True,     # пометка «⚠ опасно»: монстры наносят доп. урон стихией / хаосом
    "hover_price": True,         # окно ритуала: навёл на предмет без цены — цена по названию из тултипа             # таблички: оценка по тултипу при наведении (тайник, инвентарь)             # Экспедиция: оценка слухов острова в окне Uncharted Waters (логбук)
    "colors": {"jackpot": "#FFC832", "good": "#35E07A", "mid": "#8AB4F8", "trash": "#FF5050"},
    "label_font_size": 0,        # 0 — подбирается по размеру клетки
    "label_position": "inside",  # inside — внизу предмета, below — под предметом
    "show_summary": True,
    "defer_hint": True,
    "scan_status": True,          # плашка «Считаю цены…» под окном, пока идёт первый скан
    "nav_more": False,
    "hide_trash": False,
    # оверлей
    "palette": "ritual",
    "ui_theme": "dark",
    "overlay_glow": True,
    "jackpot_pulse": True,
    "label_alpha": 0.82,
    "show_trend": True,          # ▲▼ — цена за неделю выросла/упала больше чем на 15%
    "show_confidence": True,     # ? — мало лотов на рынке, цена может быть неточной
    "show_on_capture": False,    # True — оверлей виден в OBS / на записи
    "overlay_scale": 1.0,        # размер оверлея: 0.7–1.6
    "compact_mode": False,       # только рамка и короткая цена
    "custom_palettes": {},       # свои и загруженные палитры: {имя: цвета}
    # звук джекпота
    "sound_enabled": True,
    "sound_file": "",            # пусто — стандартный мягкий колокольчик
    "sound_volume": 0.6,
    "auto_find_window": True,    # искать окно ритуала на экране автоматически
    "ritual": True,              # режим «Ритуал»: цены на награды ритуала
    "mark_unknown": False,       # серая рамка «наведи ?» на вещи, которую не узнали (обычные базы тоже попадут)
    "update_repo": "",           # владелец/репозиторий на GitHub, откуда брать обновления
    "auto_check_updates": True,
    "guide_done": False,         # гайд для новичков уже показан
    "language": "auto",          # auto (по языку Windows) / ru / en
    "game_lang": "auto",         # язык клиента игры (подсказки): auto (журнал и настройки игры) / код языка
    "bosses": True,              # фрагмент / ключ / линейный гем под курсором → что падает с босса и почём
    "danger_off": [],            # опасные моды карт, которые игрок не считает опасными (ключи waystones.DANGER_KEYS)
    "exchange_types": ["Ritual", "Currency", "Essences", "SoulCores", "Runes",
                       "Abyss", "Fragments", "UncutGems", "Idols", "Breach",
                       "Delirium", "Expedition", "LineageSupportGems", "Verisium", "Forgemarks"],
    "unique_types": ["UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks",
                     "UniqueCharms", "UniqueJewels", "UniqueSanctumRelics", "UniqueTablets"],
}

_handlers = [logging.FileHandler(APP_DIR / "app.log", mode="w", encoding="utf-8")]
if sys.stderr:  # при запуске без консоли (ярлык / pythonw) пишем только в app.log
    _handlers.append(logging.StreamHandler())
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S",
                    handlers=_handlers)
log = logging.getLogger("app")


NEW_EXCHANGE_TYPES = ["Verisium", "Forgemarks"]   # появились позже: включаем у всех один раз


def load_config() -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            user = json.loads(CONFIG_FILE.read_text("utf-8"))
            user.pop("tiers_ex", None)  # старый формат
            if user.get("refresh_minutes") == 60:  # старое значение по умолчанию
                user["refresh_minutes"] = 10
            if user.get("auto_interval") == 0.35:
                user["auto_interval"] = 0.25
            hot = copy.deepcopy(DEFAULT_HOTKEYS)
            saved = user.pop("hotkeys", {})
            if saved.get("settings") == {"mods": ["alt"], "vk": 0x4F, "name": "O"}:
                saved.pop("settings")  # старое значение по умолчанию -> новое Alt + .
            moved = False
            for action, b in saved.items():
                old = OLD_DEFAULT_HOTKEYS.get(action)
                if old and b and b.get("vk") == old["vk"] and sorted(b.get("mods", [])) == old["mods"]:
                    moved = True                    # не менял — берём новую клавишу по умолчанию
                    continue
                if action in hot and (b is None or "vk" in b):  # старый формат (sc) — сбрасываем
                    hot[action] = b
            if moved:
                user["_keys_moved"] = True
            # новые разделы poe.ninja (сплавы экспедиции — «Verisium») добавляем один раз и тем, у кого старый список
            seen = set(user.get("_types_seen", []))
            if "exchange_types" in user:
                user["exchange_types"] += [t for t in NEW_EXCHANGE_TYPES
                                           if t not in seen and t not in user["exchange_types"]]
            user["_types_seen"] = sorted(seen | set(NEW_EXCHANGE_TYPES))
            colors = {**cfg["colors"], **user.pop("colors", {})}
            if {k: v.upper() for k, v in colors.items()} == {"jackpot": "#FFD166", "good": "#E0B04F",
                                                             "mid": "#B5B5B5", "trash": "#6E6E6E"}:
                colors.update(jackpot="#FFE27A", good="#D08A2A")   # старая «золотая» палитра сливалась
            cfg.update(user)
            cfg["hotkeys"] = hot
            cfg["colors"] = colors
        except Exception as e:
            log.error("config.json повреждён (%s) — беру настройки по умолчанию", e)
    if not cfg.get("update_repo"):  # репозиторий автора, зашитый в релиз (update_repo.txt)
        try:
            cfg["update_repo"] = (RES_DIR / "update_repo.txt").read_text("utf-8").strip()
        except OSError:
            pass
    if not cfg.get("update_repo"):  # на всякий случай — официальный проект автора
        cfg["update_repo"] = "Fu11Eg0/Exile-Appraiser"
    if cfg.get("update_repo", "").lower() in ("fu11eg0/poe2-ritual-pricer", "fu11eg0/exile-appraiser"):   # переименован (1.8.0)
        cfg["update_repo"] = "Fu11Eg0/Exile-Appraiser"
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    return cfg


IPC_PORT = 47219


def already_running() -> bool:
    """Если программа уже запущена — просим её показать панель и выходим."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", IPC_PORT), timeout=0.5) as sock:
            sock.sendall(b"show")
            return sock.recv(16) == b"ritual-ok"  # ответила именно наша программа

    except OSError:
        return False



def _in_town():
    try:
        import gamelog
        return gamelog.in_town()
    except Exception:
        return False

class App:
    def __init__(self):
        if sys.platform == "win32":
            try:  # реальные пиксели, иначе при масштабе 125–150% всё съедет
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        from overlay import Overlay
        import theme
        if sys.platform == "win32":  # своя иконка на панели задач, а не иконка Python
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ExileAppraiser")
            except Exception:
                pass
        self.app_dir, self.cache_dir = APP_DIR, CACHE_DIR
        from updater import local_version
        self.version = local_version()
        try:  # файл иконки для ярлыков — пересоздаём, если рисунок обновился
            from tray import save_ico
            ico, src = APP_DIR / "icon.ico", RES_DIR / "VERSION"
            if not ico.exists() or (src.exists() and ico.stat().st_mtime < src.stat().st_mtime):
                save_ico(ico)
        except Exception:
            pass
        self.cfg = load_config()
        import i18n
        i18n.set_language(self.cfg.get("language", "auto"))   # до импорта окон с подписями
        try:
            import gamelang
            gamelang.set_lang(self.cfg.get("game_lang", "auto"))   # язык подсказок игры (для чтения текста)
        except Exception:
            log.exception("Язык клиента игры")
        try:
            import gamelog

            def _log_lang(code):                   # журнал игры узнал язык клиента — для «Авто»
                import gamelang
                if self.cfg.get("game_lang", "auto") == "auto" and code != gamelang.current():
                    gamelang.set_lang("auto", hint=code)
            gamelog.start(_log_lang)
        except Exception:
            log.exception("Журнал игры")
        self.root = tk.Tk()
        self.root.withdraw()
        theme.set_theme(self.cfg.get("ui_theme", "dark"))
        theme.apply(self.root)
        self.overlay = None
        if sys.platform == "win32":
            try:
                from overlay_layered import LayeredOverlay
                self.overlay = LayeredOverlay(self.root, self.cfg.get("show_on_capture", False))
            except Exception as e:
                log.warning("Красивый оверлей недоступен (%s) — простой режим", e)
        if self.overlay is None:
            self.overlay = Overlay(self.root)
            self.overlay.set_show_on_capture(self.cfg.get("show_on_capture", False))
        self._sound_path = None
        self._last_jackpots = set()
        self.q: queue.Queue = queue.Queue()
        self.scan_lock = threading.Lock()
        self.db = self.matcher = None
        self.price_error = None
        self.update_info, self.update_checked = None, False
        self.last_snapshot = None    # последний скан для главной страницы панели
        self._last_show_args = None  # с чем показан оверлей сейчас (чтобы вернуть после скана)
        self._peeked = False
        self._window_seen = self._user_hidden = False   # режим «Всегда»: окно уже сканировали / спрятано вручную
        self.capture_target = None   # окно настроек, ждущее новую комбинацию
        self.settings_win = None
        self._last_fire: dict[str, float] = {}

        # Состояние автоскана
        self.watching = False        # режим after_hotkey: следим после нажатия
        self.shown_hits = []         # что сейчас нарисовано
        self.last_frame = None       # кадр, по которому был последний скан
        self.need_baseline = False
        self.empty_streak = 0

        log.info("Оверлей: %s", "не попадает на запись и скриншоты" if self.overlay.capture_safe
                 else ("виден на записи (включено «Показывать оверлей на записи и в стриме») — перед сканом прячется на миг"
                       if self.cfg.get("show_on_capture") else
                       "Windows не умеет прятать его от записи — перед сканом прячется на миг"))
        if sys.platform == "win32":                 # автозапуск под старым именем программы → под новым
            import dashboard as _dash
            threading.Thread(target=_dash.migrate_autostart, args=(self.app_dir,), daemon=True).start()
        from tray import Tray
        from dashboard import Dashboard
        self.dashboard = Dashboard(self)
        self.tray = Tray(self)
        self.tray.start()
        self._start_ipc()
        if "--tray" not in sys.argv:  # запуск с ярлыка — сразу показываем панель
            self.root.after(100, self.dashboard.show)
            if not self.cfg.get("guide_done"):
                self.root.after(700, self.open_guide)
        if self.cfg.get("auto_check_updates") and self.cfg.get("update_repo"):
            self.root.after(5000, self.check_updates)
            threading.Thread(target=self._update_loop, daemon=True).start()
        threading.Thread(target=self._init_prices, daemon=True).start()
        threading.Thread(target=self._price_loop, daemon=True).start()
        threading.Thread(target=self._watch_loop, daemon=True).start()
        threading.Thread(target=self._exp_loop, daemon=True).start()
        threading.Thread(target=self._exp_track, daemon=True).start()
        threading.Thread(target=self._tab_loop, daemon=True).start()
        threading.Thread(target=self._hover_loop, daemon=True).start()
        self._hook_keys()
        import status
        status.check_stacks_async()
        self.root.after(50, self._poll)
        self.root.after(1500, self._status_tick)
        threading.Thread(target=self._daily_market_loop, daemon=True).start()   # цены табличек и карт с GitHub

    def _status_tick(self):
        """Раз в 5 секунд: цвет иконки в трее и индикаторы на главной странице панели."""
        import status
        try:
            self.tray.set_state(*status.tray_state(self))
            if self.root.winfo_viewable():
                self.dashboard.refresh_indicators()
        except Exception:
            log.exception("Ошибка обновления состояния")
        self.root.after(5000, self._status_tick)

    def _start_ipc(self):
        import socket

        def serve():
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                srv.bind(("127.0.0.1", IPC_PORT))
            except OSError:
                return
            srv.listen(2)
            while True:
                conn, _ = srv.accept()
                with conn:
                    if conn.recv(16) == b"show":
                        conn.sendall(b"ritual-ok")
                        self.q.put(("settings",))

        threading.Thread(target=serve, daemon=True).start()

    # ---------- обновления ----------
    def check_updates(self, manual=False):
        def work():
            import updater
            try:
                info = updater.check(self.cfg.get("update_repo", ""))
                self.q.put(("update", info, None, manual))
            except Exception as e:
                log.warning("Проверка обновлений: %s", e)
                self.q.put(("update", None, str(e) if manual else None, manual))
        threading.Thread(target=work, daemon=True).start()

    def _update_loop(self):
        """Программу часто не закрывают сутками — проверяем новую версию и дальше, раз в 6 часов."""
        while True:
            time.sleep(6 * 3600)
            if self.cfg.get("auto_check_updates") and self.cfg.get("update_repo"):
                self.check_updates()

    def install_update(self, info):
        if FROZEN:  # версия-.exe: подписанный установщик ставится тихо, программа перезапустится сама
            if not (info.get("setup_url") and info.get("setup_sig_url")):
                import webbrowser
                webbrowser.open(info.get("page") or f"https://github.com/{self.cfg.get('update_repo')}/releases/latest")
                self.q.put(("update", None, tr("У этого релиза ещё нет подписанного установщика — открыл "
                                               "страницу релиза: можно скачать и запустить установщик вручную "
                                               "(настройки сохранятся)"), True))
                return

            def work_setup():
                import updater
                try:
                    self.q.put(("update", None, tr("Скачиваю и проверяю подпись установщика…"), True))
                    updater.install_setup(info)
                    self.q.put(("quit_for_update",))
                except Exception as e:
                    log.error("Обновление не установлено: %s", e)
                    self.q.put(("update", None, tr("Обновление не установлено: {e}").format(e=e), True))
            threading.Thread(target=work_setup, daemon=True).start()
            return

        def work():
            import updater
            try:
                updater.download_and_install(info)
                self.q.put(("restart_after_update",))
            except Exception as e:
                log.error("Обновление не установлено: %s", e)
                self.q.put(("update", None, tr("Обновление не установлено: {e}").format(e=e), True))
        threading.Thread(target=work, daemon=True).start()

    def on_settings_changed(self, what=None):
        if what == "league":
            log.info("Лига: %s", self.cfg.get("league"))
            self.db = self.matcher = None
            threading.Thread(target=self._init_prices, args=(True,), daemon=True).start()
        elif what == "scan":
            self.on_auto_mode_changed()
        elif what == "capture":
            self.overlay.set_show_on_capture(self.cfg.get("show_on_capture", False))
        elif what == "sound":
            self._sound_path = None
        elif what == "modes":                     # режим выключили — убираем его цены с экрана
            if not self.cfg.get("ritual", True) and self.shown_hits:
                self.q.put(("auto_hide",))
            if not self.cfg.get("expedition", True) and getattr(self, "exp_shown", False):
                self._exp_hide()

    def play_jackpot(self, force=False):
        if not (self.cfg.get("sound_enabled", True) or force):
            return
        import sound
        if self._sound_path is None:
            self._sound_path = sound.prepare(self.cfg.get("sound_file") or None,
                                             float(self.cfg.get("sound_volume", 0.6)))
        sound.play(self._sound_path)

    def _auto_find(self, quiet=False):
        """Ищет окно ритуала на всём мониторе. Возвращает True, если область обновлена."""
        if not self.cfg.get("auto_find_window", True) or not self.matcher:
            return False
        import mss
        import numpy as np
        import finder
        with mss.mss() as sct:
            mon = sct.monitors[1]
            full = np.ascontiguousarray(np.array(sct.grab(mon))[:, :, :3])
        r = finder.find(full, self.matcher)
        if not r:
            return False
        r = [r[0] + mon["left"], r[1] + mon["top"], r[2], r[3]]
        if r != self.cfg.get("region"):
            self.cfg["region"] = r
            # размер клетки сразу, иначе автоскан ждёт ручного нажатия
            x, y = r[0] - mon["left"], r[1] - mon["top"]
            g = self._measure_cell(np.ascontiguousarray(full[y:y + r[3], x:x + r[2]]), mon["height"])
            self.cfg["cell_px"] = round(g["cell"], 2) if g else None
            self.save()
            log.info("Область окна ритуала найдена автоматически: %s", r)
            if not quiet:
                self.q.put(("msg", tr("Окно ритуала найдено автоматически"), "#35E07A", 2))
            self.q.put(("status",))
        return True

    def open_guide(self):
        from guide import Guide
        Guide(self)

    def open_log(self):
        import os
        try:
            os.startfile(str(APP_DIR / "app.log"))
        except Exception:
            pass

    def save(self):
        CONFIG_FILE.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), "utf-8")

    def default_hotkeys(self):
        return copy.deepcopy(DEFAULT_HOTKEYS)

    # ---------- цены ----------
    def _init_prices(self, force=True):
        """При запуске всегда берём свежие цены (если poe.ninja недоступен — последний кэш)."""
        from prices import PriceDB
        from matcher import Matcher
        try:
            self.q.put(("msg", tr("Загружаю цены с poe.ninja…"), "#FFFFFF", 0))
            db = PriceDB(self.cfg, CACHE_DIR)
            db.load(force=force)
            m = Matcher(db.entries)
            self.db, self.matcher = db, m
            self.price_error = None
            self.q.put(("msg", tr("Цены готовы: {n} предметов • {league} • 1 div = {c}c").format(
                n=len(db.entries), league=db.league, c=f"{db.chaos_per_div:.0f}"), "#35E07A", 4))
            self.q.put(("status",))
        except Exception as e:
            log.exception("Ошибка загрузки цен")
            self.price_error = e
            self.q.put(("msg", tr("Ошибка загрузки цен: {e}").format(e=e), "#FF5050", 8))

    def refresh_prices(self, announce=False):
        """Тихое обновление цен в фоне: цены меняются прямо в загруженных шаблонах."""
        if not self.db or not self.matcher:
            return self._init_prices(True)
        try:
            self.db.load(force=True)
            added = self.matcher.update_prices(self.db.entries)
            if added:  # на poe.ninja появились новые предметы — перечитываем шаблоны
                from matcher import Matcher
                log.info("Новых предметов: %d — обновляю шаблоны", added)
                self.matcher = Matcher(self.db.entries)
            log.info("Цены обновлены (%s)", time.strftime("%H:%M"))
            self.q.put(("status",))
            if announce:
                self.q.put(("msg", tr("Цены обновлены • 1 div = {c}c").format(c=f"{self.db.chaos_per_div:.0f}"), "#35E07A", 3))
        except Exception as e:
            log.warning("Не удалось обновить цены: %s", e)
            if announce:
                self.q.put(("msg", tr("Не удалось обновить цены: {e}").format(e=e), "#FF5050", 5))

    def _price_loop(self):
        while True:
            time.sleep(max(5, int(self.cfg.get("refresh_minutes", 10))) * 60)
            self.refresh_prices()

    # ---------- горячие клавиши ----------
    def _hook_keys(self):
        from hotkeys import HotkeyPoller
        from dashboard import combo_label
        self._last_fire: dict[str, float] = {}

        def fire(action):
            now = time.time()
            if now - self._last_fire.get(action, 0) > 0.3:
                self._last_fire[action] = now
                self.q.put((action,))

        self.hotkeys = HotkeyPoller(lambda: self.cfg["hotkeys"], fire,
                                    lambda b: self.q.put(("captured", b)))
        self.root.after(25, self._poll_keys)
        h = self.cfg["hotkeys"]
        log.info("Готово. %s — цены, %s — настройки, %s — спрятать",
                 combo_label(h["scan"]), combo_label(h["settings"]), combo_label(h["hide"]))
        if self.cfg.pop("_keys_moved", False):
            self.save()
            log.info("Клавиши переехали с Alt на новые по умолчанию")
            self.root.after(2500, lambda: self.q.put(("msg", tr("Новые клавиши: {s} — цены, {p} — панель. "
                                                               "Комбинаций с Alt больше нет").format(
                s=combo_label(h["scan"]), p=combo_label(h["settings"])), "#FFC832", 8)))

    def _poll_keys(self):
        try:
            self.hotkeys.poll()
        except Exception:
            log.exception("Ошибка опроса клавиш")
        self.root.after(25, self._poll_keys)

    # ---------- цикл UI ----------
    def _poll(self):
        try:
            while True:
                ev = self.q.get_nowait()
                kind = ev[0]
                if kind == "scan":
                    if self.overlay.visible and self.shown_hits:   # повторное нажатие — спрятать цены
                        self._user_hide()
                    elif getattr(self, "exp_shown", False):        # цены Экспедиции — спрятать
                        self._exp_hide(user=True)
                    elif self.cfg.get("expedition", True):
                        self._exp_request = True                   # сначала смотрим, не окно ли рецептов
                    else:
                        self._manual_scan()
                elif kind == "manual_ritual":
                    self._manual_scan()
                elif kind == "copy":
                    if not getattr(self, "_copy_busy", False):
                        self._copy_busy = True
                        threading.Thread(target=self._copy_check, daemon=True).start()
                elif kind == "exp_results":
                    if not self.shown_hits:
                        try:
                            self.overlay.show_results(ev[1], ev[2], None, 0,
                                                      dict(self.cfg, _grid=None, _scroll_clip=True))
                            self.exp_shown = True
                            self._exp_base = ev[3]          # где был список, когда читали награды
                            self._exp_apply_scroll()
                            # как в ритуале: звук на новый джекпот (рамка у него и так пульсирует)
                            jp = {r["name"] for r in ev[2] if r.get("tier") == "jackpot" and not r.get("noprice")}
                            if jp and jp != getattr(self, "_exp_jackpots", set()):
                                self.play_jackpot()
                            self._exp_jackpots = jp
                            self._warn_stale()
                        except Exception:
                            log.exception("Цены Экспедиции не показались")
                elif kind == "exp_scroll":
                    self._exp_apply_scroll()
                elif kind == "exp_lost":                    # прокрутку не удалось отследить — прячем до остановки
                    if getattr(self, "exp_shown", False) and not self.shown_hits:
                        self.overlay.hide()
                        self.exp_shown = False
                    self._exp_force = True
                elif kind == "exp_hide":
                    self._exp_hide()
                elif kind == "hover_item":                  # цена по наведению в окне ритуала
                    try:
                        self._on_hover_item(*ev[1:])
                    except Exception:
                        log.exception("Цена по наведению не показалась")
                elif kind == "tab_show":                    # оценка таблички у тултипа
                    if not self.shown_hits and not getattr(self, "exp_shown", False):
                        try:
                            self.overlay.show_results(ev[1], ev[2], None, 0, dict(self.cfg, _grid=None))
                            self.tab_shown = True
                            # джекпот — звук, как в ритуале (одна и та же табличка подряд — один раз)
                            r0 = ev[2][0]
                            last = getattr(self, "_tab_jp", (None, 0.0))
                            if r0.get("tier") == "jackpot" and (r0["text"] != last[0] or time.time() - last[1] > 5):
                                self.play_jackpot()
                            if r0.get("tier") == "jackpot":
                                self._tab_jp = (r0["text"], time.time())
                        except Exception:
                            log.exception("Оценка таблички не показалась")
                elif kind == "tab_hide":
                    if getattr(self, "tab_shown", False) and not self.shown_hits \
                            and not getattr(self, "exp_shown", False):
                        self.overlay.hide()
                    self.tab_shown = False
                elif kind == "stash":
                    self._stash_menu()
                elif kind == "hide":
                    if getattr(self, "_stash", None) and self._stash.shown:
                        self._stash.close()
                    if getattr(self, "exp_shown", False) and not self.shown_hits:
                        self._exp_hide(user=True)
                    else:
                        self._user_hide()
                elif kind == "debug":
                    self._manual_scan("debug")
                elif kind == "msg":
                    try:
                        self.overlay.message(self.cfg.get("region"), ev[1], ev[2], ev[3])
                    except Exception:
                        log.exception("Красивый оверлей упал — переключаюсь на простой")
                        self._fallback_overlay()
                        self.overlay.message(self.cfg.get("region"), ev[1], ev[2], ev[3])
                elif kind == "results":
                    self._show(ev[1], ev[2], ev[3])
                elif kind == "auto_hide":
                    self.overlay.hide()
                    self.shown_hits = []
                    self._status_shown = False
                    self._stale = False
                elif kind == "scan_status":
                    if not self.shown_hits and self.cfg.get("region"):
                        try:
                            self.overlay.show_results(self.cfg["region"], [],
                                                      {"text": tr("Считаю цены…"), "kind": "scan"}, 0,
                                                      self._cfg_with_grid())
                            self._status_shown = True
                        except Exception:
                            log.exception("Плашка статуса не показалась")
                elif kind == "scan_status_clear":
                    if getattr(self, "_stale", False) and getattr(self, "_discarded", False):
                        pass                     # скан устарел ещё до конца: ждём следующий, старое не возвращаем
                    elif getattr(self, "_stale", False):
                        # старые цены прятали на время скана, а новых скан не дал — возвращаем старые
                        self._stale = False
                        if self.shown_hits and self._last_show_args:
                            self.overlay.show_results(*self._last_show_args)
                    elif getattr(self, "_status_shown", False) and not self.shown_hits:
                        self.overlay.hide()
                    self._status_shown = False
                elif kind == "stale":
                    # Окно ритуала заметно изменилось (реролл, покупка): старые рамки уже не на своих
                    # предметах — прячем их сразу, пока идёт новый скан, вместо неверных цен
                    if self.shown_hits and not getattr(self, "_stale", False) and self.cfg.get("region"):
                        try:
                            self.overlay.show_results(self.cfg["region"], [],
                                                      {"text": tr("Считаю цены…"), "kind": "scan"}, 0,
                                                      self._cfg_with_grid())
                            self._stale = True
                        except Exception:
                            log.exception("Плашка статуса не показалась")
                elif kind == "peek_hide":          # на миг для скана (оверлей виден на записи)
                    ph = getattr(self.overlay, "peek_hide", None)
                    if not (ph and ph()):
                        self.overlay.hide()
                    if len(ev) > 1:
                        ev[1].set()                # фоновый поток ждёт, пока оверлей правда спрячется
                elif kind == "reshow":             # скан ничего нового не дал — возвращаем те же цены
                    ps = getattr(self.overlay, "peek_show", None)
                    if ps and ps():
                        pass                       # та же картинка, без повторной анимации появления
                    elif self.shown_hits and self._last_show_args and not self.overlay.visible:
                        self.overlay.show_results(*self._last_show_args)
                elif kind == "select":
                    self._select()
                elif kind == "refresh":
                    threading.Thread(target=self.refresh_prices, args=(True,), daemon=True).start()
                elif kind == "settings":
                    self.dashboard.show()
                elif kind == "status":
                    self.dashboard.refresh_status()
                elif kind == "call":          # функция из фонового потока, выполнить в окне
                    ev[1]()
                elif kind == "snapshot":
                    self.dashboard.update_snapshot()
                elif kind == "update":
                    _, info, err, manual = ev
                    if not err:
                        self.update_info, self.update_checked = info, True
                    if info or err or manual:
                        self.dashboard.show_update(info, err)
                    if info and not manual and info.get("version") != getattr(self, "_toasted_version", None):
                        self._toasted_version = info.get("version")   # о той же версии — один раз
                        from toast import Toast
                        notes = (info.get("notes") or "").strip().splitlines()
                        Toast(self.root, tr("Вышла версия {v}").format(v=info["version"]),
                              notes[0][:90] if notes else tr("Открой панель, чтобы обновиться."),
                              button=tr("Открыть"), on_click=lambda: self.dashboard.show("service"))
                    self.dashboard.refresh_indicators()
                elif kind == "quit_for_update":          # установщик сам заменит файлы и запустит программу
                    log.info("Закрываюсь для установки обновления")
                    self.tray.stop()
                    self.root.destroy()
                    return
                elif kind == "restart_after_update":
                    import updater
                    log.info("Перезапуск после обновления")
                    updater.restart()
                    self.tray.stop()
                    self.root.destroy()
                    return
                elif kind == "captured":
                    if self.capture_target:
                        target, self.capture_target = self.capture_target, None
                        target.on_captured(ev[1])
                elif kind == "quit":
                    log.info("Выход")
                    self.tray.stop()
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(30, self._poll)

    def restart(self):
        """Перезапуск программы (например, после смены языка)."""
        import subprocess
        if FROZEN:
            subprocess.Popen([sys.executable, "--after-update"])
        else:
            import updater
            updater.restart()
        self.tray.stop()
        self.root.destroy()

    def _fallback_overlay(self):
        from overlay import Overlay
        try:
            self.overlay.hide()
        except Exception:
            pass
        self.overlay = Overlay(self.root)
        self.overlay.set_show_on_capture(self.cfg.get("show_on_capture", False))

    def _user_hide(self):
        self._user_hidden = True          # спрятал сам (Esc / клавиша) — не показываем снова в этом окне
        self._last_jackpots = set()
        self.overlay.hide()
        self.shown_hits = []
        self.watching = False
        self.need_baseline = True  # в режиме always не показывать снова, пока окно не изменится

    # ---------- цены табличек и карт с трейда ----------
    def tablet_refresh(self):
        """Кнопка «Проверить свежие цены»: сразу скачать ежедневный файл с GitHub (обычно — сам раз в 3 часа)."""
        import tablet_market as M

        def run():
            try:
                league = (self.db.league if self.db else None) or self.cfg.get("league")
                got = M.fetch_daily(APP_DIR, self.cfg.get("update_repo") or "", league)
                msg = tr("Скачаны цены от {d}.").format(d=M.market_date(APP_DIR)) if got else \
                    tr("У тебя уже самые свежие цены (от {d}).").format(d=M.market_date(APP_DIR) or "—")
            except Exception as e:
                log.info("Цены табличек и карт с GitHub: %s", e)
                msg = tr("Не удалось скачать: нет связи с GitHub. Программа попробует сама позже.")
            self.root.after(0, lambda: self._daily_market_got(msg))
        threading.Thread(target=run, daemon=True).start()

    def _daily_market_loop(self):
        """Ежедневный файл цен табличек и карт (собирается на GitHub): при запуске и потом каждые 3 часа.
        Без браузера и без обновления программы — это только данные."""
        import tablet_market as M
        time.sleep(20)                                   # пусть сначала загрузятся цены poe.ninja
        while True:
            try:
                league = (self.db.league if self.db else None) or self.cfg.get("league")
                got = M.fetch_daily(APP_DIR, self.cfg.get("update_repo") or "", league)
                if got:
                    self.root.after(0, self._daily_market_got)
            except Exception as e:
                log.info("Цены табличек и карт с GitHub недоступны: %s", e)
            time.sleep(3 * 3600)

    def _daily_market_got(self, msg=None):
        try:
            self.dashboard.refresh_tablets_info(msg)
            self.dashboard.refresh_modes()
        except Exception:
            pass

    def _warn_stale(self):
        """Цены давно не обновлялись (poe.ninja не отвечает) — предупреждаем, не чаще раза в 15 минут."""
        import status
        if not status.prices_stale(self) or time.time() - getattr(self, "_stale_warned", 0) < 15 * 60:
            return
        self._stale_warned = time.time()
        ts = getattr(self.db, "timestamp", 0) if self.db else 0
        when = status._ago(ts) if ts else tr("давно")
        log.warning("Цены устарели (обновлены %s)", when)
        from toast import Toast
        Toast(self.root, tr("Цены устарели"),
              tr("Последнее обновление — {when}. poe.ninja не отвечает, цены могут быть неточными.").format(when=when),
              button=tr("Обновить"), on_click=lambda: self.refresh_prices(announce=True), seconds=10)

    def _show(self, hits_results, summary, source):
        self._warn_stale()
        # звук — только на уверенный джекпот (с «?» сначала стоит навести и проверить)
        jackpots = {(r["name"], r["x"] // 20, r["y"] // 20) for r in hits_results
                    if r["tier"] == "jackpot" and not r.get("lowconf")}
        if jackpots and jackpots != self._last_jackpots:   # звук только на новый джекпот
            self.play_jackpot()
        self._last_jackpots = jackpots
        auto = self.cfg.get("auto_mode") != "off"
        secs = 0 if auto else self.cfg.get("overlay_seconds", 20)
        show_sum = bool(summary) and not self.cfg.get("compact_mode")
        args = (self.cfg["region"], hits_results, summary if show_sum else None,
                secs, self._cfg_with_grid())
        try:
            self.overlay.show_results(*args)
        except Exception:
            log.exception("Красивый оверлей упал — переключаюсь на простой")
            self._fallback_overlay()
            self.overlay.show_results(*args)
        self.shown_hits = hits_results
        self._status_shown = False
        self._stale = False
        self._last_show_args = args
        if source in ("manual", "debug") and self.cfg.get("auto_mode") == "after_hotkey":
            self.watching = True

    def on_auto_mode_changed(self):
        if self.cfg.get("auto_mode") == "off":
            self.watching = False

    # ---------- окна ----------
    def _select(self):
        from overlay import RegionSelector
        self._user_hide()

        def done(region):
            if region:
                self.cfg["region"] = region
                self.cfg["cell_px"] = None  # перекалибруем на следующем скане
                self.save()
                log.info("Область сохранена: %s", region)
                self.overlay.message(region, tr("Область сохранена. Открой награду ритуала и нажми "
                                     "клавишу цен"), "#35E07A", 4)

        RegionSelector(self.root, done)

    # ---------- снимок экрана ----------
    def _grab(self):
        import mss
        import numpy as np
        x, y, w, h = self.cfg["region"]
        with mss.mss() as sct:
            shot = np.array(sct.grab({"left": x, "top": y, "width": w, "height": h}))[:, :, :3]
            screen_h = sct.monitors[1]["height"]
        return np.ascontiguousarray(shot), screen_h

    def _grab_clean(self):
        """Кадр без оверлея. На старой Windows прячем оверлей на мгновение."""
        if not self.overlay.capture_safe and self.overlay.visible:
            done = threading.Event()
            self.q.put(("peek_hide", done))     # прячем только картинку, показанные цены помним
            self._peeked = True
            # ждём, пока окно правда спрячется (основной поток мог быть занят), и ещё кадр — на перерисовку
            done.wait(0.6)
            time.sleep(0.06)
            try:
                return self._grab()
            finally:
                self.q.put(("reshow",))     # кадр снят — оверлей сразу обратно (скан идёт 1–3 с)
        return self._grab()

    @staticmethod
    def _small(frame):
        import cv2
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.resize(g, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA).astype("int16")

    @staticmethod
    def _diff(a, b, mask=None):
        if a is None or b is None or a.shape != b.shape:
            return 999.0
        d = abs(a - b)
        if mask is not None and mask.any():
            return float(d[mask].mean())
        return float(d.mean())

    def _cell_diff(self, a, b, mask=None):
        """Насколько изменилась САМАЯ изменившаяся клетка сетки (средняя разница внутри клетки).
        Раньше брали среднее по всей области — и если после реролла сменились один-два предмета,
        их изменение «растворялось» в большой неизменной площади, пересканирование не наступало.
        Не считаются изменением (видео 26.12.2026): курсор, который просто водят по окну, и строки
        чата поверх нижних клеток — они меняют тонкую полоску клетки, а смена предмета — почти всю."""
        import numpy as np
        geom = getattr(self, "_grid_geom", None)
        if a is None or b is None or a.shape != b.shape:
            return 999.0
        if not geom:
            return self._diff(a, b, mask)
        gx, gy, c = geom
        k = 0.25
        d = np.abs(a - b).astype(np.float32)
        m = mask if mask is not None else np.ones(d.shape, bool)
        H, W = d.shape
        cur = self._cursor_in_frame()
        if cur:                                     # курсор (~32×48 px при 1080p) — его след не считаем
            s_ = c / 52.66
            cx0, cy0 = (cur[0] - 10 * s_) * k, (cur[1] - 10 * s_) * k
            cx1, cy1 = (cur[0] + 44 * s_) * k, (cur[1] + 56 * s_) * k
        worst = 0.0
        for j in range(10):
            y0, y1 = int((gy + j * c) * k) + 1, int((gy + (j + 1) * c) * k) - 1
            if y0 < 0 or y1 > H or y1 <= y0:
                continue
            for i in range(12):
                x0, x1 = int((gx + i * c) * k) + 1, int((gx + (i + 1) * c) * k) - 1
                if x0 < 0 or x1 > W or x1 <= x0:
                    continue
                if cur and x0 < cx1 and x1 > cx0 and y0 < cy1 and y1 > cy0:
                    continue
                mm = m[y0:y1, x0:x1]
                if mm.sum() < mm.size * 0.25:       # клетка почти целиком под нашей рамкой/ценником
                    continue
                cd = d[y0:y1, x0:x1]
                v = float(cd[mm].mean())
                if v <= worst:
                    continue
                if v >= 3.0 and float((cd.mean(axis=1) > 8).mean()) < 0.7:
                    continue                        # поменялась только полоска клетки — строка чата или след курсора
                worst = v
        return worst

    def _cursor_in_frame(self):
        """Курсор в координатах снимка окна ритуала (или None)."""
        reg = self.cfg.get("region")
        if not reg or sys.platform != "win32":
            return None
        try:
            class PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            pt = PT()
            if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return None
            return pt.x - reg[0], pt.y - reg[1]
        except Exception:
            return None

    def _cursor_over_item(self, small):
        """Курсор над ПРЕДМЕТОМ в сетке — тогда игра показывает подсказку и закрывает ею часть окна.
        Над пустыми клетками подсказки нет — раньше скан ждал, пока курсор уйдёт со всей сетки,
        а курсор часто так и лежит посреди пустого окна (видео 26.12.2026)."""
        geom = getattr(self, "_grid_geom", None)
        cur = self._cursor_in_frame()
        if not geom or not cur or small is None:
            return self._cursor_over_region()
        gx, gy, c = geom
        i, j = int((cur[0] - gx) // c), int((cur[1] - gy) // c)
        if not (0 <= i < 12 and 0 <= j < 10):
            return False
        k = 0.25
        y0, y1 = int((gy + j * c) * k) + 1, int((gy + (j + 1) * c) * k) - 1
        x0, x1 = int((gx + i * c) * k) + 1, int((gx + (i + 1) * c) * k) - 1
        cell = small[max(0, y0):y1, max(0, x0):x1].astype("float32")
        if cell.size == 0:
            return True
        import numpy as np
        # сам курсор в клетке тоже «пёстрый» — его прямоугольник не смотрим
        s_ = c / 52.66
        keep = np.ones(cell.shape, bool)
        cy0 = int((cur[1] - 10 * s_) * k) - max(0, y0)
        cx0 = int((cur[0] - 10 * s_) * k) - max(0, x0)
        keep[max(0, cy0):max(0, cy0 + int(66 * s_ * k)), max(0, cx0):max(0, cx0 + int(54 * s_ * k))] = False
        rest = cell[keep] if keep.mean() >= 0.15 else cell[:3, :3].ravel()
        # у предмета фон клетки цветной и картинка пёстрая, пустая клетка — тёмная и ровная
        return float(rest.mean()) > 12.0 or float(rest.std()) > 8.0

    def _compare_mask(self, shape):
        """Где сравнивать кадры, чтобы заметить реролл/покупку: только клетки сетки 12×10.
        Вокруг окна много живого — свечи, переливающаяся полоса под сеткой, кнопка реролла и
        счётчик трибьюта в шапке: если область выделена с запасом, они не дают картинке «замереть»,
        и пересканирование после реролла не наступало. Плюс без наших рамок и ценников (см. ниже)."""
        import numpy as np
        own = self._own_pixels_mask(shape)
        geom = getattr(self, "_grid_geom", None)
        if not geom:
            return own
        key = (shape, geom, id(own))
        if getattr(self, "_cmp_key", None) == key:
            return self._cmp_mask
        gx, gy, c = geom
        k = 0.25
        H, W = shape
        m = np.zeros(shape, bool)
        x0, y0 = max(0, int((gx + 3) * k)), max(0, int((gy + 3) * k))
        x1, y1 = min(W, int((gx + 12 * c - 3) * k)), min(H, int((gy + 10 * c - 3) * k))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return own
        m[y0:y1, x0:x1] = True
        if own is not None:
            m &= own
        self._cmp_key, self._cmp_mask = key, m
        return m

    def _own_pixels_mask(self, shape):
        """Если оверлей виден на снимках экрана (режим для записи), исключаем из сравнения кадров
        места, где он сам рисует: рамки со свечением и ценники. Иначе пульсация джекпота выглядит
        как «окно изменилось», и программа пересканирует без конца. Середина предметов остаётся —
        реролл по-прежнему замечается."""
        import numpy as np
        if self.overlay.capture_safe or not self.overlay.visible or not self.shown_hits:
            return None
        key = (shape, id(self.shown_hits))
        if getattr(self, "_mask_key", None) == key:
            return self._mask
        m = np.ones(shape, bool)
        H, W = shape
        k = 0.25                                   # кадр для сравнения уменьшен в 4 раза
        b = 4                                      # ~16 px: рамка + свечение
        below = self.cfg.get("label_position") == "below"
        for r in self.shown_hits:
            x0, y0 = int(r["x"] * k), int(r["y"] * k)
            x1, y1 = int((r["x"] + r["w"]) * k), int((r["y"] + r["h"]) * k)
            ys, ye = max(0, y0 - b), min(H, y1 + b + (10 if below else 0))
            xs, xe = max(0, x0 - b - (6 if below else 0)), min(W, x1 + b + (6 if below else 0))
            m[ys:ye, xs:xe] = False
            # середину предмета (без нижней трети, где ценник) сравниваем
            cy0, cy1 = y0 + b, y1 - max(b, int((y1 - y0) * 0.35))
            cx0, cx1 = x0 + b, x1 - b
            if cy1 > cy0 and cx1 > cx0:
                m[cy0:cy1, cx0:cx1] = True
        self._mask_key, self._mask = key, m
        return m

    # ---------- ручной скан ----------
    def _manual_scan(self, source="manual"):
        if not self.cfg.get("ritual", True):
            self.overlay.message(None, tr("Режим «Ритуал» выключен — включи его в панели"), "#FFC832", 3)
            return
        if not self.cfg.get("region") and not self.cfg.get("auto_find_window", True):
            self.overlay.message(None, tr("Сначала выбери область окна награды"), "#FFC832", 5)
            return
        if not self.matcher:
            self.overlay.message(self.cfg["region"], tr("Цены ещё загружаются…"), "#FFC832", 3)
            return
        self.overlay.hide()
        threading.Thread(target=self._scan, args=(source,), daemon=True).start()

    # ---------- автоскан ----------
    # ---------- Экспедиция (Runes of Aldur) ----------
    def _exp_hide(self, user=False):
        self._exp_jackpots = set()               # окно закрыли — следующий джекпот снова со звуком
        if getattr(self, "exp_shown", False) and not self.shown_hits:
            self.overlay.hide()
        self.exp_shown = False
        if user:
            self._exp_user_hidden = True      # спрятал сам — не показываем снова, пока окно не закроется

    # ---------- цена по наведению в окне ритуала ----------
    @staticmethod
    def _vague(r):
        """Подпись без точной цены: диапазон с «?» (одна картинка у нескольких вещей) или «отложен»."""
        t = r.get("text", "")
        return t.endswith("?") or r.get("silver")

    def _hover_loop(self):
        """Окно ритуала открыто, курсор замер на клетке без подписи (или с «?») — читаем тултип игры,
        находим название в базе и ставим цену на эту клетку."""
        import ctypes
        import mss
        import numpy as np
        import hoverprice as HP
        from expedition import win_ocr_lines

        class PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        pt = PT()
        last, still_since, done_at = None, 0.0, None
        sct = index = None
        index_db = None
        while True:
            time.sleep(0.1)
            try:
                if (not self.cfg.get("hover_price", True) or sys.platform != "win32" or not self.shown_hits
                        or not self.db or not getattr(self, "_grid_geom", None)):
                    continue
                if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    continue
                pos = (pt.x, pt.y)
                now = time.time()
                if pos != last:
                    last, still_since = pos, now
                    continue
                if now - still_since < 0.35 or done_at == pos or not game_front():
                    continue
                done_at = pos
                rx, ry, rw, rh = self.cfg["region"]
                gx, gy, c = self._grid_geom
                lx, ly = pos[0] - rx, pos[1] - ry
                i, j = int((lx - gx) // c), int((ly - gy) // c)
                if not (0 <= i < 12 and 0 <= j < 10):
                    continue
                cx, cy = gx + (i + 0.5) * c, gy + (j + 0.5) * c
                cover = [r for r in self.shown_hits if r["x"] <= cx <= r["x"] + r["w"] and r["y"] <= cy <= r["y"] + r["h"]]
                if cover and not any(self._vague(r) for r in cover):
                    continue                               # уже с ценой
                if (i, j) in getattr(self, "_hover_extra", {}):
                    continue
                # только в открытом окне ритуала (не в тайнике / у торговца с такой же сеткой)
                if now - getattr(self, "_ritual_ok_at", 0) > 3:
                    if not self._is_ritual():
                        continue
                    self._ritual_ok_at = now
                if index is None or index_db is not self.db:
                    index, index_db = HP.NameIndex(self.db.entries), self.db
                if sct is None:
                    sct = mss.mss()
                mon = next((m for m in sct.monitors[1:] if m["left"] <= pos[0] < m["left"] + m["width"]
                            and m["top"] <= pos[1] < m["top"] + m["height"]), sct.monitors[1])
                W, H = mon["width"], mon["height"]
                x0 = max(mon["left"], pos[0] - int(0.4 * W))
                x1 = min(mon["left"] + W, pos[0] + int(0.4 * W))
                y0 = max(mon["top"], pos[1] - int(0.6 * H))
                y1 = min(mon["top"] + H, pos[1] + int(0.3 * H))
                img = np.ascontiguousarray(np.array(sct.grab({"left": x0, "top": y0, "width": x1 - x0,
                                                               "height": y1 - y0}))[:, :, :3])
                # сама клетка — чтобы потом узнать, что на этом месте всё тот же предмет
                ax, ay = int(rx + gx + i * c) - x0, int(ry + gy + j * c) - y0
                n = int(round(c))
                thumb = img[ay:ay + n, ax:ax + n].copy()
                if thumb.shape[:2] != (n, n) or float(thumb.std()) < 10:
                    continue                               # пустая клетка
                import cv2
                g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                sc = 1.5 if H <= 1200 else 1.0
                if sc != 1:
                    g = cv2.resize(g, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC)
                lines_ = win_ocr_lines(np.ascontiguousarray(g))
                entry, count, is_tip = HP.read(lines_, index)
                if entry is None and not is_tip:
                    continue                               # тултипа нет (ещё не появился)
                name = None if entry else HP.guess_name(lines_)
                log.info("[наведение] клетка %d,%d: %s%s", i, j,
                         entry["name"] if entry else f"нет в базе цен ({name or 'название не прочитано'})",
                         f" ×{count}" if count and count > 1 else "")
                self.q.put(("hover_item", i, j, entry, count, thumb, name))
            except Exception:
                log.exception("Цена по наведению")
                sct = None
                time.sleep(1)

    def _hover_hit(self, i, j, entry, count):
        gx, gy, c = self._grid_geom
        x, y, n = int(round(gx + i * c)), int(round(gy + j * c)), int(round(c))
        return {"entry": entry, "x": x, "y": y, "w": n, "h": n, "score": 1.0,
                "count": count if count and count > 1 else None, "hover": True}

    def _item_block(self, small, i, j, hits):
        """Клетки одной вещи вокруг (i, j): занятые и не принадлежащие найденным вещам, не больше 2×4.
        Нужна, чтобы «нет цены» встал на всю вещь (щит 2×3), а не на одну клетку под курсором."""
        gx, gy, c = self._grid_geom
        k = 0.25

        def occ(a, b):
            if not (0 <= a < 12 and 0 <= b < 10) or small is None:
                return False
            x, y = gx + (a + 0.5) * c, gy + (b + 0.5) * c
            if any(h["x"] <= x <= h["x"] + h["w"] and h["y"] <= y <= h["y"] + h["h"] for h in hits):
                return False
            y0, y1 = int((gy + b * c) * k) + 1, int((gy + (b + 1) * c) * k) - 1
            x0, x1 = int((gx + a * c) * k) + 1, int((gx + (a + 1) * c) * k) - 1
            cell = small[max(0, y0):y1, max(0, x0):x1]
            if cell.size == 0:
                return False
            return float(cell.mean()) > 12.0 or float(cell.std()) > 8.0     # пустая клетка — тёмная и ровная
        seen, todo = {(i, j)}, [(i, j)]
        while todo:
            a, b = todo.pop()
            for na, nb in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if (na, nb) in seen or not occ(na, nb):
                    continue
                if max(abs(na - i) + 1, max(x for x, _ in seen | {(na, nb)}) - min(x for x, _ in seen | {(na, nb)}) + 1) > 2:
                    continue
                if max(y for _, y in seen | {(na, nb)}) - min(y for _, y in seen | {(na, nb)}) + 1 > 4:
                    continue
                seen.add((na, nb))
                todo.append((na, nb))
        a0, a1 = min(a for a, _ in seen), max(a for a, _ in seen)
        b0, b1 = min(b for _, b in seen), max(b for _, b in seen)
        return (int(round(gx + a0 * c)), int(round(gy + b0 * c)),
                int(round((a1 - a0 + 1) * c)), int(round((b1 - b0 + 1) * c)))

    def _noprice_result(self, box, name):
        x, y, w, h = box
        text = tr("{n}: нет цены").format(n=name) if name else tr("нет цены")
        return {"x": x, "y": y, "w": w, "h": h, "score": 1.0, "name": name or "—", "value": 0.0,
                "tier": "trash", "text": text, "trend": None, "lowconf": False, "defer": False,
                "mythic": False, "silver": True}

    def _on_hover_item(self, i, j, entry, count, thumb, name=None):
        extra = self.__dict__.setdefault("_hover_extra", {})
        extra[(i, j)] = (entry, count, thumb, name)
        if not self.shown_hits or not self._last_show_args:
            return
        gx, gy, c = self._grid_geom
        cx, cy = gx + (i + 0.5) * c, gy + (j + 0.5) * c
        # вещи нет в ценах — убираем и «узнанную» по картинке маленькую подпись в этой клетке
        wrong = lambda r: self._vague(r) or (not entry and r["w"] <= c * 1.4 and r["h"] <= c * 1.4)
        keep = [r for r in self.shown_hits
                if not (r["x"] <= cx <= r["x"] + r["w"] and r["y"] <= cy <= r["y"] + r["h"] and wrong(r))]
        if entry:
            new, _, _ = self._price([self._hover_hit(i, j, entry, count)])
        else:                                              # тултип есть, но такой вещи нет в ценах (редкая и т.п.)
            box = self._item_block(self.last_frame, i, j, [r for r in keep if r.get("name") != "—"])
            new = [self._noprice_result(box, name)]
        self._show(keep + new, self._last_show_args[2], "hover")

    def _merge_hover(self, frame, hits):
        """При новом скане: клетки, цену которых узнали наведением, — если там всё тот же предмет."""
        import numpy as np
        self._hover_noprice = []
        extra = getattr(self, "_hover_extra", None)
        if not extra or not getattr(self, "_grid_geom", None):
            return hits
        gx, gy, c = self._grid_geom
        n = int(round(c))
        small = self._small(frame)
        for (i, j), (entry, count, thumb, name) in list(extra.items()):
            x, y = int(round(gx + i * c)), int(round(gy + j * c))
            cell = frame[y:y + n, x:x + n]
            if cell.shape != thumb.shape or float(np.abs(cell.astype(np.int16) - thumb.astype(np.int16)).mean()) > 18:
                del extra[(i, j)]                          # предмет сменился (реролл, купили, другое окно)
                continue
            cx, cy = x + n / 2, y + n / 2
            cover = [h for h in hits if h["x"] <= cx <= h["x"] + h["w"] and h["y"] <= cy <= h["y"] + h["h"]]
            if not entry:
                # По подсказке игры это вещь, которой нет в ценах: всё, что поиск «узнал» в этой клетке
                # по картинке, — ошибка (так «Chaos Orb 1c–2.7 div» встал на чужую стопку). Ставим «нет цены».
                if cover and all(h["w"] <= n * 1.4 and h["h"] <= n * 1.4 for h in cover):
                    hits = [h for h in hits if h not in cover]
                self._hover_noprice.append((self._item_block(small, i, j, hits), name))
                continue
            if cover and not any(h["entry"].get("ambiguous") or h.get("alt") for h in cover):
                continue
            hits = [h for h in hits if h not in cover] + [self._hover_hit(i, j, entry, count)]
        return hits

    def _tab_loop(self):
        """Таблички: курсор замер у края экрана (там тайник и инвентарь) — читаем тултип вокруг курсора.
        Это табличка — рядом с тултипом плашка с оценкой. Ничего не нажимаем, только смотрим на экран."""
        import ctypes
        import mss
        import numpy as np
        import tablets as T

        class PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        pt = PT()
        last, still_since, done_at, shown_at = None, 0.0, None, None
        sct = None
        while True:
            time.sleep(0.1)
            try:
                tab_on, way_on = self.cfg.get("tablets", True), self.cfg.get("waystones", True)
                boss_on = self.cfg.get("bosses", True)
                if (not (tab_on or way_on or boss_on) or sys.platform != "win32"
                        or self.shown_hits or getattr(self, "exp_shown", False) or not self.db):
                    continue
                if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    continue
                pos = (pt.x, pt.y)
                now = time.time()
                if pos != last:
                    if shown_at and (abs(pos[0] - shown_at[0]) > 25 or abs(pos[1] - shown_at[1]) > 25):
                        self.q.put(("tab_hide",))
                        shown_at = None
                    last, still_since = pos, now
                    continue
                if now - still_since < 0.3 or done_at == pos:
                    continue
                if not game_front():                       # игра не на переднем плане — экран не трогаем
                    if shown_at:
                        self.q.put(("tab_hide",))
                        shown_at = None
                    continue
                done_at = pos
                if sct is None:
                    sct = mss.mss()
                mon = next((m for m in sct.monitors[1:] if m["left"] <= pos[0] < m["left"] + m["width"]
                            and m["top"] <= pos[1] < m["top"] + m["height"]), sct.monitors[1])
                W = mon["width"]
                rel = (pos[0] - mon["left"]) / W
                if 0.36 < rel < 0.64:                      # середина экрана — там бой, не тайник
                    continue
                x0 = max(mon["left"], pos[0] - int(0.45 * W))
                x1 = min(mon["left"] + W, pos[0] + int(0.45 * W))
                y0 = max(mon["top"], pos[1] - int(0.62 * mon["height"]))
                y1 = min(mon["top"] + mon["height"], pos[1] + int(0.25 * mon["height"]))
                img = np.ascontiguousarray(np.array(sct.grab({"left": x0, "top": y0, "width": x1 - x0,
                                                               "height": y1 - y0}))[:, :, :3])
                sc = 1.5 if mon["height"] <= 1200 else 1.0
                if T.tooltip_lines(img, mon["height"]) < T.TOOLTIP_MIN_LINES:
                    if shown_at:                           # рядом с курсором нет подсказки предмета
                        self.q.put(("tab_hide",))
                        shown_at = None
                    continue
                memo = {}

                def ocr_once(g):                           # один снимок — одно распознавание на оба вида
                    if "v" not in memo:
                        from expedition import win_ocr_lines
                        memo["v"] = win_ocr_lines(g)
                    return memo["v"]
                r = T.read(img, ocr=ocr_once, scale=sc, db=self.db) if tab_on else None
                lines = []                                 # плашка: строка цены и строки пометок
                if r:
                    info, evl, (bx0, by0, bx1, by1) = r
                    text = T.label(info, evl, self.db.fmt)
                    log.info("[табличка] %s: %s", info["type"], text)
                    lines.append((evl["tier"], text, False, info["type"]))
                    marks = []
                    if self.cfg.get("tablet_farm", True):
                        marks.append(T.farm_check(info))       # Irradiated для фарма табличек (Maxroll)
                    if self.cfg.get("tablet_farm_exp", True):
                        marks.append(T.farm_exp_check(info))   # Irradiated для Экспедиции (Fubgun)
                    for m in marks:
                        if m and m[0]:                     # помечаем только подходящие
                            log.info("[табличка] фарм: %s", m[1])
                            lines.append(("good", m[1], False, "farm"))
                elif way_on:
                    import waystones as WS
                    r = WS.read(img, ocr=ocr_once, scale=sc, db=None)     # без цены: только сводка карты
                    if r:
                        info, evw, (bx0, by0, bx1, by1) = r
                        text = WS.label(info, None, self.db.fmt)
                        log.info("[карта] %s", text)
                        lines.append(("mid", text, True, "waystone"))
                        if self.cfg.get("waystone_exp", True):
                            lvl, et = WS.expedition_check(info)
                            if lvl:
                                lines.append(("jackpot" if lvl == 2 else "good", et, False, "exp"))
                        if self.cfg.get("waystone_danger", True):
                            bad, dt = WS.danger_check(info, self.cfg.get("danger_off", []))   # опасная карта (свой список)
                            if bad:
                                lines.append(("trash", dt, False, "danger"))
                if not lines and boss_on and not r:
                    import bosses as BS                    # фрагмент / ключ / линейный гем → что падает с босса
                    import cv2
                    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                    if sc != 1:
                        g = cv2.resize(g, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC)
                    rb = BS.read_lines(ocr_once(np.ascontiguousarray(g)),
                                       cursor=((pos[0] - x0) * sc, (pos[1] - y0) * sc))
                    if rb:
                        boss, box = rb
                        bx0, by0, bx1, by1 = (int(v / sc) for v in box)
                        for tier, text in BS.label(boss, self.db, self.db.fmt):
                            lines.append((tier, text, False, "boss"))
                        log.info("[босс] %s", " | ".join(t for _, t, _, _ in lines))
                if not lines:
                    if shown_at:
                        self.q.put(("tab_hide",))
                        shown_at = None
                    continue
                s = mon["height"] / 1080
                cx, cy = x0 + (bx0 + bx1) / 2, y0 + by1 + 30 * s
                region = [int(cx - 260 * s), int(cy - 20 * s), int(520 * s), int((40 + 42 * (len(lines) - 1)) * s)]
                res = [{"x": 260 * s, "y": (20 + 42 * k) * s, "w": 1, "h": 1, "score": 1.0, "badge": True,
                        "name": name, "value": 0.0, "tier": tier, "text": text, "trend": None, "lowconf": False,
                        "defer": False, "mythic": False, "center": True, "silver": silver}
                       for k, (tier, text, silver, name) in enumerate(lines)]
                self.q.put(("tab_show", region, res))
                shown_at = pos
            except Exception:
                log.exception("Таблички")
                sct = None
                time.sleep(1)

    def _copy_check(self):
        """Клавиша «точная проверка»: Ctrl+C в игре → полный текст предмета → та же плашка, что при наведении."""
        try:
            self._copy_check_inner()
        except Exception:
            log.exception("Точная проверка")
        finally:
            self._copy_busy = False

    def _copy_check_inner(self):
        import ctypes
        import clipcheck as CC
        if sys.platform != "win32" or not game_front() or not self.db:
            return
        text = CC.copy_item()
        if not text:
            log.info("[Ctrl+C] игра ничего не скопировала (курсор не на предмете?)")
            return
        lines = self._copy_lines(CC.item_lines(text))
        log.info("[Ctrl+C] %s", " | ".join(t for _, t, _, _ in lines))
        self._copy_show(lines)

    def _copy_lines(self, texts):
        """Строки текста предмета (уже на английском) → строки плашки [(tier, текст, серый, имя)]."""
        import clipcheck as CC
        lines = []
        import tablets as T
        import waystones as WS
        import bosses as BS
        info = T.parse(texts)
        if info:
            ev = T.evaluate(info, self.db)
            lines.append((ev["tier"], T.label(info, ev, self.db.fmt), False, info["type"]))
        if not lines:
            winfo = WS.parse(texts)
            if winfo:
                lines.append(("mid", WS.label(winfo, None, self.db.fmt), True, "waystone"))
                lvl, et = WS.expedition_check(winfo)
                if lvl and self.cfg.get("waystone_exp", True):
                    lines.append(("jackpot" if lvl == 2 else "good", et, False, "exp"))
                bad, dt = WS.danger_check(winfo, self.cfg.get("danger_off", []))
                if bad and self.cfg.get("waystone_danger", True):
                    lines.append(("trash", dt, False, "danger"))
        names = CC.name_lines(texts)
        if not lines:
            import hoverprice as HP
            idx = getattr(self, "_copy_index", None)
            if idx is None or idx[1] is not self.db or idx[2] != self.db.timestamp:
                idx = (HP.NameIndex(self.db.entries), self.db, self.db.timestamp)
                self._copy_index = idx
            e = next((idx[0].match(n) for n in names if idx[0].match(n)), None)
            if e:
                n = CC.stack_size(texts) or 1
                val = e["value"] * n
                t_ = self.cfg.get("tiers", DEFAULT_CONFIG["tiers"])
                c = self.db.to_chaos(val)
                tier = ("jackpot" if val >= t_["jackpot_div"] else "good" if c >= t_["good_chaos"]
                        else "mid" if c >= t_["mid_chaos"] else "trash")
                t = f"{e['name']} — {self.db.fmt(e['value'])}" + (f"  ×{n} = {self.db.fmt(val)}" if n > 1 else "")
                lines.append((tier, t, False, e["name"]))
        if self.cfg.get("bosses", True):
            b = next((BS.match_name(n) for n in names if BS.match_name(n)), None)
            if b:
                lines += [(tier, t, False, "boss") for tier, t in BS.label(b, self.db, self.db.fmt)]
        if not lines:
            log.info("[Ctrl+C] %s — цены нет", names[0] if names else "?")
            lines.append(("trash", tr("{n}: цены нет").format(n=names[0] if names else "?"), True, "none"))
        return lines

    # ---------- поиск табличек в тайнике ----------
    def _stash_menu(self):
        import stashsearch
        import gamelang
        if getattr(self, "_stash", None) is None:
            self._stash = stashsearch.Menu(self.root, self._stash_pick)
        lang = gamelang.current()
        self._stash.warn = None if lang in (None, "en") else \
            tr("Строки поиска английские — в клиенте на другом языке тайник их не найдёт")
        self._stash.toggle()

    def _stash_pick(self, key):
        import stashsearch

        def run():
            text = stashsearch.text_for(key)
            try:
                ok = stashsearch.type_search(text)
            except Exception:
                log.exception("Поиск в тайнике не вписался")
                ok = False
            name = next((n for k, n, _p, _s in stashsearch.PRESETS if k == key), key)
            log.info("Поиск в тайнике: %s → %s", name, "вписан" if ok else "не вышло")
            if not ok:
                self.q.put(("msg", tr("Не получилось вписать поиск — открой игру и тайник и попробуй ещё раз"),
                            "#FF5050", 5))
        threading.Thread(target=run, daemon=True).start()

    def _copy_show(self, lines):
        import ctypes

        class PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        pt = PT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        import mss
        with mss.mss() as sct:
            mon = next((m for m in sct.monitors[1:] if m["left"] <= pt.x < m["left"] + m["width"]
                        and m["top"] <= pt.y < m["top"] + m["height"]), sct.monitors[1])
        sc = mon["height"] / 1080
        cx, cy = pt.x, min(pt.y + 60 * sc, mon["top"] + mon["height"] - (40 + 42 * len(lines)) * sc)
        region = [int(cx - 260 * sc), int(cy - 20 * sc), int(520 * sc), int((40 + 42 * (len(lines) - 1)) * sc)]
        res = [{"x": 260 * sc, "y": (20 + 42 * k) * sc, "w": 1, "h": 1, "score": 1.0, "badge": True,
                "name": name, "value": 0.0, "tier": tier, "text": t, "trend": None, "lowconf": False,
                "defer": False, "mythic": False, "center": True, "silver": silver}
               for k, (tier, t, silver, name) in enumerate(lines)]
        self.q.put(("tab_show", region, res))
        start, t0 = (pt.x, pt.y), time.time()        # убираем, когда курсор ушёл или через 8 секунд
        while time.time() - t0 < 8:
            time.sleep(0.1)
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            if abs(pt.x - start[0]) > 60 or abs(pt.y - start[1]) > 60:
                break
        self.q.put(("tab_hide",))

    def _exp_apply_scroll(self):
        if not getattr(self, "exp_shown", False) or self.shown_hits:
            return
        self.overlay.scroll(getattr(self, "_exp_pos", 0.0) - getattr(self, "_exp_base", 0.0))
        if not self.overlay.visible:                        # строки уехали за край — прочитаем заново
            self.exp_shown = False
            self._exp_force = True

    def _exp_track(self):
        """Следит за прокруткой списка рецептов ~30 раз в секунду (только полоса списка, без распознавания)
        и сдвигает ценники вместе со строками."""
        import mss
        import numpy as np
        import expedition as X
        tracker, last_rect, sct = X.ScrollTracker(), None, None
        self._exp_pos = 0.0
        while True:
            rect = getattr(self, "_exp_rect", None)
            if not rect or self.shown_hits or not self.cfg.get("expedition", True) or not game_front():
                tracker.reset()
                last_rect = None
                time.sleep(0.15)
                continue
            try:
                if rect != last_rect:
                    tracker.reset()
                    last_rect = rect
                if sct is None:
                    sct = mss.mss()
                x, y, w, h = rect
                img = np.ascontiguousarray(np.array(sct.grab({"left": x, "top": y, "width": w, "height": h}))[:, :, :3])
                dy = tracker.step(img)
                if dy is None:
                    tracker.reset()
                    self._exp_moved = time.time()
                    self.q.put(("exp_lost",))
                elif dy:
                    self._exp_pos += dy
                    self._exp_moved = time.time()
                    self.q.put(("exp_scroll",))
            except Exception:
                log.exception("Прокрутка Экспедиции")
                sct = None
                time.sleep(0.5)
            time.sleep(0.03)

    def _grab_screen(self):
        """Весь основной монитор (окно рецептов — у левого края экрана игры)."""
        import mss
        import numpy as np
        with mss.mss() as sct:
            mon = sct.monitors[1]
            return np.ascontiguousarray(np.array(sct.grab(mon))[:, :, :3]), mon["left"], mon["top"]

    def _exp_loop(self):
        """Окно рецептов Экспедиции: нашли — читаем награды и ставим цены справа от строк;
        прокрутили список — читаем заново; закрыли окно — убираем."""
        import cv2
        import numpy as np
        import expedition as X
        import rumours as R
        last_sig, prev_sig, index_key, index = None, None, None, None
        rum_key = rum_sig = None
        while True:
            moving = time.time() - getattr(self, "_exp_moved", 0) < 2.0   # список недавно листали
            time.sleep(0.15 if getattr(self, "_exp_request", False) or moving else 0.7)
            try:
                request = getattr(self, "_exp_request", False)
                if not self.cfg.get("expedition", True) or self.shown_hits or not self.db:
                    if request:
                        self._exp_request = False
                        self.q.put(("manual_ritual",))
                    continue
                always = self.cfg.get("auto_mode") == "always"
                if not (always or request or getattr(self, "exp_shown", False)):
                    continue
                if not request and not game_front():   # сам по себе — только пока игра на переднем плане
                    continue
                pos_snap = getattr(self, "_exp_pos", 0.0)   # положение списка в момент снимка экрана
                screen, mx, my = self._grab_screen()
                panel = X.find_panel(screen)
                if not panel:
                    self._exp_rect = None
                    pop = R.find_popup(screen) if self.cfg.get("rumours", True) else None
                    if pop:                             # окно логбука «Uncharted Waters» — оцениваем слухи
                        if request:
                            self._exp_request = False
                            self._exp_user_hidden = False
                            rum_key = None
                        elif getattr(self, "_exp_user_hidden", False):
                            continue
                        boxes = R.row_boxes(pop, screen.shape)
                        y0, y1 = boxes[0][1], boxes[-1][3]
                        x0, x1 = boxes[0][0], boxes[0][2]
                        sig = cv2.resize(cv2.cvtColor(screen[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), (40, 16),
                                         interpolation=cv2.INTER_AREA).astype(np.int16)
                        key = (int(pop["cx"]) // 4, int(pop["top"]) // 4)
                        if rum_key == key and rum_sig is not None and float(np.abs(sig - rum_sig).mean()) < 3:
                            continue                    # то же окно, те же слухи
                        rum_key, rum_sig = key, sig
                        rows = R.read_rumours(screen, pop)
                        log.info("[слухи] %s", ", ".join(f"{r['key']} {r['rating']}" for r in rows) or "не прочитал")
                        if rows:
                            self.q.put(("exp_results",) + self._rum_results(rows, pop, mx, my) + (pos_snap,))
                        elif getattr(self, "exp_shown", False):
                            self.q.put(("exp_hide",))
                        continue
                    rum_key = rum_sig = None
                    if getattr(self, "exp_shown", False):
                        self.q.put(("exp_hide",))
                    self._exp_user_hidden = False
                    last_sig = prev_sig = None
                    if request:                         # это не Экспедиция — обычный скан ритуала
                        self._exp_request = False
                        self.q.put(("manual_ritual",))
                    continue
                if request:
                    self._exp_request = False
                    self._exp_user_hidden = False
                    last_sig = None
                elif getattr(self, "_exp_user_hidden", False):
                    continue
                lx, ly, lw, lh = X.list_rect(panel, screen.shape)
                self._exp_rect = (int(lx + mx), int(ly + my), int(lw), int(lh))   # для слежения за прокруткой
                if getattr(self, "_exp_force", False):          # ценники спрятаны из-за прокрутки — читаем снова
                    self._exp_force = False
                    last_sig = None
                sig = cv2.resize(cv2.cvtColor(screen[ly:ly + lh, lx:lx + lw], cv2.COLOR_BGR2GRAY),
                                 (max(8, lw // 6), max(8, lh // 6)), interpolation=cv2.INTER_AREA).astype(np.int16)
                stable = prev_sig is not None and prev_sig.shape == sig.shape and \
                    float(np.abs(sig - prev_sig).mean()) < 2.5
                prev_sig = sig
                same = last_sig is not None and last_sig.shape == sig.shape and \
                    float(np.abs(sig - last_sig).mean()) < 2.5
                if same or not (stable or request):
                    continue                            # ничего не поменялось / список ещё листается
                last_sig = sig
                key = (id(self.db), getattr(self.db, "timestamp", None))
                if key != index_key:
                    index, index_key = X.Index(self.db.entries), key
                t0 = time.time()
                rows = X.read_rewards(screen, panel, index)
                for r in rows:                          # где в строке свободное место под ценник
                    r["tx"], r["fx"] = X.row_space(screen, panel, r)
                    r["y"] = X.text_center_y(screen, panel, r)
                log.info("[экспедиция] наград %d, с ценой %d за %.2f c", len(rows),
                         sum(1 for r in rows if r["entry"]), time.time() - t0)
                if not rows:
                    if not X.available():
                        self.q.put(("msg", tr("Окно рецептов вижу, но распознавание текста Windows недоступно"),
                                    "#FFC832", 5))
                    continue
                self.q.put(("exp_results",) + self._exp_results(rows, panel, (lx, ly, lw, lh), mx, my) + (pos_snap,))
            except Exception:
                log.exception("Экспедиция")

    def _rum_results(self, rows, pop, mx, my):
        """Слухи острова: справа от окна — оценка из таблицы и что там, у строки — рамка в цвет оценки."""
        import rumours as R
        s = pop["s"]
        lx = pop["cx"] - 175 * s
        ly = rows[0]["y"] - 40 * s
        bx = pop["cx"] + 182 * s                       # правее рамки окна
        region = [int(lx + mx), int(ly + my), int(bx + 380 * s - lx), int(rows[-1]["y"] + 40 * s - ly)]
        tier_of = lambda rt: "jackpot" if R.rank(rt) <= 1 else "good" if R.rank(rt) <= 3 \
            else "mid" if R.rank(rt) <= 5 else "trash"
        best = min(rows, key=lambda r: R.rank(r["rating"]))
        many_best = sum(1 for r in rows if R.rank(r["rating"]) == R.rank(best["rating"])) > 1
        results = []
        for r in rows:
            is_best = r is best and not many_best and len(rows) > 1
            text = f"{r['rating']}  {r['mods']} · {r['map']}"
            fb, _bad = R.note(r["key"])
            if fb:
                text += " · " + tr(fb)
            results.append({"x": bx - lx, "y": r["y"] - ly, "w": 1, "h": 1, "score": 1.0, "badge": True,
                            "trend": None, "lowconf": False, "defer": False, "mythic": False,
                            "name": r["key"], "value": 0.0, "tier": tier_of(r["rating"]), "best": is_best,
                            "text": ("★ " if is_best else "") + text,
                            "box": (r["x0"] - 12 * s - lx, r["y"] - 18 * s - ly, r["x1"] + 12 * s - lx,
                                    r["y"] + 18 * s - ly)})
        return region, results

    def _exp_results(self, rows, panel, rect, mx, my):
        """Ценники в строках окна рецептов: (область на экране, результаты для оверлея).
        Как в ритуале: у каждой награды с ценой рамка в цвет тира и ценник (на пергаменте слева от текста),
        лучшая — со ★ и переливающейся рамкой; «нет цены» — бледными чернилами. Нет места в строке — справа от окна."""
        import expedition as X
        t = {**DEFAULT_CONFIG["tiers"], **self.cfg.get("tiers", {})}
        s = panel["s"]
        lx, ly, lw, lh = rect
        bx = panel["hx"] + 392 * s                     # запасное место — правее рамки окна
        region = [int(lx + mx), int(ly + my), int(bx + 330 * s - lx), int(lh)]   # длинный текст у «Unique …»
        box_l, box_r = panel["hx"] - 152 * s - lx, panel["hx"] + 343 * s - lx   # полоса строки в окне
        priced = [r for r in rows if r["entry"]]
        best = max(priced, key=lambda r: r["entry"]["value"] * r["count"], default=None)
        results = []
        for r in rows:
            base = {"x": bx - lx, "y": r["y"] - ly, "w": 1, "h": 1, "score": 1.0, "badge": True,
                    "trend": None, "lowconf": False, "defer": False, "mythic": False, "alt_x": bx - lx}
            if r.get("tx") is not None:
                base.update(x=r["tx"] - 9 * s - lx, xmin=r["fx"] + 5 * s - lx)
            if not r["entry"] and r["kind"] == "generic":     # «Unique Ring» — дорогой уник категории и шанс
                g = X.generic_best(r["name"], self.db.entries)
                if g:
                    odds = X.odds_text(g["chance"])
                    price = self.db.fmt(g["value"])
                    results.append({**base, "name": r["name"], "value": 0.0, "tier": "trash", "noprice": True,
                                    "quiet": True, "generic": True, "text": f"{g['name']} {odds} · {price}",
                                    "short": f"{odds} · {price}"})
                    continue
            if not r["entry"]:
                results.append({**base, "name": r["name"], "value": 0.0, "tier": "trash",
                                "text": tr("нет цены"), "noprice": True, "quiet": True})
                continue
            v = r["entry"]["value"] * r["count"]
            c = self.db.to_chaos(v)
            mythic = v >= float(t.get("mythic_div") or 50)
            keep = float(self.cfg.get("exp_keep_div", 1.0) or 0)   # Fubgun: награда от 1 div — карту оставить
            tier = "jackpot" if (v >= t["jackpot_div"] or mythic or (keep and v >= keep)) else \
                "good" if c >= t["good_chaos"] else "mid" if c >= t["mid_chaos"] else "trash"
            text = self.db.fmt(v)                         # за всю стопку: «2x Orb» рядом в той же строке
            is_best = r is best
            if tier == "trash" and self.cfg.get("hide_trash") and not is_best:
                continue                                    # как в ритуале: дешёвое можно не показывать
            if is_best or tier == "jackpot":
                text = "★ " + text
            # как в ритуале: рамка вокруг строки в цвет тира; лучшая награда — переливающаяся рамка
            item = {**base, "name": r["entry"]["name"], "value": v, "tier": tier, "text": text, "mythic": mythic,
                    "best": is_best, "box": (box_l, r["y"] - 17 * s - ly, box_r, r["y"] + 17 * s - ly)}
            results.append(item)
        return region, results

    def _watch_loop(self):
        """Следит за областью.
        1) Окно ритуала закрылось (сетки больше не видно) — сразу убираем цены, в любом режиме.
        2) Картинка изменилась и замерла (реролл, покупка) — пересканируем (если автоскан включён)."""
        prev = None
        while True:
            interval = float(self.cfg.get("auto_interval", 0.25))
            # пока цены на экране — проверяем чаще, чтобы убрать их сразу после закрытия окна
            time.sleep(min(interval, 0.12) if self.shown_hits else interval)
            if not self.cfg.get("ritual", True):      # режим «Ритуал» выключен
                prev = None
                continue
            if not game_front():                       # игра свёрнута / другое окно — ничего не снимаем
                prev = None
                continue
            if not self.overlay.visible and _in_town():   # город / убежище (по журналу игры) — ритуала там нет
                prev = None
                continue
            mode = self.cfg.get("auto_mode", "after_hotkey")
            rescan = mode == "always" or (mode == "after_hotkey" and self.watching)
            if mode == "always" and not self.cfg.get("region") and self.matcher and not self.scan_lock.locked():
                self._find_tick = getattr(self, "_find_tick", 0) + 1
                if self._find_tick % 8 == 0:   # раз в ~2 секунды ищем окно ритуала
                    try:
                        if self._auto_find(quiet=True):
                            self._scan("auto")
                    except Exception:
                        pass
                continue
            grace = time.time() - getattr(self, "_closed_at", 0) < 4
            if (not (rescan or self.overlay.visible or grace) or not self.matcher or not self.cfg.get("region")
                    or self.scan_lock.locked()):
                prev = None
                continue
            try:
                frame, screen_h = self._grab()
            except Exception:
                continue
            exp = self._expected_cell(screen_h)
            if not self.cfg.get("cell_px") or abs(self.cfg["cell_px"] - exp) > exp * 0.12:
                # размер клетки неизвестен или явно неверный — узнаём по сетке, без нажатия клавиш
                g = self._measure_cell(frame, screen_h)
                if not g:
                    continue
                self.cfg["cell_px"] = round(g["cell"], 2)
                self.save()

            if self.shown_hits:
                if not self._window_open(frame):   # окно ритуала закрыли — убираем цены сразу
                    self._closed_at = time.time()
                    self._was_watching = self.watching
                    self.watching = False
                    self.q.put(("auto_hide",))
                    self.need_baseline = True
                    continue
            elif (time.time() - getattr(self, "_closed_at", 0) < 4 and mode != "off"
                  and not self.overlay.visible):
                # цены убраны меньше 4 с назад, а сетка окна снова видна: это была огромная подсказка,
                # а не закрытие окна — находим цены заново без нажатия клавиш
                g = self._measure_cell(frame, screen_h)
                if g:
                    self._closed_at = 0
                    self._remember_grid(g)
                    if not self._is_ritual():                  # закрыли ритуал и открыли торговца
                        self._window_seen = True
                        continue
                    self.watching = getattr(self, "_was_watching", False) or mode == "always"
                    self._scan("auto")
                    continue

            if not rescan:
                continue
            small = self._small(frame)
            mask = self._compare_mask(small.shape)     # только клетки сетки, без наших рамок и ценников
            stable = self._cell_diff(small, prev, mask) < 3.0   # картинка замерла (анимация реролла закончилась)
            prev = small
            # Страховка: окно явно изменилось, но так и не «замерло» за 1.5 с (что-то всё время
            # шевелится) — сканируем всё равно, иначе старые цены висят после реролла.
            changed = self.last_frame is not None and self._cell_diff(small, self.last_frame, mask) >= 8.0
            if changed and not stable:
                self._unstable_since = getattr(self, "_unstable_since", 0) or time.time()
                if time.time() - self._unstable_since >= 1.5:
                    stable = True
            else:
                self._unstable_since = 0
            if mode == "always" and not self.shown_hits:
                # Режим «Всегда»: окно ритуала только что появилось — сканируем сами, без клавиш
                g = self._measure_cell(frame, screen_h)
                if not g:                                 # окна нет — просто играем
                    self._window_seen = self._user_hidden = False
                    self._foreign = False
                    self.last_frame = small
                    self._grid_since = 0
                    continue
                self._remember_grid(g)
                # окно только что появилось: ждём, пока замрёт, но не дольше 1.5 с
                self._grid_since = getattr(self, "_grid_since", 0) or time.time()
                settled = stable or time.time() - self._grid_since >= 1.5
                if not self._window_seen and settled and not self._user_hidden:
                    # сетка есть, но чья? торговец и тайник выглядят так же — проверяем метки ритуала
                    if not self._is_ritual():
                        self._window_seen = True               # это не ритуал — пока окно открыто, не трогаем
                        self._foreign = True
                        self.last_frame = small
                        continue
                    self._window_seen = True
                    self._foreign = False
                    self.need_baseline = False
                    self._scan("auto")
                    continue
            if mode == "always" and not self.shown_hits and getattr(self, "_foreign", False):
                # открыт тайник / торговец с такой же сеткой: не сканируем на каждое изменение в нём.
                # Окно сильно поменялось и замерло — вдруг вместо него уже ритуал: проверяем метки ещё раз
                if (stable and self.last_frame is not None
                        and self._cell_diff(small, self.last_frame, mask) >= 8.0):
                    self.last_frame = small
                    if self._is_ritual():
                        self._foreign = False
                        self.need_baseline = False
                        self._scan("auto")
                continue
            hovering = self._cursor_over_item(small)
            if (changed and self.shown_hits and not hovering and not self.need_baseline
                    and not getattr(self, "_stale", False)):
                self.q.put(("stale",))
            if not stable:
                continue
            if hovering:
                # Курсор над сеткой: игра показывает подсказку предмета и закрывает ею часть окна.
                # Скан в этот момент «теряет» закрытые вещи и находит ложные — ждём, пока курсор уйдёт
                continue
            if self.need_baseline:                    # запоминаем кадр, ничего не сканируя
                self.last_frame, self.need_baseline = small, False
                continue
            if self._cell_diff(small, self.last_frame, mask) < 8.0:
                continue                               # ни одна клетка не поменялась с прошлого скана
            if not self.shown_hits:
                # окно ритуала закрыто (сетки не видно) — тяжёлый скан не запускаем, просто играем
                if not self._measure_cell(frame, screen_h):
                    self.last_frame = small
                    continue
                # сетка есть, но цен на экране нет: перед сканом ещё раз убеждаемся, что это ритуал,
                # а не тайник или торговец (у них такая же сетка)
                if not self._is_ritual():
                    self._foreign = True
                    self.last_frame = small
                    continue
            self._scan("auto")

    def _cursor_over_region(self):
        """Курсор над окном ритуала (там игра показывает подсказку предмета)."""
        reg = self.cfg.get("region")
        if not reg or sys.platform != "win32":
            return False
        try:
            class PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            pt = PT()
            if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return False
            x, y, w, h = reg
            g = getattr(self, "_grid_geom", None)
            if g:                                  # только сама сетка 12×10, без кнопки реролла сверху
                gx, gy, c = g
                x, y, w, h = x + gx, y + gy, 12 * c, 10 * c
            return x <= pt.x < x + w and y <= pt.y < y + h
        except Exception:
            return False

    CELL_PER_HEIGHT = 52.66 / 1080      # клетка окна ритуала занимает ~4.9% высоты экрана

    def _expected_cell(self, screen_h):
        return screen_h * self.CELL_PER_HEIGHT

    def _measure_cell(self, frame, screen_h):
        """Сетка окна ритуала с проверкой размера клетки. Размер клетки задан разрешением экрана,
        поэтому всегда ищем от него, а не от прошлого значения: иначе замер на кадре без окна
        (игровой мир) «уводил» размер всё дальше — 52 → 48 → 42 → 35 → 26 px."""
        exp = self._expected_cell(screen_h)
        g = self.matcher.grid(frame, exp)
        if g and g["strength"] >= 0.2 and abs(g["cell"] - exp) <= exp * 0.12:
            return g
        return None

    def _window_open(self, frame):
        """Открыто ли ещё окно ритуала. Два признака, хватает любого:
        1) хотя бы один показанный предмет всё ещё на своём месте — подсказка игры не закрывает все сразу,
           а после закрытия окна пропадают все;
        2) видна сетка пустых клеток справа от предметов (там нет наших рамок)."""
        import cv2
        import numpy as np
        hits = self.shown_hits or []
        snap = self.last_snapshot
        if hits and snap is not None and snap["frame"].shape == frame.shape:
            ref = snap["frame"]
            for r in hits:
                # середина предмета: рамки оверлея по краям, ценник внизу — их не трогаем
                x0, x1 = r["x"] + r["w"] // 4, r["x"] + r["w"] * 3 // 4
                y0, y1 = r["y"] + r["h"] // 5, r["y"] + r["h"] * 3 // 5
                a, b = ref[y0:y1, x0:x1], frame[y0:y1, x0:x1]
                if a.size < 64 or a.shape != b.shape:
                    continue
                ga = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (16, 16),
                                interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
                gb = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (16, 16),
                                interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
                if ga.std() < 8:            # почти однотонный кусок — по нему ничего не понять
                    continue
                # тот же рисунок (корреляция) и та же яркость — предмет на месте
                corr = float(np.corrcoef(ga, gb)[0, 1]) if gb.std() > 1 else 0.0
                if corr > 0.85 and float(np.abs(ga - gb).mean()) < 20:
                    return True
        cell = self.cfg["cell_px"]
        sub = frame
        if hits:
            right = max(r["x"] + r["w"] for r in hits) + 4
            if frame.shape[1] - right >= cell * 4:
                sub = np.ascontiguousarray(frame[:, right:])
        g = self.matcher.grid(sub, cell)
        return bool(g and g["strength"] >= 0.2)

    # ---------- скан ----------
    def _scan(self, source):
        if not self.scan_lock.acquire(blocking=False):
            return
        self._peeked = False
        self._discarded = False
        self._hover_noprice = []
        try:
            if source in ("manual", "debug"):
                time.sleep(0.08)  # оверлей успевает исчезнуть
            if not self.cfg.get("region"):
                if not self._auto_find(quiet=True):
                    if source != "auto":
                        self.q.put(("msg", tr("Окно ритуала не найдено на экране. Открой награду или выбери "
                                           "область вручную"), "#FFC832", 5))
                    return
            frame, screen_h = self._grab_clean()
            t0 = time.time()

            # Размер клеток и их положение — по линиям сетки окна ритуала
            dunknown = []                          # отложенные вещи без цены
            unknown = []                           # занятые клетки, которые не узнал ни один проход
            grid = self._measure_cell(frame, screen_h)
            if grid:
                cell = grid["cell"]
                if abs(cell - (self.cfg.get("cell_px") or 0)) > 0.5:
                    self.cfg["cell_px"] = round(cell, 2)
                    self.save()
                    log.info("Размер клетки: %.1f px", cell)
            else:
                # сетки не видно: окно сдвинулось / сменилось разрешение — пробуем найти его заново
                if source != "auto" and self._auto_find(quiet=True):
                    frame, screen_h = self._grab()
                    grid = self._measure_cell(frame, screen_h)
                if grid:
                    cell = grid["cell"]
                    self.cfg["cell_px"] = round(cell, 2)
                    self.save()
                else:
                    grid, cell = None, self.cfg.get("cell_px")
                if grid:
                    pass
                elif source == "auto" or not cell:
                    # сетки не видно — окно ритуала закрыто или область выбрана неверно
                    if source != "auto":
                        self.q.put(("msg", tr("Не вижу сетку окна ритуала. Открой награду или выбери "
                                           "область заново"), "#FFC832", 5))
                        return
                    hits = []
                    cell = None
            if grid:
                self._remember_grid(grid)
            if cell and grid and not self.shown_hits and self.cfg.get("scan_status", True):
                self.q.put(("scan_status",))       # сразу видно, что программа работает
            st = {"сетка": time.time() - t0}              # сколько занял каждый этап — видно в журнале
            ts = time.time()

            def lap(name):
                nonlocal ts
                st[name] = st.get(name, 0.0) + time.time() - ts
                ts = time.time()
            if cell:
                hits = self.matcher.scan(frame, cell, self.cfg.get("match_threshold", 0.8), grid=grid)
                lap("поиск")
                if grid:  # предметы под курсором / рамкой выделения
                    # автоскан идёт, только когда курсора над сеткой нет: закрытых вещей мало, а незнакомые
                    # базы без цены впустую съедали секунды — даём этому этапу не больше 0.25 с (F6 — без предела)
                    hits += self.matcher.find_occluded(frame, grid, hits,
                                                       budget=0.25 if source == "auto" else None)
                    lap("закрытые")
                    hits = self.matcher.refine_small(frame, hits, grid)  # похожие омены / свитки
                    # омены одной картинки различаются только мерцающими искрами: ещё пара взглядов
                    for _ in range(5):
                        if not any(h.get("_tint") and h.get("alt") for h in hits):
                            break
                        time.sleep(0.1)
                        try:
                            more, _sh = self._grab_clean()
                        except Exception:
                            break
                        if more.shape != frame.shape or not self.matcher.retint(more, hits):
                            break
                    for h in hits:
                        h.pop("_tint", None)
                    lap("уточнение")
                    hits += self.matcher.find_leftovers(frame, grid, hits)  # добор: красный фон, блёклые, кольца/амулеты
                    lap("добор")
                    # отложенные предметы: вся вещь в одной клетке, серая, со знаком ритуала в углу
                    dfound, dunknown = self.matcher.find_deferred(frame, grid, hits)
                    hits += dfound
                    hits = self.matcher.drop_fragments(frame, grid, hits)
                    unknown = list(getattr(self.matcher, "last_unknown", []))
                    lap("отложенные")
                if self.cfg.get("read_stacks", True):
                    self._read_stacks(frame, hits, cell)
                    lap("стопки")
                self._read_tiers(frame, hits)
                lap("орбы I/II/III")
            if source == "debug":
                self._dump_debug(frame, grid, cell, hits)
            if cell and grid:
                hits = self._merge_hover(frame, hits)
            self.last_frame = self._small(frame)
            self._mark_unaffordable(frame, hits)
            lap("прочее")
            if grid and hits:
                self._remember_grid(grid, hits)
            results, total, best = self._price(hits)
            for box, name in getattr(self, "_hover_noprice", []):   # по подсказке: такой вещи нет в ценах
                results.append(self._noprice_result(box, name))
            for u in dunknown:          # отложенная вещь без цены на poe.ninja (например, редкая) — тоже видно
                results.append({"x": u["x"], "y": u["y"], "w": u["w"], "h": u["h"], "score": 1.0,
                                "name": tr("Отложенный предмет"), "value": 0.0, "tier": "trash",
                                "text": tr("отложен"), "trend": None, "lowconf": False, "defer": False,
                                "mythic": False, "silver": True})
            if self.cfg.get("mark_unknown", False):
                taken = [(r["x"], r["y"], r["w"], r["h"]) for r in results]
                for u in unknown:       # вещь видна, но не узнана: серая рамка — наведи курсор, цена по названию
                    cx, cy = u["x"] + u["w"] / 2, u["y"] + u["h"] / 2
                    if any(x <= cx <= x + w and y <= cy <= y + h for x, y, w, h in taken):
                        continue
                    results.append({"x": u["x"], "y": u["y"], "w": u["w"], "h": u["h"], "score": 0.0,
                                    "name": tr("Не узнан"), "value": 0.0, "tier": "trash",
                                    "text": tr("наведи ?"), "trend": None, "lowconf": False, "defer": False,
                                    "mythic": False, "silver": True, "unknown": True})
            log.info("[%s] найдено %d предметов за %.2f c (%s)", source, len(results), time.time() - t0,
                     ", ".join(f"{k} {v:.2f}" for k, v in st.items() if v >= 0.01))
            if grid:
                self._keep_recent(frame, grid, results, source, time.time() - t0)
            if source == "auto" and results:
                # Пока шёл скан (секунды), окно могло смениться: реролл, покупка. Цены от старого кадра
                # на новых вещах хуже, чем никаких — проверяем, что на экране всё ещё то же, что сканировали
                try:
                    now = self._grab()[0]
                except Exception:
                    now = None
                streak = getattr(self, "_discard_streak", 0)
                if now is not None and now.shape == frame.shape and streak < 2:
                    small = self._small(now)
                    mask = self._compare_mask(small.shape)
                    if self._cell_diff(small, self.last_frame, mask) >= 8.0:
                        log.info("[auto] окно поменялось во время скана — результат не показываю, пересканирую")
                        self._discarded = True
                        self._discard_streak = streak + 1
                        return
                self._discard_streak = 0     # если в окне всё время что-то шевелится — третий раз покажем как есть

            if not results:
                self.empty_streak += 1
                if source in ("manual", "debug"):
                    self.q.put(("msg", tr("Предметы с ценой не найдены (обычные вещи без цены не "
                                       "подписываются)"), "#FFC832", 4))
                elif self.empty_streak >= 2 and (self.shown_hits or self.watching):
                    # окно ритуала закрыто — убираем цены и перестаём следить
                    self.watching = False
                    self.q.put(("auto_hide",))
                return
            self.empty_streak = 0

            # (смотрим на запомненные цены, а не на видимость: перед сканом оверлей мог спрятаться на миг)
            if (source == "auto" and self.shown_hits and self._is_subset(results, self.shown_hits)
                    and not self._items_removed(frame, results)):
                # Часть предметов закрыта подсказкой при наведении — оставляем старые цены
                return

            for r in sorted(results, key=lambda r: -r["value"]):
                log.info("  %-40s %10s  (%.2f)", r["name"], r["text"], r["score"])
            # Плашка под окном — только когда есть что сделать: дорогая вещь не по карману — отложи
            defer = max((r for r in results if r.get("defer")), key=lambda r: r["value"], default=None)
            summary = None
            if defer:
                price = defer["text"].replace("⏳", "").replace("★", "").strip()
                more = sum(1 for r in results if r.get("defer")) - 1
                # Две строки: крупно «ОТЛОЖИ», под ним мелко — что и почему (длинное название сокращается)
                summary = {"kind": "defer", "title": tr("ОТЛОЖИ"), "name": defer["name"], "price": price,
                           "reason": tr("мало трибьюта"),
                           "more": tr("и ещё {n}").format(n=more) if more > 0 else "",
                           "text": tr("Отложи: {name} — {price} (мало трибьюта)").format(name=defer["name"], price=price)}
            self.q.put(("results", results, summary, source))
            self.last_snapshot = {"frame": frame, "results": results, "total": total, "best": best,
                                  "t": time.time()}
            self.q.put(("snapshot",))
            if not self.overlay.capture_safe:
                self.need_baseline = True  # оверлей виден на скринах — новый эталон после показа
        except Exception as e:
            log.exception("Ошибка сканирования")
            if source != "auto":
                self.q.put(("msg", tr("Ошибка: {e}").format(e=e), "#FF5050", 6))
        finally:
            self.q.put(("scan_status_clear",))      # цен нет — плашку «Считаю цены…» убираем
            if self._peeked:
                # оверлей виден на скриншотах: следующий эталон для автоскана снимаем уже с ним,
                # иначе каждый кадр «отличается» от чистого и скан крутится по кругу
                self.need_baseline = True
            self.scan_lock.release()

    def _read_stacks(self, frame, hits, cell):
        """Число в стопке у валюты, оменов и т.п. (у уников стопок не бывает)."""
        import hashlib
        import stack
        cache = self.__dict__.setdefault("_stack_cache", {})
        for h in hits:
            if h["entry"].get("kind") != "exchange" or h["w"] > cell * 1.4 or h["h"] > cell * 1.4:
                continue
            c = frame[max(0, h["y"]):h["y"] + h["h"], max(0, h["x"]):h["x"] + h["w"]]
            corner = c[: max(4, int(c.shape[0] * 0.36)), : max(4, int(c.shape[1] * 0.62))]
            key = hashlib.md5(corner.tobytes()).hexdigest()
            if key not in cache:
                cache[key] = stack.read_count(c)
                if len(cache) > 500:
                    cache.clear()
            if cache[key]:
                h["count"] = cache[key]

    def _read_tiers(self, frame, hits):
        """Chaos / Greater / Perfect (и Exalted, Regal): картинка одна, игра пишет внизу I / II / III.
        Нашли цифру — ставим цену именно этого орба вместо диапазона «?»."""
        import tiermark
        for h in hits:
            tiers = h["entry"].get("tiers")
            if not tiers:
                continue
            c = frame[max(0, h["y"]):h["y"] + h["h"], max(0, h["x"]):h["x"] + h["w"]]
            n = tiermark.count(c)
            h["tier_mark"] = n
            e = tiers.get(n) or tiers.get(str(n)) if n else None
            if e:
                h["entry"] = {**e, "_art": h["entry"].get("_art")}

    def _remember_grid(self, grid, hits=None):
        """Где внутри области лежит сетка 12×10 (левый край, верх, клетка) — по ней надпись под окном
        ставится ровно по центру над кнопкой «Offer tribute». Линии сетки известны с точностью до клетки;
        окно ритуала всегда 12×10, поэтому сетку ставим по центру области (автопоиск так её и выделяет),
        а найденные предметы только поправляют: ни один не может торчать за край сетки.
        (Самый левый/верхний предмет не годится как край: обычные вещи без цены не распознаются.)"""
        region = self.cfg.get("region")
        if not grid or not region:
            return
        c = grid["cell"]

        def edge(off, size, n, starts, ends):
            e = off + round(((size - n * c) / 2 - off) / c) * c
            if starts and min(starts) < e - c * 0.5:          # предмет выше/левее сетки — сдвигаем
                e -= round((e - min(starts)) / c) * c
            if ends and max(ends) > e + n * c + c * 0.5:      # предмет ниже/правее — сдвигаем
                e += round((max(ends) - (e + n * c)) / c) * c
            return e
        hits = hits or []
        gx = edge(grid["ox"], region[2], 12, [h["x"] for h in hits], [h["x"] + h["w"] for h in hits])
        gy = edge(grid["oy"], region[3], 10, [h["y"] for h in hits], [h["y"] + h["h"] for h in hits])
        self._grid_geom = (round(gx, 1), round(gy, 1), round(c, 2))

    def _is_ritual(self):
        """Окно с сеткой — точно окно ритуала, а не торговец («Buy or Sell»), тайник и т.п. с такой же
        сеткой? Снимаем полоску экрана над сеткой и ищем там метки ритуала (реролл, замок, череп)."""
        import mss
        import numpy as np
        import finder
        geom, region = getattr(self, "_grid_geom", None), self.cfg.get("region")
        if not geom or not region:
            return False
        gx, gy, c = geom
        s = c / finder.CELL
        ax, ay = region[0] + gx, region[1] + gy               # левый верх сетки на экране
        # шапка окна: метки ~1.5 клетки над сеткой; снимаем с запасом в клетку во все стороны,
        # чтобы найти их, даже если сетка известна со сдвигом на клетку
        left, top = int(ax - 2 * c), int(ay - 4.2 * c)
        w, h = int(16 * c), int(5.6 * c)
        try:
            with mss.mss() as sct:
                mon = sct.monitors[0]
                left, top = max(mon["left"], left), max(mon["top"], top)
                shot = np.array(sct.grab({"left": left, "top": top, "width": w, "height": h}))[:, :, :3]
        except Exception:
            log.exception("Не удалось снять шапку окна")
            return True                                        # не мешаем работать, если снимок не вышел
        ok, x, y = finder.confirm(np.ascontiguousarray(shot), ax - left, ay - top, s)
        if ok:   # метки показали, что сетка сдвинута на клетку (область с запасом) — поправляем на целые клетки
            sx, sy = round((x + left - ax) / c), round((y + top - ay) / c)
            if sx or sy:
                self._grid_geom = (round(gx + sx * c, 1), round(gy + sy * c, 1), c)
        return ok

    def _cfg_with_grid(self):
        cfg = dict(self.cfg)
        cfg["_grid"] = getattr(self, "_grid_geom", None)
        return cfg

    @staticmethod
    def _mark_unaffordable(frame, hits):
        """Красный фон клетки = на предмет не хватает трибьюта. Обычный фон тёмно-синий (~2,2,25),
        красный (~38,2,2) — смотрим узкую рамку по краю предмета, где нет самой картинки."""
        import numpy as np
        for h in hits:
            x, y, w, hh = int(h["x"]), int(h["y"]), int(h["w"]), int(h["h"])
            a = frame[max(0, y):y + hh, max(0, x):x + w]
            if a.shape[0] < 12 or a.shape[1] < 12:
                continue
            ring = np.concatenate([a[3:6].reshape(-1, 3), a[-6:-3].reshape(-1, 3),
                                   a[:, 3:6].reshape(-1, 3), a[:, -6:-3].reshape(-1, 3)])
            b, g, r = np.median(ring, 0)
            h["red"] = bool(r >= 18 and r > 3 * max(b, 1) and r > 3 * max(g, 1))

    def _keep_recent(self, frame, grid, results, source, secs):
        """Последние 8 сканов (картинка окна ритуала + что найдено) — в debug/recent. Если цены встали
        неверно, по ним видно, что было на экране в момент скана, без повторения. Только окно ритуала,
        только на этом компьютере; старые снимки удаляются сами."""
        try:
            import cv2
            d = APP_DIR / "debug" / "recent"
            d.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            cv2.imwrite(str(d / f"{stamp}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
            lines = [f"{source} {secs:.2f}s grid={grid}"]
            lines += [f"{r.get('score', 0):.3f} {r['name']} {r['text']} at {r['x']},{r['y']} {r['w']}x{r['h']}"
                      + (" ?" if r.get("lowconf") else "") for r in results]
            (d / f"{stamp}.txt").write_text("\n".join(lines), "utf-8")
            old = sorted(d.glob("*.jpg"))[:-8]
            for f in old:
                f.unlink(missing_ok=True)
                f.with_suffix(".txt").unlink(missing_ok=True)
        except Exception:
            log.exception("Снимок скана не сохранился")

    def _dump_debug(self, frame, grid, cell, hits):
        """Alt+D: сохраняет скриншот области, разметку и список совпадений в папку debug/."""
        import cv2
        d = APP_DIR / "debug"
        d.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        cv2.imwrite(str(d / f"{stamp}_raw.png"), frame)
        ann = frame.copy()
        lines = [f"region={self.cfg['region']} cell={cell} grid={grid}"]
        near = self.matcher.scan(frame, cell, 0.6, grid=grid) if cell else []
        for h in near:
            ok = h["score"] >= self.cfg.get("match_threshold", 0.8)
            col = (80, 220, 50) if ok else (60, 60, 230)
            cv2.rectangle(ann, (h["x"], h["y"]), (h["x"] + h["w"], h["y"] + h["h"]), col, 2)
            cv2.putText(ann, f"{h['score']:.2f}", (h["x"] + 2, h["y"] + 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1, cv2.LINE_AA)
            lines.append(f"{'OK ' if ok else '-- '}{h['score']:.3f} {h['entry']['name']} "
                         f"[{h['entry']['category']}] at {h['x']},{h['y']} {h['w']}x{h['h']}")
        cv2.imwrite(str(d / f"{stamp}_marked.png"), ann)
        for n, h in enumerate(x for x in hits if x["entry"].get("kind") == "exchange"):  # углы с числом стопки
            c = frame[max(0, h["y"]):h["y"] + h["h"], max(0, h["x"]):h["x"] + h["w"]]
            cv2.imwrite(str(d / f"{stamp}_stack{n}_{h.get('count') or 1}.png"),
                        c[: max(4, int(c.shape[0] * 0.36)), : max(4, int(c.shape[1] * 0.62))])
        for n, h in enumerate(x for x in hits if x["entry"].get("tiers") or "tier_mark" in x):  # цифра I/II/III
            c = frame[max(0, h["y"]):h["y"] + h["h"], max(0, h["x"]):h["x"] + h["w"]]
            cv2.imwrite(str(d / f"{stamp}_tier{n}_{h.get('tier_mark')}.png"), c)
        (d / f"{stamp}_hits.txt").write_text("\n".join(lines), "utf-8")
        log.info("Отладка сохранена: debug/%s_*", stamp)

    def _items_removed(self, frame, new):
        """Пропавший предмет купили (на его месте теперь пустые клетки), а не закрыли подсказкой.
        Раньше считали «тёмное место = пусто», но подсказка игры тоже тёмная — и цены пропадали,
        стоило навести мышь. Теперь клетки на месте предмета сравниваем с пустой клеткой этого же окна."""
        empty = self._empty_cell(frame)
        for o in self.shown_hits:
            if any(n["name"] == o["name"] and abs(n["x"] - o["x"]) < o["w"] / 2
                   and abs(n["y"] - o["y"]) < o["h"] / 2 for n in new):
                continue
            if empty is None:
                area = frame[o["y"] + 6:o["y"] + o["h"] - 6, o["x"] + 6:o["x"] + o["w"] - 6]
                if area.size and float(area.mean()) < 8:
                    return True
                continue
            if self._looks_empty(frame, o, empty):
                return True
        return False

    def _empty_cell(self, frame):
        """Как выглядит пустая клетка в этом окне: медиана по всем клеткам сетки
        (пустых почти всегда большинство)."""
        import cv2
        import numpy as np
        geom = getattr(self, "_grid_geom", None)
        if not geom:
            return None
        gx, gy, c = geom
        n = int(round(c))
        tiles = []
        for j in range(10):
            for i in range(12):
                x, y = int(round(gx + i * c)), int(round(gy + j * c))
                t = frame[y:y + n, x:x + n]
                if t.shape[:2] == (n, n):
                    tiles.append(cv2.cvtColor(t, cv2.COLOR_BGR2GRAY))
        if len(tiles) < 40:
            return None
        return np.median(np.stack(tiles), 0).astype(np.float32)

    def _looks_empty(self, frame, o, empty):
        """Все клетки на месте предмета похожи на пустую клетку."""
        import cv2
        import numpy as np
        gx, gy, c = self._grid_geom
        n = empty.shape[0]
        i0, j0 = round((o["x"] - gx) / c), round((o["y"] - gy) / c)
        cw, ch = max(1, round(o["w"] / c)), max(1, round(o["h"] / c))
        e = empty.ravel() - empty.mean()
        for j in range(j0, j0 + ch):
            for i in range(i0, i0 + cw):
                x, y = int(round(gx + i * c)), int(round(gy + j * c))
                t = frame[y:y + n, x:x + n]
                if t.shape[:2] != (n, n):
                    return False
                g = cv2.cvtColor(t, cv2.COLOR_BGR2GRAY).astype(np.float32)
                v = g.ravel() - g.mean()
                corr = float(v @ e / (np.linalg.norm(v) * np.linalg.norm(e) + 1e-6))
                diff = float(np.abs(g - empty).mean())
                # почти точное совпадение — пусто; при небольшой разнице нужен ещё и тот же узор клетки
                # (у ровных тёмных клеток узор слабый, и корреляция по нему ненадёжна)
                if not (diff <= 6 or (diff <= 10 and corr >= 0.5)):
                    return False
        return True

    @staticmethod
    def _is_subset(new, old):
        if not old:
            return False
        for n in new:
            if not any(o["name"] == n["name"] and abs(o["x"] - n["x"]) < n["w"] / 2
                       and abs(o["y"] - n["y"]) < n["h"] / 2 for o in old):
                return False
        return True

    def _price(self, hits):
        t = {**DEFAULT_CONFIG["tiers"], **self.cfg.get("tiers", {})}
        results, total, best = [], 0.0, None
        for hit in hits:
            e = hit["entry"]
            if hit.get("alt"):  # два похожих предмета — диапазон по обоим, цвет по дешёвому
                a = hit["alt"]
                e = {**e, "name": f"{e['name']} / {a['name']}", "ambiguous": True,
                     "value": min(e["value"], a["value"]), "min": min(e["min"], a["min"]),
                     "max": max(e["max"], a["max"]), "trend": None}
            n = hit.get("count") or 1
            v = e["value"] * n                       # цена всей стопки
            c = self.db.to_chaos(v)
            mythic = v >= float(t.get("mythic_div") or 50)   # реальный джекпот: переливающаяся рамка
            if v >= t["jackpot_div"] or mythic:
                tier = "jackpot"
            elif c >= t["good_chaos"]:
                tier = "good"
            elif c >= t["mid_chaos"]:
                tier = "mid"
            else:
                tier = "trash"
            text = self.db.fmt(v)
            compact = self.cfg.get("compact_mode")
            if not compact and (e.get("ambiguous") or (e["max"] > e["min"] * 2 and e["max"] - e["min"] > 0.05)):
                text = f"{self.db.fmt(e['min'] * n)}–{self.db.fmt(e['max'] * n)}"
            if n > 1:
                text = f"×{n} {text}"
            if e.get("ambiguous") and not compact:
                text += " ?"  # одинаковая картинка у нескольких предметов — наведи и проверь
            if tier == "jackpot" and not compact:
                text = "★ " + text
            # красный фон — на предмет не хватает трибьюта: дорогую вещь лучше отложить, чем потерять при реролле
            defer = bool(hit.get("red")) and tier in ("jackpot", "good") and self.cfg.get("defer_hint", True)
            if defer:
                text = "⏳ " + text.replace("★ ", "")
            if tier == "trash" and self.cfg.get("hide_trash"):
                total += v
                continue
            trend = e.get("trend")
            r = {**{k: hit[k] for k in ("x", "y", "w", "h", "score")},
                 "name": e["name"], "value": v, "tier": tier, "text": text,
                 "trend": trend if trend is not None and abs(trend) >= 15 else None,
                 "lowconf": (e.get("kind") == "unique" and e.get("listings") is not None and e["listings"] < 5)
                            or bool(hit.get("rescue")) or bool(hit.get("guess"))   # узнан «по лучшему из всех» — с «?»
                            or (tier == "jackpot" and hit.get("score", 1.0) < 0.88),   # дорого, но не уверен
                 "defer": defer, "mythic": mythic, "deferred": bool(hit.get("deferred"))}
            results.append(r)
            total += v
            if not best or v > best["value"]:
                best = r
        return results, total, best

    def run(self):
        self.root.mainloop()


def _port_busy() -> bool:
    import socket
    try:
        socket.create_connection(("127.0.0.1", IPC_PORT), timeout=0.3).close()
        return True
    except OSError:
        return False


if __name__ == "__main__":
    if "--selftest" in sys.argv:  # самопроверка без окна (используется версией-.exe)
        import selftest
        selftest.main()
        os._exit(0)
    if "--after-update" in sys.argv:  # ждём, пока старая версия закроется
        for _ in range(40):
            if not _port_busy():
                break
            time.sleep(0.25)
    if already_running():
        import i18n
        i18n.set_language(load_config().get("language", "auto"))
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, tr("Прайс-чекер уже запущен — смотри иконку возле часов."),
                                             "Exile Appraiser", 0x40)
        sys.exit(0)
    App().run()
    import os
    os._exit(0)  # не ждём фоновые загрузки — программа закрывается сразу
