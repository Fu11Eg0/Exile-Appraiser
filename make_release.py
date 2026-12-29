"""Инструмент автора: ключ подписи и сборка релиза для GitHub.

  python make_release.py keygen   — один раз: создать ключ подписи
  python make_release.py build    — собрать dist/exile_appraiser.zip и подпись .sig
  python make_release.py sign-setup — скачать установщик, который собрал GitHub, и подписать его
  python make_release.py publish  — ВСЁ СРАЗУ (release.bat): версия, проверка, zip, релиз, подпись установщика

Закрытый ключ хранится в %USERPROFILE%\\.poe2pricer\\signing_key — ВНЕ папки программы и репозитория.
Никому его не отдавай и не загружай на GitHub: у кого ключ, тот может выпускать «обновления».
Если ключ потерян — сделай keygen заново, но тогда пользователям старых версий придётся один раз
скачать новую версию вручную (их программа доверяет только старому ключу).
"""
import base64
import json
import time
import re
import sys
import zipfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
KEY_DIR = Path.home() / ".poe2pricer"
PRIV = KEY_DIR / "signing_key"
PUB = APP_DIR / "update_key.pub"
DIST = APP_DIR / "dist"
INCLUDE = re.compile(r"^[\w\-]+\.(py|bat|md|txt|png)$|^VERSION$|^update_key\.pub$|^LICENSE$|^tablets_market_default\.json$|^lang_[a-z]+\.json$|^bosses\.json$")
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
                                 headers={"User-Agent": "ExileAppraiser-release", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        info = json.load(r)
    tag = info.get("tag_name", "")
    if tag.lstrip("vV") != version:
        sys.exit(f"Последний релиз на GitHub — {tag}, а в VERSION {version}. Опубликуй релиз v{version} "
                 f"(и отметь его Latest), потом запусти снова.")
    name = f"ExileAppraiser-Setup-{version}.exe"
    assets = {a["name"]: a["browser_download_url"] for a in info.get("assets", [])}
    if name not in assets:
        sys.exit(f"В релизе {tag} ещё нет {name}.\nGitHub собирает его ~5 минут после публикации "
                 f"(вкладка Actions на странице репозитория). Подожди, когда сборка станет зелёной, и запусти снова.")
    url = assets[name]
    if not url.lower().startswith(f"https://github.com/{repo}/releases/download/".lower()):
        sys.exit(f"Странная ссылка на установщик: {url}")
    print(f"Скачиваю {name}…")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ExileAppraiser-release"}),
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
    out = DIST / "exile_appraiser.zip"
    sig_file = DIST / "exile_appraiser.zip.sig"
    sig_file.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, f"exile_appraiser/{p.name}")
    sig = key.sign(out.read_bytes())
    sig_file.write_text(base64.b64encode(sig).decode() + "\n")
    print()
    print("ГОТОВО. В папке dist два файла — оба нужно прикрепить к релизу.")
    print(f"Версия {version}: {len(files)} файлов -> {out}")
    print("=" * 60)
    print(f"   ТЕГ РЕЛИЗА СТРОГО: v{version}   (он должен совпадать с файлом VERSION)")
    print("=" * 60)
    print("Теперь создай релиз на GitHub с тегом", f"v{version}", "и прикрепи оба файла из папки dist:")
    print("   exile_appraiser.zip  и  exile_appraiser.zip.sig")
    print("Или одной командой (если установлен GitHub CLI):")
    print(f'   gh release create v{version} dist/exile_appraiser.zip dist/exile_appraiser.zip.sig '
          f'--title "v{version}" --notes "Что нового: ..."')



# ---------- release.bat: весь выпуск одной командой (нужен GitHub CLI) ----------
def _gh_path():
    import shutil
    for p in (shutil.which("gh"), r"C:\Program Files\GitHub CLI\gh.exe",
              str(Path.home() / r"AppData\Local\Programs\GitHub CLI\gh.exe")):
        if p and Path(p).exists():
            return p
    return None


