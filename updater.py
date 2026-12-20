"""Обновления с GitHub Releases — только с проверкой подписи.

Как защищено:
- Каждый релиз — архив poe2_ritual_pricer.zip + подпись poe2_ritual_pricer.zip.sig (Ed25519).
- Подпись проверяется открытым ключом update_key.pub, который УЖЕ лежит в установленной программе.
  Закрытый ключ хранится только у автора (вне репозитория). Даже если взломают GitHub-аккаунт
  или подменят файл по дороге, без закрытого ключа фальшивое обновление не установится.
- Скачивание только по HTTPS и только с доменов GitHub, размер ограничен.
- Из архива берутся только файлы программы: никаких путей наружу (zip-slip), никаких .exe/.dll,
  config.json, кэш, лог и отладка пользователя не трогаются.
- Перед заменой старые файлы копируются в backup/<версия>/ — можно откатиться.

Версия-.exe (установщик) обновляется так же надёжно: установщик собирает GitHub, автор скачивает его
и подписывает тем же ключом (release_3_sign_setup.bat). Программа ставит новый установщик тихо,
только если его подпись совпала. Нет подписи — открывает страницу релиза, ничего не запуская.
"""
import base64
import io
import json
import logging
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import requests

log = logging.getLogger("updater")

from paths import FROZEN, RES_DIR, SRC_DIR

APP_DIR = SRC_DIR
ASSET = "poe2_ritual_pricer.zip"
ALLOWED_HOSTS = {"api.github.com", "github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com", "codeload.github.com"}
MAX_SIZE = 50 * 1024 * 1024
MAX_SETUP = 400 * 1024 * 1024      # установщик со всеми библиотеками заметно больше архива
SETUP_RE = re.compile(r"^PoE2RitualPricer-Setup-[\d.]+\.exe$")
# Какие файлы можно заменить обновлением (всё остальное в архиве игнорируется)
ALLOWED_FILES = re.compile(r"^[\w\-]+\.(py|bat|md|txt|png)$|^VERSION$|^update_key\.pub$|^LICENSE$|^tablets_market_default\.json$")
NEVER_TOUCH = {"config.json", "app.log", "selftest_report.txt"}
REPO_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")
HEADERS = {"User-Agent": "PoE2RitualPricer-updater", "Accept": "application/vnd.github+json"}


class UpdateError(Exception):
    pass


def local_version() -> str:
    try:
        return (RES_DIR / "VERSION").read_text("utf-8").strip()
    except OSError:
        return "0.0.0"


def _vtuple(v: str):
    nums = re.findall(r"\d+", v)
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def _get(url: str, stream=False, limit=MAX_SIZE):
    host = urlparse(url).hostname or ""
    if urlparse(url).scheme != "https" or host not in ALLOWED_HOSTS:
        raise UpdateError(f"Запрещённый адрес загрузки: {host}")
    r = requests.get(url, headers=HEADERS, timeout=30, stream=True, allow_redirects=True)
    final = urlparse(r.url).hostname or ""
    if urlparse(r.url).scheme != "https" or final not in ALLOWED_HOSTS:
        raise UpdateError(f"Перенаправление на чужой адрес: {final}")
    r.raise_for_status()
    data = io.BytesIO()
    for chunk in r.iter_content(65536):
        data.write(chunk)
        if data.tell() > limit:
            raise UpdateError("Файл обновления слишком большой")
    return data.getvalue()


def check(repo: str) -> dict | None:
    """Возвращает {version, notes, zip_url, sig_url} если на GitHub есть версия новее, иначе None."""
    repo = (repo or "").strip()
    if not REPO_RE.match(repo):
        raise UpdateError("Укажи репозиторий в виде владелец/название, например username/poe2-ritual-pricer")
    info = json.loads(_get(f"https://api.github.com/repos/{repo}/releases/latest"))
    tag = info.get("tag_name", "")
    if _vtuple(tag) <= _vtuple(local_version()):
        return None
    assets = {a["name"]: a["browser_download_url"] for a in info.get("assets", [])}
    if not FROZEN and (ASSET not in assets or ASSET + ".sig" not in assets):
        raise UpdateError(f"В релизе {tag} нет {ASSET} и его подписи {ASSET}.sig")
    version = ".".join(str(n) for n in _vtuple(tag))  # только цифры и точки, без мусора из тега
    setup = next((n for n in assets if SETUP_RE.match(n)), None)
    return {"version": version, "notes": (info.get("body") or "").strip()[:2000],
            "zip_url": assets.get(ASSET), "sig_url": assets.get(ASSET + ".sig"),
            "setup_url": assets.get(setup) if setup else None,
            "setup_sig_url": assets.get(setup + ".sig") if setup else None,
            "page": info.get("html_url") or f"https://github.com/{repo}/releases/latest"}


