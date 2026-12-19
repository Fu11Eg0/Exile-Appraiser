"""Инструмент автора: ключ подписи и сборка релиза для GitHub.

  python make_release.py keygen   — один раз: создать ключ подписи
  python make_release.py build    — собрать dist/poe2_ritual_pricer.zip и подпись .sig
  python make_release.py sign-setup — скачать установщик, который собрал GitHub, и подписать его

Закрытый ключ хранится в %USERPROFILE%\\.poe2pricer\\signing_key — ВНЕ папки программы и репозитория.
Никому его не отдавай и не загружай на GitHub: у кого ключ, тот может выпускать «обновления».
Если ключ потерян — сделай keygen заново, но тогда пользователям старых версий придётся один раз
скачать новую версию вручную (их программа доверяет только старому ключу).
"""
import base64
import re
import sys
import zipfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
KEY_DIR = Path.home() / ".poe2pricer"
PRIV = KEY_DIR / "signing_key"
PUB = APP_DIR / "update_key.pub"
DIST = APP_DIR / "dist"
INCLUDE = re.compile(r"^[\w\-]+\.(py|bat|md|txt|png)$|^VERSION$|^update_key\.pub$|^LICENSE$")
EXCLUDE = {"config.json", "app.log", "selftest_report.txt", "icon.ico"}


def keygen():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if PRIV.exists():
        print(f"Ключ уже есть: {PRIV}\nЕсли точно нужен новый — удали этот файл вручную.")
        return
    import getpass
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    pw = getpass.getpass("Пароль для ключа (рекомендуется; Enter — без пароля): ")
    if pw and pw != getpass.getpass("Повтори пароль: "):
        sys.exit("Пароли не совпали")
    enc = serialization.BestAvailableEncryption(pw.encode()) if pw else serialization.NoEncryption()
    key = Ed25519PrivateKey.generate()
    PRIV.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, enc))
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    PUB.write_text(base64.b64encode(pub).decode() + "\n")
    print(f"Закрытый ключ: {PRIV}  (НЕ публиковать, сделать резервную копию на флешку)")
    print(f"Открытый ключ: {PUB}  (этот файл ДОЛЖЕН быть в репозитории и в каждом релизе)")


def _load_key():
    """Закрытый ключ (3 попытки ввести пароль)."""
    import getpass
    from cryptography.hazmat.primitives import serialization
    if not PRIV.exists():
        sys.exit("Нет ключа подписи. Сначала: python make_release.py keygen")
    raw = PRIV.read_bytes()
    for attempt in range(3):
        pw = getpass.getpass("Пароль ключа подписи (символы не видны — это нормально): ").encode() \
            if b"ENCRYPTED" in raw else None
        try:
            return serialization.load_pem_private_key(raw, password=pw)
        except (ValueError, TypeError):
            print(f"Неверный пароль. Осталось попыток: {2 - attempt}")
    sys.exit("Пароль не подошёл. Запусти ещё раз.")