def _git_path():
    """git из GitHub Desktop (в PATH его обычно нет) — только чтобы проверить, что всё отправлено."""
    import shutil
    g = shutil.which("git")
    if g:
        return g
    root = Path.home() / r"AppData\Local\GitHubDesktop"
    found = sorted(root.glob(r"app-*\resources\app\git\cmd\git.exe")) if root.exists() else []
    return str(found[-1]) if found else None


def _run(args, check=True, capture=True):
    import subprocess
    r = subprocess.run(args, capture_output=capture, text=True, encoding="utf-8", errors="replace", cwd=APP_DIR)
    if check and r.returncode != 0:
        raise RuntimeError(((r.stderr or "") + (r.stdout or "")).strip() or f"ошибка: {' '.join(args[:3])}")
    return (r.stdout or "").strip()


def _run_retry(args, tries=5):
    """Сеть до GitHub иногда обрывается (таймаут) — повторяем несколько раз с паузой."""
    for i in range(tries):
        try:
            return _run(args)
        except RuntimeError as e:
            if i == tries - 1:
                raise
            print(f"\n   связь с GitHub оборвалась, повтор через {10 * (i + 1)} c… ({str(e)[:80]})")
            time.sleep(10 * (i + 1))


def _sign_and_attach(gh, repo, tag, setup, key):
    tmp = DIST / "_setup"
    tmp.mkdir(parents=True, exist_ok=True)
    print(f"Скачиваю {setup}…")
    _run_retry([gh, "release", "download", tag, "--repo", repo, "--pattern", setup, "--dir", str(tmp), "--clobber"])
    data = (tmp / setup).read_bytes()
    setup_sig = DIST / (setup + ".sig")
    setup_sig.write_text(base64.b64encode(key.sign(data)).decode() + "\n")
    print("Подписал, загружаю подпись…")
    _run_retry([gh, "release", "upload", tag, str(setup_sig), "--repo", repo, "--clobber"])
    _legacy_copy(gh, repo, tag, setup, tmp / setup, setup_sig)
    (tmp / setup).unlink()


def finish():
    """Если release.bat оборвался после «GitHub собирает установщик… готово»:
    скачать установщик из релиза, подписать, прикрепить подпись и копию под старым именем."""
    version = sys.argv[2] if len(sys.argv) > 2 else (APP_DIR / "VERSION").read_text("utf-8").strip()
    gh = _gh_path()
    repo = (APP_DIR / "update_repo.txt").read_text("utf-8").strip()
    tag, setup = f"v{version}", f"ExileAppraiser-Setup-{version}.exe"
    names = [a["name"] for a in json.loads(_run_retry([gh, "api", f"repos/{repo}/releases/tags/{tag}"])).get("assets", [])]
    if setup not in names:
        sys.exit(f"В релизе {tag} ещё нет {setup} — GitHub его собирает. Подожди пару минут и запусти снова.")
    key = _load_key()
    _sign_and_attach(gh, repo, tag, setup, key)
    print("=" * 60)
    print(f"ГОТОВО: релиз {tag} подписан. Установленные программы предложат обновиться сами.")
    print("=" * 60)


def _ask(text, default=""):
    v = input(text).strip()
    return v or default


def _build_zip(key, version):
    files = sorted(p for p in APP_DIR.iterdir()
                   if p.is_file() and INCLUDE.match(p.name) and p.name not in EXCLUDE)
    DIST.mkdir(exist_ok=True)
    out = DIST / "exile_appraiser.zip"
    sig_file = DIST / "exile_appraiser.zip.sig"
    sig_file.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, f"exile_appraiser/{p.name}")
    sig_file.write_text(base64.b64encode(key.sign(out.read_bytes())).decode() + "\n")
    return out, sig_file, files


