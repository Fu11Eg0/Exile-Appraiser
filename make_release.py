"""Инструмент автора: ключ подписи и сборка релиза для GitHub.

  python make_release.py keygen   — один раз: создать ключ подписи
  python make_release.py build    — собрать dist/poe2_ritual_pricer.zip и подпись .sig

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
    print("Теперь создай релиз на GitHub с тегом", f"v{version}", "и прикрепи оба файла из папки dist:")
    print("   poe2_ritual_pricer.zip  и  poe2_ritual_pricer.zip.sig")
    print("Или одной командой (если установлен GitHub CLI):")
    print(f'   gh release create v{version} dist/poe2_ritual_pricer.zip dist/poe2_ritual_pricer.zip.sig '
          f'--title "v{version}" --notes "Что нового: ..."')


if __name__ == "__main__":
    {"keygen": keygen, "build": build}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
