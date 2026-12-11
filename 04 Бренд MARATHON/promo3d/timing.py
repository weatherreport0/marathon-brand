"""Монтажная сетка промо-ролика: время ролика ↔ время трека, сцены S1–S10 в кадрах.

Все модули берут время отсюда, свои числа не заводят.
Сетка строится по сильным долям из beats.json (python beats.py):
  • ролик начинается с сильной доли за 8 тактов до удара припева;
  • на месте удара — нажатие Enter, музыка обрывается;
  • пауза PAUSE секунд — готовые вставки S7;
  • трек продолжается с удара припева, 4 такта, затем хвост TAIL с затуханием.

    python timing.py      — печатает таблицу
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FPS = 24
W, H = 1920, 1080
PAUSE = 5.0          # длительность вставок S7
BARS_BEFORE = 8      # тактов трека до удара
BARS_AFTER = 4       # тактов припева после паузы
TAIL = 2.3           # хвост с затуханием после последнего такта

_b = json.loads((HERE / "beats.json").read_text(encoding="utf-8"))
PERIOD = _b["period"]
BAR = 4 * PERIOD
DROP_T = _b["drop"]                       # удар припева в треке, с
_downs = _b["downbeats"]
_k = min(range(len(_downs)), key=lambda i: abs(_downs[i] - DROP_T))
TRACK_IN = _downs[_k - BARS_BEFORE]       # начало ролика в треке
TRACK_OUT = _downs[_k + BARS_AFTER]       # конец припева в треке

ENTER = DROP_T - TRACK_IN                 # нажатие Enter, время ролика
RESUME = ENTER + PAUSE                    # удар припева, время ролика
CHORUS_END = RESUME + (TRACK_OUT - DROP_T)
END = CHORUS_END + TAIL


def frame(t):
    """Время ролика (с) → номер кадра."""
    return round(t * FPS)


def track_time(t):
    """Время ролика → время трека (None внутри паузы)."""
    if t < ENTER:
        return TRACK_IN + t
    if t < RESUME:
        return None
    return DROP_T + (t - RESUME)


def bar(n):
    """Начало n-го такта ролика. Такты 0..7 — до Enter, 8.. — после паузы."""
    if n < BARS_BEFORE:
        return n * BAR
    return RESUME + (n - BARS_BEFORE) * BAR


def beats_in(t0, t1):
    """Все доли трека, попавшие в отрезок ролика [t0, t1), во времени ролика."""
    out = []
    for b in _b["beats"]:
        for t in (b - TRACK_IN, b - DROP_T + RESUME):
            if t0 <= t < t1 and track_time(t) is not None and abs(track_time(t) - b) < 1e-6:
                out.append(round(t, 3))
    return sorted(set(out))


# Сцены: (код, начало, конец, что) — время ролика в секундах
SCENES = [
    ("S1a", bar(0), bar(1), "Набережная: общий план с плитки"),
    ("S1b", bar(1), bar(2), "Герой идёт с работы"),
    ("S2a", bar(2), bar(3), "Подходит переполненный ПАЗ"),
    ("S2b", bar(3), bar(4), "Давка в салоне, героя выталкивают"),
    ("S3", bar(4), bar(5), "Двери закрываются перед лицом"),
    ("S4", bar(5), bar(6), "Автобус уходит, второй проезжает мимо"),
    ("S5", bar(6), bar(7), "Взгляд вверх, подъём камеры"),
    ("S6", bar(7), ENTER, "Команда в небе, Enter"),
    ("S7", ENTER, RESUME, "Пауза: готовые вставки"),
    ("S8", RESUME, bar(10), "Удар: волна и потоки над городом"),
    ("S9", bar(10), CHORUS_END, "Свободный ПАЗ, герой едет"),
    ("S10", CHORUS_END, END, "Финальная надпись, затухание"),
]


def scene(code):
    for c, t0, t1, _ in SCENES:
        if c == code:
            return t0, t1
    raise KeyError(code)


def frames(code):
    t0, t1 = scene(code)
    return frame(t0), frame(t1) - 1


LAST_FRAME = frame(END) - 1


if __name__ == "__main__":
    print(f"трек {TRACK_IN:.3f}–{DROP_T:.3f} | пауза {PAUSE} с | {DROP_T:.3f}–{TRACK_OUT:.3f} | хвост {TAIL} с")
    print(f"такт {BAR:.3f} с, Enter {ENTER:.3f} с (кадр {frame(ENTER)}),"
          f" удар {RESUME:.3f} с (кадр {frame(RESUME)}), конец {END:.3f} с, кадров {LAST_FRAME + 1}")
    for c, t0, t1, what in SCENES:
        tt = track_time(t0)
        tr = f"{tt:7.3f}" if tt is not None else "  пауза"
        print(f"{c:4} {t0:7.3f}–{t1:7.3f}  кадры {frame(t0):4}–{frame(t1) - 1:4}  трек {tr}  {what}")