def publish():
    import json
    import time
    line = "=" * 64
    gh = _gh_path()
    if not gh:
        sys.exit(f"{line}\nНужен GitHub CLI (официальная программа GitHub), один раз:\n"
                 "  1) открой «Терминал» или cmd и выполни:  winget install --id GitHub.cli\n"
                 "     (или скачай установщик с https://cli.github.com)\n"
                 "  2) закрой и снова открой это окно, запусти release.bat ещё раз\n" + line)
    import subprocess
    if subprocess.run([gh, "auth", "status"], capture_output=True).returncode != 0:
        print("Нужно один раз войти в GitHub CLI. Сейчас откроется вход через браузер:\n"
              "  выбирай GitHub.com → HTTPS → Login with a web browser, скопируй код и вставь его на сайте.")
        input("Enter — начать вход… ")
        _run([gh, "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"],
             capture=False)
    repo = (APP_DIR / "update_repo.txt").read_text("utf-8").strip()
    api = lambda path: json.loads(_run([gh, "api", path]))

    # 1. версия
    cur = (APP_DIR / "VERSION").read_text().strip()
    latest = ""
    try:
        latest = api(f"repos/{repo}/releases/latest").get("tag_name", "").lstrip("vV")
    except Exception:
        pass
    ver = lambda v: tuple(int(x) for x in v.split("."))
    base = latest or cur
    suggest = ".".join(map(str, ver(base)[:-1] + (ver(base)[-1] + 1,)))
    if latest and ver(cur) > ver(latest):
        suggest = cur                              # VERSION уже подняли вручную
    print(line)
    print(f"Последний релиз на GitHub: v{latest or '—'}.   В файле VERSION: {cur}")
    version = _ask(f"Номер новой версии [Enter = {suggest}]: ", suggest)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("Версия должна быть вида 1.6.4")
    if latest and ver(version) <= ver(latest):
        sys.exit(f"v{version} не новее последнего релиза v{latest} — программы людей не увидят обновление.")
    if version != cur:
        (APP_DIR / "VERSION").write_text(version + "\n")
        print(f"VERSION: {cur} → {version}")

    # 2. всё ли отправлено на GitHub (тег встанет на то, что уже лежит там)
    branch = api(f"repos/{repo}").get("default_branch", "main")
    git = _git_path()
    while True:
        print(line)
        print("Открой GitHub Desktop → Commit to main → Push origin.  Потом вернись сюда и нажми Enter.")
        input()
        remote = api(f"repos/{repo}/contents/VERSION?ref={branch}")
        remote_v = base64.b64decode(remote.get("content", "")).decode().strip()
        remote_sha = api(f"repos/{repo}/commits/{branch}")["sha"]
        problems = []
        if remote_v != version:
            problems.append(f"на GitHub в VERSION ещё {remote_v}, а должно быть {version}")
        if git:
            dirty = _run([git, "status", "--porcelain"], check=False)
            if dirty:
                problems.append("есть изменения, которые не закоммичены:\n      " +
                                "\n      ".join(dirty.splitlines()[:12]))
            head = _run([git, "rev-parse", "HEAD"], check=False)
            if head and head != remote_sha:
                problems.append("последний коммит ещё не отправлен (Push origin)")
        if not problems:
            break
        print("Не готово:\n  - " + "\n  - ".join(problems))

    # 3. zip и подпись (пароль — один раз на весь выпуск)
    files = sorted(p.name for p in APP_DIR.iterdir()
                   if p.is_file() and INCLUDE.match(p.name) and p.name not in EXCLUDE)
    print(line)
    print("В релиз (zip) попадут файлы:\n   " + "\n   ".join(files))
    if _ask("Всё верно, ничего личного? [y/N] ").lower() not in ("y", "д", "да", "yes"):
        sys.exit("Отменено, ничего не опубликовано.")
    key = _load_key()
    out, sig, _ = _build_zip(key, version)
    notes = _ask("Что нового — одна строка для страницы релиза [Enter — пропустить]: ", "Обновление")

    # 4. релиз
    tag = f"v{version}"
    print(f"Публикую релиз {tag}…")
    _run([gh, "release", "create", tag, str(out), str(sig), "--repo", repo, "--target", remote_sha,
          "--title", tag, "--notes", notes, "--latest"])

    # 5. ждём установщик, который соберёт GitHub, и подписываем его
    setup = f"ExileAppraiser-Setup-{version}.exe"
    print("GitHub собирает установщик (обычно 2–5 минут)", end="", flush=True)
    t0 = time.time()
    while True:
        time.sleep(15)
        print(".", end="", flush=True)
        names = [a["name"] for a in api(f"repos/{repo}/releases/tags/{tag}").get("assets", [])]
        if setup in names:
            break
        bad = [n for n in names if n.startswith("ExileAppraiser-Setup-")]
        if bad:
            sys.exit(f"\nGitHub собрал {bad[0]}, а нужен {setup}: версия в коде не совпала. Напиши Claude.")
        runs = json.loads(_run([gh, "run", "list", "--repo", repo, "--limit", "5",
                                "--json", "displayTitle,status,conclusion"], check=False) or "[]")
        if any(r.get("displayTitle") == tag and r.get("conclusion") == "failure" for r in runs):
            sys.exit(f"\nСборка установщика на GitHub упала (вкладка Actions → {tag}). "
                     "Пришли Claude скриншот ошибки.")
        if time.time() - t0 > 20 * 60:
            sys.exit("\nУстановщик не появился за 20 минут. Позже запусти release_3_sign_setup.bat.")
    print(" готово")
    _sign_and_attach(gh, repo, tag, setup, key)
    print(line)
    print(f"ГОТОВО: релиз {tag} опубликован и подписан.")
    print(f"   https://github.com/{repo}/releases/tag/{tag}")
    print("Установленные программы предложат обновиться сами.")
    print(line)

