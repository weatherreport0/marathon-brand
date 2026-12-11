"""Звуковая дорожка ролика по сетке timing.py.

Черновик (по умолчанию): трек до Enter → тишина на время вставок →
трек с удара припева → хвост с затуханием. → out/audio_draft.wav

    python audio.py
"""
import subprocess
import sys
from pathlib import Path

import timing as T

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
TRACK = HERE.parent.parent / "06 Видео" / "Музыка" / "Freedom Pharrell williams.mp3"
RATE = 48000
FADE_IN = 0.12      # мягкий вход в середине куплета
CLICK = 0.015       # срез без щелчка на нажатии Enter


def build_draft(dst=OUT / "audio_draft.wav", pause=True):
    """pause=False — без паузы на вставки: трек идёт подряд, удар припева ровно на Enter."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    a_len = T.ENTER
    b_len = T.END - T.RESUME
    if not pause:
        total = a_len + b_len
        fc = (f"[0:a]atrim={T.TRACK_IN}:{T.DROP_T + b_len:.4f},asetpts=PTS-STARTPTS,"
              f"afade=t=in:d={FADE_IN},afade=t=out:st={total - T.TAIL:.4f}:d={T.TAIL},aresample={RATE}[out]")
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(TRACK),
             "-filter_complex", fc, "-map", "[out]", "-ar", str(RATE), "-ac", "2", str(dst)],
            check=True)
        return dst
    fc = (
        f"[0:a]atrim={T.TRACK_IN}:{T.DROP_T},asetpts=PTS-STARTPTS,"
        f"afade=t=in:d={FADE_IN},afade=t=out:st={a_len - CLICK:.4f}:d={CLICK}[a];"
        f"anullsrc=r={RATE}:cl=stereo,atrim=0:{T.PAUSE}[gap];"
        f"[0:a]atrim={T.DROP_T}:{T.DROP_T + b_len:.4f},asetpts=PTS-STARTPTS,"
        f"afade=t=out:st={b_len - T.TAIL:.4f}:d={T.TAIL}[b];"
        f"[a][gap][b]concat=n=3:v=0:a=1,aresample={RATE}[out]"
    )
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(TRACK),
         "-filter_complex", fc, "-map", "[out]", "-ar", str(RATE), "-ac", "2", str(dst)],
        check=True)
    return dst


if __name__ == "__main__":
    p = build_draft()
    sys.stdout.reconfigure(encoding="utf-8")
    print("готово:", p)
