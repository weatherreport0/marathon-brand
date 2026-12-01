"""Картинка для ЖК-экрана счётчика: прогресс проекта пиксельным шрифтом.

Надписи из «Словаря надписей»: KM 00.0 / 42.195 (финиш — защита проекта)
и PACE --:-- /KM (темп команды; прочерки — забег ещё не начат).
Под цифрами — бледные «восьмёрки», как у настоящего сегментного экрана.

    python screen_lcd.py   →   3d/tex/lcd_km.png
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"
OUT = HERE / "tex" / "lcd_km.png"

W, H = 2960, 1000           # как экран 3,4 × 1,15
LCD = (118, 126, 108)       # серо-зелёный фон экрана
INK = (14, 16, 12)          # тёмные пиксели
GHOST = (106, 114, 97)     # погасшие сегменты


def font(size, weight=700):
    f = ImageFont.truetype(str(FONTS / "PixelifySans.ttf"), size)
    try:
        f.set_variation_by_axes([weight])
    except (OSError, AttributeError):
        pass
    return f


def text(d, xy, s, f, ghost=False, anchor="ls"):
    """Надпись; ghost=True — под цифрами и прочерками бледные «восьмёрки».

    Каждый символ стоит в своей ячейке шириной с «8», чтобы погасшие
    сегменты совпадали с горящими, как у настоящего сегментного экрана.
    """
    if not ghost:
        d.text(xy, s, font=f, fill=INK, anchor=anchor)
        return
    x, y = xy
    if anchor[0] == "r":
        x -= sum(_cell(f, c) for c in s)
    for c in s:
        w = _cell(f, c)
        g = "8" if c.isdigit() or c == "-" else c
        for ch, col in ((g, GHOST), (c, INK)):
            d.text((x + (w - f.getlength(ch)) / 2, y), ch, font=f, fill=col, anchor="l" + anchor[1])
        x += w


def _cell(f, c):
    return max(f.getlength(c), f.getlength("8")) if (c.isdigit() or c == "-") else f.getlength(c)


def main():
    im = Image.new("RGB", (W, H), LCD)
    d = ImageDraw.Draw(im)
    big, mid, small = font(560), font(150), font(96, 500)

    text(d, (140, 250), "KM", mid)
    text(d, (130, 860), "00.0", big, ghost=True)
    # правая колонка: финиш и темп
    x = 2060
    d.rectangle((x - 60, 160, x - 52, 860), fill=INK)
    text(d, (x, 300), "/42.195", mid, ghost=True)
    text(d, (x, 520), "PACE", small)
    text(d, (x, 650), "--:--", mid, ghost=True)
    text(d, (x, 780), "/KM", small)
    # строка состояния сверху
    text(d, (W - 140, 120), "[PENDING..]", small, anchor="rs")

    # лёгкая тень пикселей на подложке экрана, как у настоящего ЖК
    shadow = im.filter(ImageFilter.GaussianBlur(6))
    im = Image.blend(im, shadow, 0.25)
    # едва заметная сетка пикселей
    d = ImageDraw.Draw(im)
    for gx in range(0, W, 10):
        d.line((gx, 0, gx, H), fill=(112, 120, 103), width=1)
    for gy in range(0, H, 10):
        d.line((0, gy, W, gy), fill=(112, 120, 103), width=1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT)
    print("->", OUT.name)


if __name__ == "__main__":
    main()