LEGACY_SETUP = "PoE2RitualPricer-Setup-{v}.exe"   # так установщик назывался до 1.8.0


def _legacy_copy(gh, repo, tag, setup, setup_file, setup_sig):
    """Копия установщика под старым именем (+ та же подпись — байты те же): версии до 1.8.0 ищут
    PoE2RitualPricer-Setup-*.exe — с ней они обновятся сами. Держим, пока у кого-то стоит старая версия."""
    import shutil
    old = LEGACY_SETUP.format(v=setup[len("ExileAppraiser-Setup-"):-len(".exe")])
    old_exe, old_sig = DIST / old, DIST / (old + ".sig")
    shutil.copyfile(setup_file, old_exe)
    shutil.copyfile(setup_sig, old_sig)
    _run([gh, "release", "upload", tag, str(old_exe), str(old_sig), "--repo", repo, "--clobber"])
    old_exe.unlink()
    print(f"Копия для старых версий: {old} (+ .sig)")


def legacy():
    """Для уже выпущенного релиза: python make_release.py legacy 1.8.0 — добавить копию под старым именем."""
    version = sys.argv[2] if len(sys.argv) > 2 else (APP_DIR / "VERSION").read_text("utf-8").strip()
    gh = _gh_path()
    repo = (APP_DIR / "update_repo.txt").read_text("utf-8").strip()
    tag, setup = f"v{version}", f"ExileAppraiser-Setup-{version}.exe"
    tmp = DIST / "_setup"
    tmp.mkdir(parents=True, exist_ok=True)
    _run([gh, "release", "download", tag, "--repo", repo, "--pattern", setup, "--pattern", setup + ".sig",
          "--dir", str(tmp), "--clobber"])
    if not (tmp / (setup + ".sig")).exists():
        sys.exit(f"В релизе {tag} нет подписи {setup}.sig — сначала release_3_sign_setup.bat.")
    _legacy_copy(gh, repo, tag, setup, tmp / setup, tmp / (setup + ".sig"))
    (tmp / setup).unlink()
    (tmp / (setup + ".sig")).unlink()
    print(f"ГОТОВО: в релизе {tag} есть установщик и под старым именем — версии 1.7.x обновятся сами.")


if __name__ == "__main__":
    {"keygen": keygen, "build": build, "sign-setup": sign_setup, "publish": publish, "legacy": legacy, "finish": finish}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
