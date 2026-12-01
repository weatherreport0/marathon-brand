"""Переводит чёрно-белую картинку (силуэт на белом) в SVG-контур.

Белые линии внутри силуэта становятся прорезями (fill-rule evenodd),
поэтому сквозь них просвечивает фон — как процарапанные линии на вазе.
Использование:
    python tools/trace.py source/runner_chatgpt.webp svg/runner.svg [--threshold 128] [--upscale 2]
"""
import argparse
from pathlib import Path

import numpy as np
import potrace
from PIL import Image


def trace(src: Path, dst: Path, threshold: int, upscale: int):
    im = Image.open(src).convert("L")
    w, h = im.size
    if upscale > 1:
        im = im.resize((w * upscale, h * upscale), Image.LANCZOS)
    # potracer обводит «ложные» пиксели, поэтому передаём маску светлых областей
    bitmap = potrace.Bitmap(np.array(im) >= threshold)
    paths = bitmap.trace(turdsize=8 * upscale, alphamax=1.0, opticurve=True, opttolerance=0.3)

    k = 1 / upscale
    parts = []
    for curve in paths:
        sx, sy = curve.start_point.x, curve.start_point.y
        d = [f"M{sx * k:.1f},{sy * k:.1f}"]
        for seg in curve.segments:
            ex, ey = seg.end_point.x, seg.end_point.y
            if seg.is_corner:
                cx, cy = seg.c.x, seg.c.y
                d.append(f"L{cx * k:.1f},{cy * k:.1f}L{ex * k:.1f},{ey * k:.1f}")
            else:
                ax, ay, bx, by = seg.c1.x, seg.c1.y, seg.c2.x, seg.c2.y
                d.append(f"C{ax * k:.1f},{ay * k:.1f} {bx * k:.1f},{by * k:.1f} {ex * k:.1f},{ey * k:.1f}")
        parts.append("".join(d) + "Z")

    # обрезаем пустые поля вокруг фигуры
    ys, xs = np.nonzero(np.array(Image.open(src).convert("L")) < threshold)
    pad = 10
    x0, y0, x1, y1 = xs.min() - pad, ys.min() - pad, xs.max() + pad, ys.max() + pad
    dst.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {y0} {x1 - x0} {y1 - y0}" '
        f'width="{x1 - x0}" height="{y1 - y0}">\n'
        f'  <path id="runner" fill="currentColor" fill-rule="evenodd" d="{"".join(parts)}"/>\n</svg>\n',
        encoding="utf-8")
    print(f"{src.name} -> {dst} | контуров: {len(paths)} | рамка {x1 - x0}x{y1 - y0}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--threshold", type=int, default=128)
    ap.add_argument("--upscale", type=int, default=2)
    a = ap.parse_args()
    trace(a.src, a.dst, a.threshold, a.upscale)