def install_setup(info: dict) -> Path:
    """Версия-.exe: скачивает установщик и его подпись, проверяет подпись и запускает тихую установку.
    Возвращает путь к установщику. Программа после этого должна закрыться — установщик заменит файлы
    и сам запустит её снова."""
    import os
    import tempfile
    if not info.get("setup_url") or not info.get("setup_sig_url"):
        raise UpdateError("К релизу ещё не прикреплён подписанный установщик")
    data = _get(info["setup_url"], limit=MAX_SETUP)
    sig = _get(info["setup_sig_url"])
    verify(data, sig)                        # не совпала — исключение, ничего не запускаем
    path = Path(tempfile.gettempdir()) / f"PoE2RitualPricer-Setup-{info['version']}.exe"
    path.write_bytes(data)
    if path.read_bytes() != data:            # файл на диске подменили между записью и запуском
        raise UpdateError("Файл установщика изменился после проверки")
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/SP-"],
                     creationflags=flags, close_fds=True, cwd=os.path.dirname(path))
    log.info("Запущена тихая установка версии %s", info["version"])
    return path


def verify(data: bytes, sig: bytes, key_path: Path = RES_DIR / "update_key.pub"):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if not key_path.exists():
        raise UpdateError("Нет update_key.pub — обновления без подписи не устанавливаются")
    key = Ed25519PublicKey.from_public_bytes(base64.b64decode(key_path.read_text().strip()))
    try:
        key.verify(base64.b64decode(sig.strip()), data)
    except (InvalidSignature, ValueError):
        raise UpdateError("ПОДПИСЬ НЕ СОВПАДАЕТ — обновление отклонено (возможна подмена)")


def install(data: bytes, new_version: str, app_dir: Path = APP_DIR) -> bool:
    """Распаковывает проверенный архив поверх программы. Возвращает True, если изменились зависимости."""
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            parts = Path(info.filename.replace("\\", "/")).parts
            if not parts or parts[0] in ("/", "..") or ".." in parts or ":" in info.filename:
                raise UpdateError(f"Подозрительный путь в архиве: {info.filename}")
            name = parts[-1]
            if len(parts) > 2 or name in NEVER_TOUCH or not ALLOWED_FILES.match(name):
                continue  # берём только файлы программы из корня архива / папки poe2_ritual_pricer
            if info.file_size > MAX_SIZE:
                raise UpdateError("Слишком большой файл в архиве")
            files[name] = z.read(info)
    if "main.py" not in files:
        raise UpdateError("В архиве нет main.py — это не архив программы")

    old_req = (app_dir / "requirements.txt").read_bytes() if (app_dir / "requirements.txt").exists() else b""
    backup = app_dir / "backup" / local_version()
    backup.mkdir(parents=True, exist_ok=True)
    for name in files:
        if (app_dir / name).exists():
            shutil.copy2(app_dir / name, backup / name)
    for name, content in files.items():
        tmp = app_dir / (name + ".new")
        tmp.write_bytes(content)
        tmp.replace(app_dir / name)
    (app_dir / "VERSION").write_text(new_version, "utf-8")
    log.info("Установлена версия %s (резервная копия: %s)", new_version, backup)
    return files.get("requirements.txt", old_req) != old_req


def update_dependencies(app_dir: Path = APP_DIR):
    py = app_dir / ".venv" / "Scripts" / "python.exe"
    if py.exists():
        subprocess.run([str(py), "-m", "pip", "install", "-r", str(app_dir / "requirements.txt"), "-q"],
                       cwd=app_dir, creationflags=0x08000000 if sys.platform == "win32" else 0)


def download_and_install(info: dict) -> bool:
    data = _get(info["zip_url"])
    sig = _get(info["sig_url"])
    verify(data, sig)
    changed = install(data, info["version"])
    if changed:
        update_dependencies()
    return True


def restart(app_dir: Path = APP_DIR):
    pyw = app_dir / ".venv" / "Scripts" / "pythonw.exe"
    exe = str(pyw) if pyw.exists() else sys.executable
    subprocess.Popen([exe, str(app_dir / "main.py"), "--after-update"], cwd=app_dir)
