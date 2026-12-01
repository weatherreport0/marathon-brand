"""Картинка для бумаги «курьера»: весть в Афины, то есть наш запрос в министерство.

Надписи из «Словаря надписей»: MSG→ATHENS со статусом [UNSENT] —
когда запрос уйдёт, поменять STATUS на "[SENT]", потом на "[RECEIVED]".

    python screen_paper.py   →   3d/tex/paper_msg.png
"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "tex" / "paper_msg.png"
STATUS = "[UNSENT]"

W, H = 2300, 1560            # как лист между валиками: 2,3 × 1,56
PAPER = (236, 232, 223)      # мрамор бренда
INK = (24, 25, 29)
TERRA = (210, 96, 42)


def main():
    rnd = random.Random(490)
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    # волокна бумаги
    for _ in range(9000):
        x, y = rnd.randrange(W), rnd.randrange(H)
        v = rnd.randint(-10, 6)
        d.point((x, y), fill=tuple(c + v for c in PAPER))
    im = im.filter(ImageFilter.GaussianBlur(0.8))
    d = ImageDraw.Draw(im)

    mono = HERE / "fonts" / "JetBrainsMono-Medium.ttf"
    mont = HERE / "fonts" / "Montserrat-ExtraBold.ttf"
    big = ImageFont.truetype(str(mont), 250)
    mid = ImageFont.truetype(str(mono), 74)
    small = ImageFont.truetype(str(mono), 54)

    pad = 150
    # перфорация по краям, как у ленты телетайпа
    for y in range(60, H, 90):
        for x in (55, W - 55):
            d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=(214, 209, 199))
    d.text((pad, 250), "SRC-ID N56.3269.E44.0059", font=small, fill=INK)
    d.line((pad, 350, W - pad, 350), fill=INK, width=4)
    d.text((pad, 690), "MSG→ATHENS", font=big, fill=INK, anchor="ls")
    d.text((pad, 860), "KM 00.0/42.195", font=mid, fill=INK, anchor="ls")

    # штамп статуса: терракотовая рамка, чуть повёрнута
    st = Image.new("RGBA", (900, 300), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    sf = ImageFont.truetype(str(mono), 120)
    sd.rectangle((10, 10, 890, 290), outline=TERRA + (235,), width=14)
    sd.text((450, 150), STATUS, font=sf, fill=TERRA + (235,), anchor="mm")
    st = st.rotate(-6, expand=True, resample=Image.BICUBIC)
    im.paste(st, (pad - 10, 935), st)

    d.line((pad, H - 190, W - pad, H - 190), fill=INK, width=4)
    d.text((W - pad, H - 105), "MΛRΛTHON PROJECT", font=small, fill=INK, anchor="rs")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT)
    print("->", OUT.name)


if __name__ == "__main__":
    main()
