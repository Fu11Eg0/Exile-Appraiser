"""Самопроверка распознавания для КАЖДОГО предмета из базы poe.ninja.

Каждый предмет рисуется так, как его рисует игра: по центру своих клеток, на синем фоне,
поверх настоящей пустой сетки окна ритуала (selftest_bg.png). Затем программа пытается его найти.
Второй проход — то же самое, но поверх предмета нарисован «курсор» (чёрный круг с кольцом),
золотая рамка выделения и значок, как в игре.

Запуск: selftest.bat (или .venv\\Scripts\\python selftest.py). Итог — selftest_report.txt,
картинки проблемных предметов — в папке selftest/.
"""
import json
import logging
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import DATA_DIR as APP_DIR, RES_DIR  # noqa: E402
logging.basicConfig(level=logging.WARNING)

from matcher import Matcher, composite  # noqa: E402

COLS_FOR_ITEMS = 5   # как в игре: предметы слева, справа пустые клетки
NAVY = (25, 3, 3)    # фон ячейки с предметом (BGR), замерен по скриншоту
RED = (3, 3, 38)     # фон клетки, когда на предмет не хватает трибьюта (замерен по скриншоту 21.12.2026)
RED_TINT = np.array([0.4, 0.4, 0.7], np.float32)   # как игра притемняет картинку на красном фоне (с запасом:
# в игре бывает темнее, чем в среднем — Screamcatcher 21.12.2026 совпал лишь на 0.65)


def load_entries():
    data = json.loads((APP_DIR / "cache" / "prices.json").read_text("utf-8"))
    from prices import PriceDB
    db = PriceDB({}, APP_DIR / "cache")
    db._apply(data)
    return db.entries


def render_window(bg, grid, items, m, occlude, rng):
    """items: [(template_index, i, j)] -> картинка окна"""
    img = bg.copy()
    c, ox, oy = grid["cell"], grid["ox"], grid["oy"]
    for idx, i, j in items:
        t = m.templates[idx]
        x, y = int(round(ox + i * c)), int(round(oy + j * c))
        w, h = int(round(t.cw * c)), int(round(t.ch * c))
        area = img[y + 1:y + h - 1, x + 1:x + w - 1].astype(np.float32)
        navy = np.array(RED if occlude == "red" else NAVY, np.float32) + rng.uniform(-3, 6, 3)
        img[y + 1:y + h - 1, x + 1:x + w - 1] = (area * 0.15 + navy * 0.85).astype(np.uint8)
        art = cv2.resize(t.rgba, (w, h), interpolation=cv2.INTER_AREA)
        if occlude == "red":   # не хватает трибьюта: клетка красная, картинка притемнена и с красным оттенком
            art = art.copy()
            art[:, :, :3] = (art[:, :, :3].astype(np.float32) * RED_TINT).clip(0, 255).astype(np.uint8)
        elif occlude == "faded":   # блёклая картинка (так игра показала Ungil's Harmony 21.12.2026)
            art = art.copy()
            col = art[:, :, :3].astype(np.float32)
            col = (col * 0.3 + col.mean(2, keepdims=True) * 0.7) * 0.55
            art[:, :, :3] = cv2.GaussianBlur(col, (3, 3), 0.8).clip(0, 255).astype(np.uint8)
        a = art[:, :, 3:4].astype(np.float32) / 255
        roi = img[y:y + h, x:x + w].astype(np.float32)
        img[y:y + h, x:x + w] = (art[:, :, :3] * a + roi * (1 - a)).astype(np.uint8)
        if occlude in ("deferred", "cursor"):  # отложенный (deferred) предмет: золотая рамка + значок в углу
            cv2.rectangle(img, (x + 1, y + 1), (x + w - 2, y + h - 2), (40, 160, 210), 2)
            cv2.circle(img, (x + w - 10, y + h - 10), 8, (60, 170, 220), -1, cv2.LINE_AA)
        if occlude == "cursor":  # курсор мыши как на скриншоте: круг ~40 px
            cx = int(x + w * rng.uniform(0.35, 0.65))
            cy = int(y + h * rng.uniform(0.3, 0.6))
            cv2.circle(img, (cx, cy), 18, (5, 5, 5), -1, cv2.LINE_AA)
            cv2.circle(img, (cx, cy), 18, (70, 150, 190), 3, cv2.LINE_AA)
    return img


def pack(m, order, rows):
    """Раскладывает предметы по окнам, как в игре (по колонкам слева направо)."""
    windows, cur, used = [], [], set()
    for idx in order:
        t = m.templates[idx]
        placed = False
        for i in range(COLS_FOR_ITEMS - t.cw + 1):
            for j in range(rows - t.ch + 1):
                cells = {(i + a, j + b) for a in range(t.cw) for b in range(t.ch)}
                if not cells & used:
                    used |= cells
                    cur.append((idx, i, j))
                    placed = True
                    break
            if placed:
                break
        if not placed:
            windows.append(cur)
            cur, used = [], set()
            cells = {(a, b) for a in range(t.cw) for b in range(t.ch)}
            used |= cells
            cur.append((idx, 0, 0))
    if cur:
        windows.append(cur)
    return windows


