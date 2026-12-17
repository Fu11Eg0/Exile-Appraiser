"""Звук джекпота: мягкий колокольчик по умолчанию + свой .wav файл, громкость."""
import logging
import math
import struct
import sys
import wave
from pathlib import Path

import numpy as np

log = logging.getLogger("sound")
from paths import DATA_DIR as APP_DIR
DEFAULT = APP_DIR / "sounds" / "jackpot_soft.wav"
PLAY_FILE = APP_DIR / "cache" / "jackpot_play.wav"
RATE = 44100


def make_default(path: Path = DEFAULT):
    """Тихий «ритуальный» колокольчик: две ноты (ми и си), мягкая атака, плавное затухание."""
    path.parent.mkdir(parents=True, exist_ok=True)
    dur = 1.6
    t = np.arange(int(RATE * dur)) / RATE
    out = np.zeros_like(t)
    for start, freq, amp in ((0.00, 659.25, 1.0), (0.11, 987.77, 0.75)):   # E5, B5
        tt = np.clip(t - start, 0, None)
        env = (1 - np.exp(-tt / 0.012)) * np.exp(-tt / 0.45) * (t >= start)
        # колокол: основной тон + тихие обертоны, без резких высоких частот
        tone = (np.sin(2 * math.pi * freq * tt) + 0.28 * np.sin(2 * math.pi * freq * 2.01 * tt)
                + 0.08 * np.sin(2 * math.pi * freq * 3.98 * tt))
        out += amp * env * tone
    out *= 0.42 / np.max(np.abs(out))
    fade = np.minimum(1, (dur - t) / 0.25)                                   # без щелчка в конце
    _write(path, out * fade)


def _write(path: Path, samples):
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())


def prepare(src: str | None, volume: float) -> Path:
    """Готовит файл для проигрывания с нужной громкостью (только WAV 16 бит)."""
    src_path = Path(src) if src else DEFAULT
    if not src_path.exists():
        if src_path == DEFAULT:
            make_default()
        else:
            log.warning("Звук не найден: %s — беру стандартный", src_path)
            src_path = DEFAULT
            if not DEFAULT.exists():
                make_default()
    try:
        with wave.open(str(src_path), "rb") as w:
            if w.getsampwidth() != 2:
                return src_path  # не 16-бит — играем как есть, без регулировки громкости
            params = w.getparams()
            frames = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
        frames = np.clip(frames * max(0.0, min(1.0, volume)), -32768, 32767).astype("<i2")
        PLAY_FILE.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(PLAY_FILE), "wb") as w:
            w.setparams(params)
            w.writeframes(frames.tobytes())
        return PLAY_FILE
    except (wave.Error, EOFError, OSError) as e:
        log.warning("Не удалось прочитать звук (%s) — нужен обычный .wav", e)
        return src_path


def play(path: Path):
    if sys.platform != "win32" or not path:
        return
    try:
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception as e:
        log.warning("Звук не проигрался: %s", e)


if __name__ == "__main__":
    make_default()
    print("Создан", DEFAULT)
