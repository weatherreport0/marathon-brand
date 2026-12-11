"""Вставка S7-1: ангиография (DSA) — тромб уходит, контраст заполняет сосудистое дерево.

Рентгеновский кадр: светло-серый фон с шумом, тёмные сосуды с мягким краем, тонкий катетер снизу.
Правая крупная ветвь обрывается на тромбе; после «выбивания» тромба тёмный контраст
прорастает по всей пустой половине дерева (фронт идёт по длине пути от корня).

    python insert_dsa.py            → out/inserts/dsa/0000.png … и out/inserts/dsa.mp4
    python insert_dsa.py --still    → только первый и последний кадр (быстрая проверка)
"""
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "inserts"
W, H = 1920, 1080
SS = 1                      # сосуды рисуются в полном размере, мягкость — размытием
FPS = 24
DUR = 2.5
N = round(DUR * FPS)        # 60 кадров

T_HOLD = 0.55               # до «удара»: закупорка, пульсация
T_FILL = 1.35               # за сколько контраст доходит до самых дальних ветвей
SEED = 7


class Seg:
    __slots__ = ("pts", "w0", "w1", "d0", "d1", "side")

    def __init__(self, pts, w0, w1, d0, d1, side):
        self.pts, self.w0, self.w1, self.d0, self.d1, self.side = pts, w0, w1, d0, d1, side


def chaikin(pts, it=3):
    for _ in range(it):
        out = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            out.append((0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]))
            out.append((0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]))
        out.append(pts[-1])
        pts = out
    return pts


def wiggle_path(x, y, ang, length, rng, steps=10, bend=0.30):
    pts = [(x, y)]
    step = length / steps
    for _ in range(steps):
        ang += rng.uniform(-bend, bend)
        x += math.cos(ang) * step
        y += math.sin(ang) * step
        pts.append((x, y))
    return chaikin(pts, 2), ang


def grow(segs, x, y, ang, length, width, dist, depth, rng, side, spread=0.55):
    """Рекурсивное дерево: каждая ветвь делится на 2–3 тонкие."""
    if depth == 0 or width < 0.7 or length < 5:
        return
    pts, end_ang = wiggle_path(x, y, ang, length, rng, steps=max(4, int(length / 14)))
    plen = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    w_end = width * 0.82
    segs.append(Seg(pts, width, w_end, dist, dist + plen, side))
    ex, ey = pts[-1]
    kids = 2 if rng.random() < 0.75 else 3
    for k in range(kids):
        a = end_ang + (k - (kids - 1) / 2) * spread * rng.uniform(0.7, 1.3) + rng.uniform(-0.15, 0.15)
        grow(segs, ex, ey, a, length * rng.uniform(0.62, 0.8), w_end * rng.uniform(0.6, 0.78),
             dist + plen, depth - 1, rng, side, spread * 1.02)


def build_tree():
    rng = random.Random(SEED)
    segs = []
    # ствол: снизу по центру-слева, изгиб «сифоном» вверх (как сонная артерия)
    trunk = chaikin([(860, 1130), (872, 1010), (905, 925), (872, 862), (884, 800), (930, 752), (950, 700)], 4)
    tl = sum(math.dist(trunk[i], trunk[i + 1]) for i in range(len(trunk) - 1))
    segs.append(Seg(trunk, 34, 28, 0.0, tl, "trunk"))
    bx, by = trunk[-1]
    # левая половина: несколько крупных ветвей влево и вверх — всегда заполнены
    for a, ln, w in ((-2.35, 190, 19), (-1.95, 220, 21), (-1.55, 200, 17), (-2.8, 170, 15)):
        grow(segs, bx, by, a, ln, w, tl, 8, rng, "left", spread=0.62)
    # правая крупная ветвь — та, что перекрыта тромбом
    grow(segs, bx, by, -0.40, 270, 22, tl, 9, rng, "right", spread=0.72)
    grow(segs, bx, by, -1.30, 200, 16, tl, 8, rng, "left", spread=0.58)
    return segs


def clot_point(segs):
    """Тромб — на первой правой ветви, на 55% её длины."""
    first = next(s for s in segs if s.side == "right")
    d = first.d0 + 0.55 * (first.d1 - first.d0)
    return first, d


