"""Кладёт рендеры устройств на фирменную подложку, как на референсах.

    python compose.py      # все устройства из «05 Картинки/3D»: *_alpha.png → *.png

Подложка: тёмный фон, лаймовая рамка-уголок за предметом, сетка из квадратов,
поле точек, терракотовая плашка и одна микронадпись из словаря бренда.
Размер подложки берётся по рендеру; разметка задана для 1600 px и масштабируется.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from paths import IMAGES  # noqa: E402

OUT_DIR = IMAGES / "3D"
VOID, LINE, DIM = (18, 19, 23), (44, 45, 51), (142, 143, 148)
LIME, TERRA, MARBLE = (196, 240, 26), (210, 96, 42), (236, 232, 223)

# устройство → микронадпись в левом верхнем углу (из «Словаря надписей»)
DEVICES = {
    "lambda_unit": "SRC-ID N56.3269.E44.0059",
    "terminal": "NODE 4011 · EDGE 286",
    "counter": "KM 00.0/42.195",
    "courier": "MSG→ATHENS [UNSENT]",
    "vault": "VAULT [PENDING..]",
    "uplink": "UPLINK [OK]",
    "shell": "SHELL [RETAINED]",
    "relief": "ZONE 52 // VLG×OKA",
    "codex": "CODEX // NODE 4011 · EDGE 286",
    "exfil": "EXFIL [PENDING..]",
}


def compose(src: Path, dst: Path, label: str):
    dev = Image.open(src).convert("RGBA")
    S = dev.size[0]
    k = S / 1600

    def q(*v):
        return [round(x * k) for x in v]

    im = Image.new("RGBA", (S, S), VOID + (255,))
    d = ImageDraw.Draw(im)

    # лаймовый уголок: верхняя и правая стороны прямоугольника за предметом
    x0, y0, x1, y1, t = 470, 250, 1450, 1150, 34
    d.rectangle(q(x0, y0, x1, y0 + t), fill=LIME)
    d.rectangle(q(x1 - t, y0, x1, y1), fill=LIME)

    # сетка из квадратов слева
    for gx in range(110, 860 + 1, 70):
        d.line(q(gx, 430, gx, 1130), fill=LINE, width=max(1, round(2 * k)))
    for gy in range(430, 1130 + 1, 70):
        d.line(q(110, gy, 860, gy), fill=LINE, width=max(1, round(2 * k)))

    # поле точек снизу справа
    for py in range(1250, 1420, 22):
        for px in range(760, 1470, 22):
            d.rectangle(q(px, py, px + 3, py + 3), fill=DIM)

    # терракотовая плашка, как на монограмме
    d.rectangle(q(110, 1330, 330, 1380), fill=TERRA)

    mono = ImageFont.truetype(str(HERE / "fonts" / "JetBrainsMono-Medium.ttf"), round(26 * k))
    d.text(q(110, 140), f"[ {label} ]", font=mono, fill=MARBLE)
    d.text(q(1450, 1475), "MΛRΛTHON PROJECT", font=mono, fill=DIM, anchor="rs")

    im.alpha_composite(dev, (0, round(-20 * k)))
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(dst, optimize=True)
    print("->", dst.name, f"{S}x{S}")


if __name__ == "__main__":
    for name, label in DEVICES.items():
        src = OUT_DIR / f"{name}_alpha.png"
        if src.exists():
            compose(src, OUT_DIR / f"{name}.png", label)
