"""Картинка для экрана терминала: схема центра Нижнего Новгорода из OpenStreetMap.

Берёт те же данные и функции, что key/nn_map.py (Волга и Ока, улицы, трамвай,
мосты, Стрелка), рисует крупно и добавляет надписи интерфейса из словаря бренда.

    python screen_map.py   →   3d/tex/screen_nn.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "key"))
import nn_map  # noqa: E402
from shapely.geometry import box  # noqa: E402

OUT = HERE / "tex" / "screen_nn.png"
W, H = 2912, 1600  # пропорции рамки nn_map (400×220)
SS = 2              # рисуем вдвое крупнее и уменьшаем — линии гладкие

BG = (11, 12, 15)
WATER = (34, 38, 48)
ROAD_MINOR, ROAD, MAIN = (40, 42, 49), (52, 54, 61), (82, 84, 92)
LIME, MARBLE, TERRA, DIM = (196, 240, 26), (236, 232, 223), (210, 96, 42), (142, 143, 148)


def setup():
    nn_map.W, nn_map.H = W * SS, H * SS
    nn_map.FRAME = box(0, 0, W * SS, H * SS)


def parts(g):
    return [] if g.is_empty else list(getattr(g, "geoms", [g]))


def draw_lines(d, g, color, width):
    for ln in parts(g):
        if ln.geom_type != "LineString":
            continue
        pts = [tuple(p) for p in ln.coords]
        if len(pts) > 1:
            d.line(pts, fill=color, width=width, joint="curve")
            r = width / 2
            for x, y in (pts[0], pts[-1]):
                d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def main():
    setup()
    k = W * SS / 400  # во сколько раз крупнее исходной схемы
    im = Image.new("RGB", (W * SS, H * SS), BG)
    d = ImageDraw.Draw(im)

    water = nn_map.water()
    for p in parts(water):
        if p.geom_type != "Polygon":
            continue
        d.polygon([tuple(c) for c in p.exterior.coords], fill=WATER)
        for hole in p.interiors:
            d.polygon([tuple(c) for c in hole.coords], fill=BG)

    rd, bridges = nn_map.roads()
    draw_lines(d, rd["minor"], ROAD_MINOR, max(1, round(0.6 * k)))
    draw_lines(d, rd["mid"], ROAD, round(1.0 * k))
    draw_lines(d, rd["main"], MAIN, round(1.5 * k))
    draw_lines(d, nn_map.trams(), LIME, round(1.3 * k))
    draw_lines(d, nn_map.river_bridges(bridges, water), MARBLE, round(2.0 * k))

    sx, sy = nn_map.xy(*nn_map.STRELKA)
    s = 5 * k
    d.rectangle((sx - s, sy - s, sx + s, sy + s), fill=TERRA)

    im = im.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(im)

    # мониторные строки, как в роликах бренда
    for y in range(0, H, 4):
        d.line((0, y, W, y), fill=(0, 0, 0), width=1)

    mono = ImageFont.truetype(str(HERE / "fonts" / "JetBrainsMono-Medium.ttf"), 44)
    small = ImageFont.truetype(str(HERE / "fonts" / "JetBrainsMono-Medium.ttf"), 36)
    pad = 70
    # верхняя полоса интерфейса
    d.rectangle((0, 0, W, 120), fill=(18, 19, 23))
    d.text((pad, 60), "ZONE // VLG×OKA", font=mono, fill=MARBLE, anchor="lm")
    d.rectangle((W - pad - 300, 30, W - pad, 90), fill=LIME)
    d.text((W - pad - 150, 60), "[MAPPED]", font=mono, fill=(18, 19, 23), anchor="mm")
    # уголки рамки
    L, t = 90, 8

    def rect(x0, y0, x1, y1):
        d.rectangle((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), fill=MARBLE)

    for x, y, dx, dy in ((pad, 160, 1, 1), (W - pad, 160, -1, 1),
                         (pad, H - pad, 1, -1), (W - pad, H - pad, -1, -1)):
        rect(x, y, x + dx * L, y + dy * t)  # горизонтальная черта уголка
        rect(x, y, x + dx * t, y + dy * L)  # вертикальная
    # нижние подписи
    d.text((pad + 40, H - pad - 40), "NODE 4011 · EDGE 286", font=small, fill=DIM, anchor="ls")
    d.text((W - pad - 40, H - pad - 40), "SRC-ID N56.3269.E44.0059", font=small, fill=DIM, anchor="rs")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT)
    print("->", OUT)


if __name__ == "__main__":
    main()
