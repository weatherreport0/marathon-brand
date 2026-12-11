"""Доли такта трека Freedom → beats.json.

Темп ищется автокорреляцией огибающей всплесков громкости в первом припеве,
фаза — свёрткой огибающей по найденному периоду. Сильная доля (начало такта)
— та из четырёх фаз, что ближе всего к удару припева на 42,0 с.

    python beats.py
"""
import json
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TRACK = HERE.parent.parent / "06 Видео" / "Музыка" / "Freedom Pharrell williams.mp3"
OUT = HERE / "beats.json"
SR, HOP = 11025, 110          # огибающая ~100 точек в секунду
DROP = 42.0                   # удар первого припева, найден по громкости


def envelope(path):
    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path),
         "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
        capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768
    n = (len(x) - 2 * HOP) // HOP
    frames = np.lib.stride_tricks.sliding_window_view(x, 2 * HOP)[::HOP][:n]
    e = (frames ** 2).sum(axis=1)
    onset = np.maximum(0.0, np.diff(np.log(e + 1e-6), prepend=0.0))
    return onset, SR / HOP, len(x) / SR


def period(onset, fr, t0=42.0, t1=62.0):
    seg = onset[int(t0 * fr):int(t1 * fr)]
    seg = seg - seg.mean()
    ac = np.correlate(seg, seg, "full")[len(seg) - 1:]
    lags = np.arange(len(ac)) / fr
    m = (lags > 0.33) & (lags < 1.0)
    i = np.argmax(np.where(m, ac, -np.inf))
    # уточнение параболой между соседними отсчётами
    y0, y1, y2 = ac[i - 1], ac[i], ac[i + 1]
    d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    return (i + d) / fr


def phase(onset, fr, p, t0=21.0, t1=53.0):
    best, best_s = 0.0, -1.0
    for ph in np.arange(0.0, p, 0.005):
        ts = np.arange(t0 + ph, t1, p)
        idx = (ts * fr).astype(int)
        s = sum(onset[max(0, i - 2):i + 3].max() for i in idx)
        if s > best_s:
            best, best_s = ph, s
    return t0 + best


def main():
    onset, fr, dur = envelope(TRACK)
    p = period(onset, fr)
    first = phase(onset, fr, p)
    beats = np.arange(first - p * int(first / p), dur, p)
    k = int(np.argmin(np.abs(beats - DROP)))
    downs = beats[k % 4::4]
    data = {
        "track": TRACK.name,
        "period": round(float(p), 4),
        "bpm": round(60 / float(p), 2),
        "drop": round(float(beats[k]), 3),
        "beats": [round(float(b), 3) for b in beats],
        "downbeats": [round(float(b), 3) for b in downs],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"период {p:.4f} с ({60 / p:.2f} BPM), доля у удара {beats[k]:.3f} с,"
          f" тактов {len(downs)} -> {OUT.name}")


if __name__ == "__main__":
    main()