def main():
    t_start = time.time()
    bg = cv2.imread(str(RES_DIR / "selftest_bg.png"))
    entries = load_entries()
    m = Matcher(entries)
    grid = m.grid(bg, 52.65)
    if not grid:
        print("Не удалось найти сетку на selftest_bg.png")
        return
    c = grid["cell"]
    rows = int((bg.shape[0] - grid["oy"]) // c)
    too_big = [k for k, t in enumerate(m.templates) if t.cw > COLS_FOR_ITEMS or t.ch > rows]
    order = sorted((k for k in range(len(m.templates)) if k not in too_big),
                   key=lambda k: (-m.templates[k].ch, -m.templates[k].cw))
    windows = pack(m, order, rows)
    out_dir = APP_DIR / "selftest"
    out_dir.mkdir(exist_ok=True)
    for f in out_dir.glob("*.png"):
        f.unlink()

    rng = np.random.default_rng(7)
    report = {"clean": {}, "deferred": {}, "cursor": {}, "red": {}, "faded": {}}
    false_pos = []
    done = 0
    # под курсором проверяем только предметы от 2 клеток: омен 1x1 курсор закрывает почти целиком
    big = [k for k in order if m.templates[k].cw * m.templates[k].ch >= 2]
    passes = [("clean", windows), ("deferred", windows), ("cursor", pack(m, big, rows)), ("red", windows),
              ("faded", windows)]
    total = sum(len(w) for _, w in passes)
    print(f"Предметов: {len(m.templates)}, окон для проверки: {total} ({len(passes)} прохода)")
    for mode, wins in passes:
        for items in wins:
            img = render_window(bg, grid, items, m, False if mode == "clean" else mode, rng)
            # в игре выделен только один предмет, а тут рамки на всех — сетку берём с пустого фона
            g = grid if mode != "clean" else (m.grid(img, c) or grid)
            hits = m.scan(img, g["cell"], 0.8, grid=g)
            hits += m.find_occluded(img, g, hits)
            hits = m.refine_small(img, hits, g)
            hits += m.find_leftovers(img, g, hits)      # как в программе: добор неузнанных клеток
            for idx, i, j in items:
                t = m.templates[idx]
                x, y = int(round(grid["ox"] + i * c)), int(round(grid["oy"] + j * c))
                found = [h for h in hits if abs(h["x"] - x) < c / 2 and abs(h["y"] - y) < c / 2]
                ok = any(h["entry"] is t.entry for h in found)
                status = "ok" if ok else ("wrong" if found else "missed")
                report[mode][idx] = (status, found[0]["entry"]["name"] if found and not ok else "",
                                     found[0]["score"] if found else 0.0)
                if status != "ok":
                    w, h = int(round(t.cw * c)), int(round(t.ch * c))
                    crop = img[max(0, y - 4):y + h + 4, max(0, x - 4):x + w + 4]
                    safe = "".join(ch if ch.isalnum() else "_" for ch in t.entry["name"])[:40]
                    cv2.imwrite(str(out_dir / f"{mode}_{status}_{safe}.png"), crop)
            placed = {(int(round(grid["ox"] + i * c)), int(round(grid["oy"] + j * c))) for _, i, j in items}
            for h in hits:
                if not any(abs(h["x"] - x) < c / 2 and abs(h["y"] - y) < c / 2 for x, y in placed):
                    false_pos.append((mode, h["entry"]["name"], h["score"]))
            done += 1
            el = time.time() - t_start
            print(f"\r  {done}/{total}  ~{el / done * (total - done):.0f} c осталось   ", end="", flush=True)
    print()

    lines = [f"Самопроверка: {len(m.templates)} картинок предметов, клетка {c:.1f} px, "
             f"{time.time() - t_start:.0f} с", ""]
    for mode, title in (("clean", "Обычный вид"), ("deferred", "Отложенный предмет (рамка + значок)"),
                        ("cursor", "Под курсором мыши (предметы от 2 клеток)"),
                        ("red", "На красном фоне (не хватает трибьюта)"),
                        ("faded", "Блёклая картинка (серая, притемнённая)")):
        r = report[mode]
        ok = sum(1 for v in r.values() if v[0] == "ok")
        lines.append(f"== {title}: распознано {ok} из {len(r)} ({ok / max(1, len(r)) * 100:.1f}%)")
        for idx, (st, other, sc) in sorted(r.items(), key=lambda kv: kv[1][0]):
            if st == "ok":
                continue
            e = m.templates[idx].entry
            what = f"спутан с «{other}» ({sc:.2f})" if st == "wrong" else "не найден"
            lines.append(f"   {e['name']} [{e['category']}, {m.templates[idx].cw}x{m.templates[idx].ch}]: {what}")
        lines.append("")
    # размер клетки берётся из размера иконки: странный размер = предмет будут искать не того размера
    # (так было с Orb of Annulment: иконка 80 px вместо 108, и её искали как предмет 2x2)
    odd = []
    for t in m.templates:
        ih, iw = t.rgba.shape[:2]
        near = lambda v, b: min(v % b, b - v % b) <= 3
        if t.entry.get("kind") == "exchange" and (t.cw, t.ch) != (1, 1):
            odd.append(f"   {t.entry['name']} [{t.entry['category']}]: валюта, а считается {t.cw}x{t.ch} (иконка {iw}x{ih})")
        elif not ((near(iw, 108) and near(ih, 108)) or (near(iw, 47) and near(ih, 47))):
            odd.append(f"   {t.entry['name']} [{t.entry['category']}]: иконка {iw}x{ih} → считается {t.cw}x{t.ch}")
    lines.append(f"== Иконки нестандартного размера (проверь, верно ли число клеток): {len(odd)}")
    lines += odd
    lines.append("")
    lines.append(f"== Ложные срабатывания на пустом месте: {len(false_pos)}")
    for mode, name, sc in false_pos:
        lines.append(f"   [{mode}] {name} ({sc:.2f})")
    if too_big:
        lines.append(f"\nНе проверены (больше окна): {', '.join(m.templates[k].entry['name'] for k in too_big)}")
    text = "\n".join(lines)
    (APP_DIR / "selftest_report.txt").write_text(text, "utf-8")
    print(text)


if __name__ == "__main__":
    main()
