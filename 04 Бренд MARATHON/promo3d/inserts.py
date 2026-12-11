"""Вставки S7 (пауза после Enter): ангиография 3,0 с + включение реактора 2,0 с.

Клипы пользователя (лежат в stock/, в git не идут):
  A — stock/angio_istock_2206042720.mp4 (768×432, без звука): 0,9–3,9 с — контраст заполняет сосуды;
  B — stock/reactor_m2.mp4 (1920×1080): 7,0–9,0 с — вспышка включения.
Стыки — простые склейки, без глитчей и шипения. Звук только у B: голос вырезан гейтом,
остаётся удар включения с 8,615 с (до него тишина).

    python inserts.py   → out/inserts/inserts.mp4 (5,0 с, 1920×1080, 24 к/с) и out/inserts/inserts.wav
"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

import timing as T

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "inserts"
STOCK = HERE / "stock"
A = STOCK / "angio_istock_2206042720.mp4"
B = STOCK / "reactor_m2.mp4"
A_IN, A_DUR = 0.9, 3.0
B_IN, B_DUR = 7.0, 2.0
B_HIT = 8.615                 # начало звука включения в клипе B (раньше — голос)
N = round(T.PAUSE * T.FPS)    # 120 кадров
NA = round(A_DUR * T.FPS)     # 72
NB = N - NA                   # 48
RATE = 48000


def video(dst=OUT / "inserts_video.mp4"):
    fc = (
        f"[0:v]trim={A_IN}:{A_IN + A_DUR + 0.2},setpts=PTS-STARTPTS,fps={T.FPS},"
        f"scale={T.W}:{T.H}:flags=lanczos,unsharp=5:5:0.6,setsar=1,trim=end_frame={NA}[a];"
        f"[1:v]trim={B_IN}:{B_IN + B_DUR + 0.2},setpts=PTS-STARTPTS,fps={T.FPS},"
        f"scale={T.W}:{T.H}:flags=lanczos,setsar=1,trim=end_frame={NB}[b];"
        f"[a][b]concat=n=2:v=1:a=0,format=yuv420p[v]"
    )
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(A), "-i", str(B),
                    "-filter_complex", fc, "-map", "[v]", "-frames:v", str(N), "-c:v", "libx264",
                    "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(T.FPS), str(dst)], check=True)
    return dst


def audio(dst=OUT / "inserts.wav"):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(B_IN), "-t", str(B_DUR), "-i", str(B),
                          "-ac", "2", "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    b = np.frombuffer(raw, np.int16).astype(np.float64).reshape(-1, 2) / 32768
    t = np.arange(len(b)) / RATE + B_IN
    gate = np.clip((t - (B_HIT - 0.01)) / 0.01, 0, 1)        # тишина до удара, вход 10 мс
    b = b * gate[:, None]
    tail = int(0.03 * RATE)
    b[-tail:] *= np.linspace(1, 0, tail)[:, None]
    out = np.zeros((int(T.PAUSE * RATE), 2))
    s = int(A_DUR * RATE)
    out[s:s + len(b)] = b[: len(out) - s]
    pcm = (np.clip(out, -1, 1) * 32767).astype(np.int16)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm.tobytes())
    return dst


def main():
    v, a = video(), audio()
    final = OUT / "inserts.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(v), "-i", str(a),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(final)], check=True)
    sys.stdout.reconfigure(encoding="utf-8")
    print("готово:", final)


if __name__ == "__main__":
    main()