def sign_setup():
    """Установщик для версии-.exe собирает GitHub уже после публикации релиза (~5 минут).
    Скачиваем его из последнего релиза, показываем, что это за файл, и подписываем своим ключом.
    Подпись .sig нужно прикрепить к тому же релизу — тогда установленные программы обновятся сами."""
    import hashlib
    import json
    import urllib.request
    repo = (APP_DIR / "update_repo.txt").read_text("utf-8").strip()
    version = (APP_DIR / "VERSION").read_text().strip()
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"User-Agent": "PoE2RitualPricer-release", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        info = json.load(r)
    tag = info.get("tag_name", "")
    if tag.lstrip("vV") != version:
        sys.exit(f"Последний релиз на GitHub — {tag}, а в VERSION {version}. Опубликуй релиз v{version} "
                 f"(и отметь его Latest), потом запусти снова.")
    name = f"PoE2RitualPricer-Setup-{version}.exe"
    assets = {a["name"]: a["browser_download_url"] for a in info.get("assets", [])}
    if name not in assets:
        sys.exit(f"В релизе {tag} ещё нет {name}.\nGitHub собирает его ~5 минут после публикации "
                 f"(вкладка Actions на странице репозитория). Подожди, когда сборка станет зелёной, и запусти снова.")
    url = assets[name]
    if not url.startswith(f"https://github.com/{repo}/releases/download/"):
        sys.exit(f"Странная ссылка на установщик: {url}")
    print(f"Скачиваю {name}…")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "PoE2RitualPricer-release"}),
                                timeout=300) as r:
        data = r.read()
    print(f"Размер: {len(data) / 1024 / 1024:.1f} МБ, SHA-256: {hashlib.sha256(data).hexdigest()}")
    print("Это установщик, который собрал GitHub из твоего кода (вкладка Actions → последняя сборка).")
    key = _load_key()
    DIST.mkdir(exist_ok=True)
    (DIST / name).write_bytes(data)
    sig = DIST / (name + ".sig")
    sig.write_text(base64.b64encode(key.sign(data)).decode() + "\n")
    print()
    print(f"ГОТОВО: {sig}")
    print("Прикрепи этот .sig к релизу:")
    print(f"   github.com/{repo}/releases → релиз {tag} → карандаш (Edit) →")
    print(f"   перетащи {sig.name} в поле «Attach binaries» → Update release.")
    print("После этого установленные программы-.exe обновятся сами.")


def build():
    from cryptography.hazmat.primitives import serialization
    if not PRIV.exists():
        sys.exit("Сначала: python make_release.py keygen")
    if not PUB.exists():
        sys.exit("Нет update_key.pub в папке программы")
    version = (APP_DIR / "VERSION").read_text().strip()
    files = sorted(p for p in APP_DIR.iterdir()
                   if p.is_file() and INCLUDE.match(p.name) and p.name not in EXCLUDE)
    print("В релиз попадут файлы:\n   " + "\n   ".join(p.name for p in files))
    if input("Всё верно, ничего личного? [y/N] ").strip().lower() not in ("y", "д", "да", "yes"):
        sys.exit("Отменено")
    # сначала пароль и ключ — архив собирается, только если подпись точно получится
    import getpass
    raw = PRIV.read_bytes()
    key = None
    for attempt in range(3):
        pw = getpass.getpass("Пароль ключа подписи (символы не видны — это нормально): ").encode() \
            if b"ENCRYPTED" in raw else None
        try:
            key = serialization.load_pem_private_key(raw, password=pw)
            break
        except (ValueError, TypeError):
            print(f"Неверный пароль. Осталось попыток: {2 - attempt}")
    if key is None:
        sys.exit("Пароль не подошёл. Ничего не собрано — запусти release_2_build.bat ещё раз.")
    DIST.mkdir(exist_ok=True)
    out = DIST / "poe2_ritual_pricer.zip"
    sig_file = DIST / "poe2_ritual_pricer.zip.sig"
    sig_file.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, f"poe2_ritual_pricer/{p.name}")
    sig = key.sign(out.read_bytes())
    sig_file.write_text(base64.b64encode(sig).decode() + "\n")
    print()
    print("ГОТОВО. В папке dist два файла — оба нужно прикрепить к релизу.")
    print(f"Версия {version}: {len(files)} файлов -> {out}")
    print("=" * 60)
    print(f"   ТЕГ РЕЛИЗА СТРОГО: v{version}   (он должен совпадать с файлом VERSION)")
    print("=" * 60)
    print("Теперь создай релиз на GitHub с тегом", f"v{version}", "и прикрепи оба файла из папки dist:")
    print("   poe2_ritual_pricer.zip  и  poe2_ritual_pricer.zip.sig")
    print("Или одной командой (если установлен GitHub CLI):")
    print(f'   gh release create v{version} dist/poe2_ritual_pricer.zip dist/poe2_ritual_pricer.zip.sig '
          f'--title "v{version}" --notes "Что нового: ..."')


if __name__ == "__main__":
    {"keygen": keygen, "build": build, "sign-setup": sign_setup}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
