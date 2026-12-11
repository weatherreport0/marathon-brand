"""Сборка ролика из кадров сцен, вставок S7, финальной надписи и звука.

Черновик (по умолчанию): кадры 960×540 из out/draft/frames/####.png (глобальные номера timing.py).
Недостающие кадры заменяются серой карточкой с кодом сцены, S7 берётся из out/inserts/inserts.mp4.

    python render.py            → out/draft.mp4
    python render.py --final    → кадры из out/final/frames/ (1920×1080) → 06 Видео/…
"""
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import timing as T

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
TITLE = "Модель общественного транспорта\nНижнего Новгорода"
FONT = Path(r"C:\Windows\Fonts\segoeuib.ttf")


def scene_of(f):
    for code, t0, t1, _ in T.SCENES:
        if T.frame(t0) <= f < T.frame(t1):
            return code
    return "?"


def placeholder(size, f):
    im = Image.new("RGB", size, (58, 60, 66))
    d = ImageDraw.Draw(im)
    fnt = ImageFont.truetype(str(FONT), size[1] // 9)
    d.text((size[0] // 2, size[1] // 2), f"{scene_of(f)}  ·  кадр {f}", fill=(170, 172, 180), font=fnt, anchor="mm")
    return im


def title_overlay(im, f):
    f0, f1 = T.frames("S10")
    if f < f0:
        return im
    a = min(1.0, (f - f0) / 14)                       # проявление ~0,6 с
    w, h = im.size
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fnt = ImageFont.truetype(str(FONT), h // 16)
    d.multiline_text((w // 2, int(h * 0.78)), TITLE, fill=(255, 246, 232, int(235 * a)), font=fnt,
                     anchor="mm", align="center", spacing=h // 90)
    return Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")


def build(final=False, inserts=False):
    """inserts=False (решение пользователя 2026-12-02): S7 вырезается целиком, музыка идёт без паузы,
    удар припева звучит ровно на Enter. Сцены рендерятся в прежней нумерации, кадры S8+ сдвигаются при сборке."""
    src = OUT / ("final" if final else "draft") / "frames"
    size = (2560, 1440) if final else (T.W // 2, T.H // 2)      # чистовик — 1440p (final.py)
    tmp = OUT / ("_seq_final" if final else "_seq_draft")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    s7a, s7b = T.frames("S7")
    ins = tmp / "_ins"
    ins.mkdir()
    if inserts:   # вставки S7 → кадры
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(OUT / "inserts" / "inserts.mp4"),
                        "-vf", f"scale={size[0]}:{size[1]}", str(ins / "%04d.png")], check=True)
    missing = []
    n = 0
    for f in range(T.LAST_FRAME + 1):
        if not inserts and s7a <= f <= s7b:
            continue
        if s7a <= f <= s7b:
            im = Image.open(ins / f"{f - s7a + 1:04d}.png").convert("RGB")
        else:
            p = src / f"{f:04d}.png"
            if p.exists():
                im = Image.open(p).convert("RGB")
                if im.size != size:
                    im = im.resize(size, Image.LANCZOS)
            else:
                im = placeholder(size, f)
                missing.append(f)
        title_overlay(im, f).save(tmp / f"{n:04d}.png")
        n += 1
    shutil.rmtree(ins)
    import audio
    music = audio.build_draft(pause=inserts)
    mix = OUT / "audio_mix.wav"
    if inserts:   # трек с паузой + звуки вставок в паузе
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(music),
                        "-i", str(OUT / "inserts" / "inserts.wav"), "-filter_complex",
                        f"[1:a]adelay={int(T.ENTER * 1000)}|{int(T.ENTER * 1000)}[i];"
                        f"[0:a][i]amix=inputs=2:normalize=0:duration=first[a]",
                        "-map", "[a]", str(mix)], check=True)
    else:
        shutil.copyfile(music, mix)
    dst = OUT / ("final.mp4" if final else "draft.mp4")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(T.FPS),
                    "-i", str(tmp / "%04d.png"), "-i", str(mix), "-c:v", "libx264", "-crf", "18" if final else "23",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(dst)], check=True)
    shutil.rmtree(tmp)
    return dst, missing


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dst, missing = build(final="--final" in sys.argv, inserts="--inserts" in sys.argv)
    gaps = len(missing)
    print(f"готово: {dst}; недостающих кадров {gaps}" + (f" (с {missing[0]} по {missing[-1]})" if gaps else ""))