def draw_frame(segs, front, clot_d, clot_seg, pulse, clot_alpha):
    """front — сколько контраста прошло по правой половине (в единицах длины пути)."""
    img = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(img)
    for s in segs:
        limit = s.d1 if s.side != "right" else front
        if s.side == "right" and s.d0 >= limit:
            continue
        # отрисовка кусками полилинии с плавной толщиной; отсечка по фронту контраста
        n = len(s.pts) - 1
        acc = s.d0
        for i in range(n):
            p, q = s.pts[i], s.pts[i + 1]
            L = math.dist(p, q)
            if s.side == "right" and acc >= limit:
                break
            t = i / n
            w = (s.w0 + (s.w1 - s.w0) * t) * pulse
            if s.side == "right" and acc + L > limit:
                f = (limit - acc) / L
                q = (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
            # чуть светлее на самом фронте — «свежий» контраст ещё не набрал плотность
            val = 255
            if s.side == "right" and limit - acc < 60:
                val = int(150 + 105 * max(0.0, (limit - acc) / 60))
            dr.line([p, q], fill=val, width=max(1, int(round(w))))
            r = w / 2
            dr.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=val)
            acc += L
    # тромб: тёмная «шапка» на обрыве ветви, круглый сгусток
    if clot_alpha > 0:
        acc = clot_seg.d0
        for i in range(len(clot_seg.pts) - 1):
            p, q = clot_seg.pts[i], clot_seg.pts[i + 1]
            L = math.dist(p, q)
            if acc + L >= clot_d:
                f = (clot_d - acc) / L
                cx, cy = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
                r = clot_seg.w0 * 0.75
                dr.ellipse([cx - r, cy - r * 0.8, cx + r * 1.2, cy + r * 0.8], fill=int(200 * clot_alpha))
                break
            acc += L
    return img


def xray(vessels, rng_np, t):
    """Тёмные сосуды на светло-сером фоне, мягкий край, зерно, виньетка."""
    soft = vessels.filter(ImageFilter.GaussianBlur(2.2))
    halo = vessels.filter(ImageFilter.GaussianBlur(9))
    v = np.asarray(soft, dtype=np.float32) / 255
    hv = np.asarray(halo, dtype=np.float32) / 255
    yy, xx = np.mgrid[0:H, 0:W]
    vig = 1 - 0.22 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    base = (0.86 + 0.03 * np.sin(xx / 310.0 + 0.6) * np.cos(yy / 260.0)) * vig
    img = base * (1 - 0.82 * v) * (1 - 0.10 * hv)
    # катетер: тонкая светлая линия по стволу снизу
    img += rng_np.normal(0, 0.035, (H, W))      # квантовый шум рентгена
    img = np.clip(img, 0, 1)
    return Image.fromarray((img * 255).astype(np.uint8), "L")


def catheter(img):
    dr = ImageDraw.Draw(img)
    pts = chaikin([(862, 1090), (873, 1005), (902, 930), (876, 878)], 4)
    dr.line(pts, fill=225, width=3, joint="curve")
    return img


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def main(still=False):
    segs = build_tree()
    clot_seg, clot_d = clot_point(segs)
    far = max(s.d1 for s in segs if s.side == "right")
    dst = OUT / "dsa"
    dst.mkdir(parents=True, exist_ok=True)
    rng_np = np.random.default_rng(1)
    frames = [0, N - 1] if still else range(N)
    for f in frames:
        t = f / FPS
        beat = 1 + 0.035 * max(0.0, math.sin(2 * math.pi * t / 0.8)) ** 3   # пульсация ~75 уд/мин
        if t < T_HOLD:
            front, clot_alpha = clot_d, 1.0
        else:
            k = ease((t - T_HOLD) / T_FILL)
            front = clot_d + (far - clot_d) * k
            clot_alpha = max(0.0, 1 - (t - T_HOLD) / 0.18)
        img = catheter(xray(draw_frame(segs, front, clot_d, clot_seg, beat, clot_alpha), rng_np, t))
        # медленный наезд камеры к месту тромба
        z = 1 + 0.06 * (t / DUR)
        cx, cy = 1000, 620
        w2, h2 = W / z, H / z
        cx = min(max(cx, w2 / 2), W - w2 / 2)
        cy = min(max(cy, h2 / 2), H - h2 / 2)
        box = (cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2)
        img = img.resize((W, H), Image.LANCZOS, box=box)
        img.convert("RGB").save(dst / f"{f:04d}.png")
    if not still:
        mp4 = OUT / "dsa.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(FPS),
                        "-i", str(dst / "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "16", str(mp4)], check=True)
        print("готово:", mp4)
    else:
        print("кадры:", dst / "0000.png", dst / f"{N - 1:04d}.png")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(still="--still" in sys.argv)
