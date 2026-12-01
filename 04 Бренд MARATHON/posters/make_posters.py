"""Серия постеров MΛRΛTHON PROJECT, 1080×1350. Без этапов и планов — чистая айдентика.

Фото: амфоры из открытой коллекции The Met (CC0), спутниковый снимок NASA HLS (общественное достояние).
Запуск: python posters/make_posters.py            — все
        python posters/make_posters.py p01 p05    — выбранные
Результат: PNG и _обзор.png — в «05 Картинки/Постеры», SVG — в posters/out
"""
import math
import subprocess
import sys
from pathlib import Path

import contourpy
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
sys.path.insert(0, str(BRAND / "concepts"))
sys.path.insert(0, str(BRAND / "key"))
sys.path.insert(0, str(BRAND / "templates"))
sys.path.insert(0, str(BRAND / "tools"))
import fx  # noqa: E402
from make_concepts import COMMON_DEFS, DIM, LIME, MARBLE, TERRA, VOID, logo  # noqa: E402
from make_key import EXTRA_DEFS, crt  # noqa: E402
from make_sheets import text_width  # noqa: E402
from paths import POSTERS_DIR  # noqa: E402

W, H = 1080, 1350
ASSETS = HERE / "assets"
OUT = HERE / "out"
MET = BRAND / "source" / "met"
SAT = BRAND / "source" / "sat" / "nn_2024-06-11.jpg"
STEEL = "#3B3C42"


# ---------------- общие куски ----------------
def doc(content, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {W} {H}" width="{W}" height="{H}"><defs>{COMMON_DEFS}{EXTRA_DEFS}{defs}</defs>{content}</svg>')


def image(path, x=0, y=0, w=W, h=H, opacity=1):
    return f'<image href="{Path(path).as_uri()}" x="{x}" y="{y}" width="{w}" height="{h}" opacity="{opacity}" preserveAspectRatio="none"/>'


def asset(name, im):
    ASSETS.mkdir(exist_ok=True)
    p = ASSETS / f"{name}.png"
    im.save(p)
    return p


def mono(x, y, text, size=18, fill=MARBLE, anchor="start", ls=1.5, weight=400, extra=""):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="JetBrainsMono" font-size="{size}" '
            f'font-weight="{weight}" letter-spacing="{ls}" fill="{fill}" {extra}>{text}</text>')


def tektur(x, y, text, size, fill, anchor="start", ls=0, extra=""):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="Tektur" font-weight="800" '
            f'font-size="{size}" letter-spacing="{ls}" fill="{fill}" {extra}>{text}</text>')


def serif(x, y, text, size, fill, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="PlayfairDisplay" font-weight="500" '
            f'font-size="{size}" fill="{fill}" {extra}>{text}</text>')


def sticker(x, y, text, bg, fg, size=20, pad=16, h=44):
    w = text_width(text, "JetBrainsMono", size) + size * 0.08 * len(text) + pad * 2
    return (f'<rect x="{x}" y="{y}" width="{w:.0f}" height="{h}" fill="{bg}"/>'
            + mono(x + pad, y + h / 2 + size * 0.36, text, size, fg, ls=size * 0.08))


def reg(x, y, label, color, right=False, size=15):
    sq = x - 46 if right else x + 38
    tx = x - 56 if right else x + 56
    return (f'<path d="M{x - 28},{y} H{x + 28} M{x},{y - 28} V{y + 28}" stroke="{color}" stroke-width="2"/>'
            f'<rect x="{sq}" y="{y - 4}" width="8" height="8" fill="{color}"/>'
            + mono(tx, y + 5, label, size, color, "end" if right else "start"))


def vstrip(x, y, text, color, size=20):
    return tektur(0, 0, text, size, color, ls=4, extra=f'transform="translate({x},{y}) rotate(90)"')


def runner_use(tx, ty, k, color=VOID):
    return f'<g transform="translate({tx},{ty}) scale({k})"><use href="#R" color="{color}"/></g>'


# ---------------- постеры ----------------
def p01_orbit():
    """Спутник: Стрелка в двухцветном лайме, прицел на слиянии рек."""
    src = Image.open(SAT)
    sx, sy = 964 / src.width, 727 / src.height           # Стрелка на снимке
    zoom = 1.3
    scale = max(W / src.width, H / src.height) * zoom
    x0 = min(max(src.width * scale * sx - W / 2, 0), src.width * scale - W)
    y0 = min(max(src.height * scale * sy - H / 2 + 120, 0), src.height * scale - H)
    img = src.resize((int(src.width * scale), int(src.height * scale)), Image.LANCZOS).crop(
        (int(x0), int(y0), int(x0) + W, int(y0) + H))
    img = fx.duotone(img, VOID, LIME, contrast=1.7, gamma=1.15)
    px, py = 964 * scale - x0, 727 * scale - y0
    a = asset("p01_sat", img)
    content = f"""
{image(a)}
<g stroke="{VOID}" stroke-width="1.5" fill="none" opacity=".9">
  <path d="M0,{py:.0f} H{W} M{px:.0f},0 V{H}"/>
  <circle cx="{px:.0f}" cy="{py:.0f}" r="46"/><circle cx="{px:.0f}" cy="{py:.0f}" r="120" stroke-dasharray="4 8"/>
</g>
<rect x="{px - 7:.0f}" y="{py - 7:.0f}" width="14" height="14" fill="{TERRA}"/>
{sticker(px + 30, py - 76, "VLG×OKA [LOCK]", VOID, LIME, 18)}
{sticker(60, 60, "HLS S30 / 11.06.2024", VOID, MARBLE, 18)}
{sticker(60, 112, "ALT 786 KM", MARBLE, VOID, 18)}
{vstrip(1046, 200, "N56.3269 × E44.0059 × N56.3269 × E44.0059 ×", VOID, 18)}
<rect x="0" y="{H - 170}" width="{W}" height="170" fill="{VOID}"/>
{logo(60, H - 140, 0.75, MARBLE, LIME)}
{mono(60, H - 32, "SRC: NASA HLS / COPERNICUS SENTINEL-2", 14, DIM)}
{mono(W - 60, H - 32, "ΔΡΟΜΟΣ", 18, TERRA, "end", 6)}
{crt(.32, .22)}"""
    return doc(content)


def p02_530bc():
    """Бегуны с амфоры Эвфилета крупно, срезы-глитч."""
    src = Image.open(MET / "orig_248902_4.jpg").convert("RGB")
    img = fx.crop_cover(src, W, H, cx=0.42, cy=0.5, zoom=1.05)
    img = fx.duotone(img, VOID, TERRA, contrast=1.5, gamma=0.9)
    img = fx.glitch(img, slices=8, max_shift=90, seed=5, tint=LIME, y_range=(180, 860))
    a = asset("p02_runners", img)
    content = f"""
{image(a)}
<rect x="0" y="0" width="{W}" height="{H}" fill="url(#vig)"/>
{logo(60, 60, 0.42, MARBLE, LIME)}
{mono(W - 60, 88, "Λ-490", 22, MARBLE, "end", 3)}
<rect x="0" y="{H - 420}" width="{W}" height="2" fill="{LIME}"/>
{serif(52, H - 190, "530 BC", 250, MARBLE)}
{sticker(60, H - 130, "SRC MET 14.130.12", LIME, VOID, 20)}
{sticker(60, H - 78, "EUPHILETOS PAINTER", VOID, MARBLE, 20)}
{mono(W - 60, H - 52, "ΔΡΟΜΟΣ", 26, LIME, "end", 8)}
{crt(.3, .24)}"""
    return doc(content)


def p03_stadion():
    """Беговые дорожки на терракоте и огромное 42.195."""
    lanes = []
    cx, top, r0, lw = 600, 300, 250, 36
    for i in range(9):
        r = r0 + i * lw
        lanes.append(f'<path d="M{cx - r},{H + 50} V{top} A{r},{r} 0 0 1 {cx + r},{top} V{H + 50}" '
                     f'fill="none" stroke="{MARBLE}" stroke-width="{3 if i in (0, 8) else 2}"/>')
    nums = "".join(tektur(cx + r0 + i * lw + lw / 2, 1180, str(i + 1), 26, MARBLE, "middle") for i in range(8))
    nums += "".join(tektur(cx - r0 - i * lw - lw / 2, 1180, str(i + 1), 26, MARBLE, "middle") for i in range(8))
    big = 300
    content = f"""
<rect width="{W}" height="{H}" fill="{TERRA}"/>
{''.join(lanes)}
<path d="M{cx - r0 - 8 * lw},1120 H{cx - r0} M{cx + r0},1120 H{cx + r0 + 8 * lw}" stroke="{MARBLE}" stroke-width="6"/>
{nums}
{tektur(W / 2, 760, "42.195", big, VOID, "middle", -6)}
{sticker(W / 2 - 64, 800, "KM", VOID, LIME, 26, 18, 52)}
{mono(60, 90, "ΣΤΑΔΙΟΝ", 26, VOID, ls=8)}
{mono(W - 60, 90, "LANE 1—8", 20, VOID, "end", 3)}
{logo(60, H - 110, 0.55, VOID, LIME)}
{mono(W - 60, H - 64, "MΛRΛTHON PROJECT", 18, VOID, "end", 3)}
{crt(.26, .2)}"""
    return doc(content)


def p04_contour():
    """Топографические линии и контур огромной Λ."""
    field = fx.contour_field(W // 3, H // 3, seed=11, octaves=4)
    gen = contourpy.contour_generator(z=field)
    paths = []
    for i, lev in enumerate(np.linspace(0.04, 0.96, 34)):
        for line in gen.lines(lev):
            if len(line) < 6:
                continue
            d = "M" + " L".join(f"{x * 3:.1f},{y * 3:.1f}" for x, y in line[::2])
            major = i % 5 == 0
            color = TERRA if i == 20 else LIME
            paths.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{2.2 if major else 1}" opacity="{1 if major else .55}"/>')
    lam = '<path d="M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z"/>'
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{''.join(paths)}
<g transform="translate(140,330) scale(8)" fill="none" stroke="{MARBLE}" stroke-width=".35">{lam}</g>
{sticker(60, 60, "TERRAIN [SYNTH]", LIME, VOID, 18)}
{mono(W - 60, 88, "CONTOUR Δ 25", 18, DIM, "end")}
{reg(80, 1170, "ELEV SCAN . . . OK..", LIME)}
<rect x="0" y="{H - 110}" width="{W}" height="110" fill="{VOID}"/>
{logo(60, H - 90, 0.6, MARBLE, LIME)}
{mono(W - 60, H - 44, "ΔΡΟΜΟΣ", 20, TERRA, "end", 6)}
{crt(.3, .22)}"""
    return doc(content)


def p05_type():
    """Чистая типографика: 42 / .195 во всю ширину."""
    s1 = 760
    content = f"""
<rect width="{W}" height="{H}" fill="{LIME}"/>
{tektur(-30, 700, "42", s1, VOID, ls=-30)}
{tektur(W + 20, 1090, ".195", 420, VOID, "end", -14)}
<rect x="60" y="1150" width="{W - 120}" height="2" fill="{VOID}"/>
<g>
  {mono(60, 1196, "26.2 MI", 20, VOID)}
  {mono(330, 1196, "490 BC → 1908", 20, VOID)}
  {mono(660, 1196, "ΜΑΡΑΘΩΝ → ΑΘΗΝΑΙ", 20, VOID)}
</g>
{sticker(60, 60, "KM", VOID, LIME, 26, 18, 52)}
{mono(W - 60, 92, "PACE --:-- /KM", 20, VOID, "end")}
<rect x="0" y="{H - 100}" width="{W}" height="100" fill="{VOID}"/>
{tektur(60, H - 36, "MΛRΛTHON PROJECT", 32, LIME, ls=3)}
<g transform="translate({W - 120},{H - 82}) scale(0.6)" fill="{TERRA}"><path d="M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z"/></g>
{crt(.28, .2)}"""
    return doc(content)


def p06_halftone():
    """Амфора Никия полутоновыми точками, светлая гамма."""
    src = Image.open(MET / "orig_255627_0.jpg").convert("RGB")
    img = fx.crop_cover(src, 860, 1075, cx=0.5, cy=0.45, zoom=1.0)
    ht = fx.halftone(img, 11, VOID, MARBLE, clean=0.22)
    a = asset("p06_halftone", ht)
    lam = '<path d="M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z"/>'
    content = f"""
<rect width="{W}" height="{H}" fill="{MARBLE}"/>
<g transform="translate(160,210) scale(7.6)" fill="{TERRA}">{lam}</g>
<g style="mix-blend-mode:multiply">{image(a, 110, 135, 860, 1075)}</g>
{sticker(60, 60, "SRC MET 1978.11.13", VOID, MARBLE, 18)}
{mono(W - 60, 90, "C. 560 BC", 22, VOID, "end", 3)}
<rect x="0" y="{H - 145}" width="{W}" height="2" fill="{VOID}"/>
{logo(60, H - 118, 0.72, VOID, TERRA)}
{mono(W - 60, H - 40, "ΔΡΟΜΟΣ", 20, TERRA, "end", 6)}
{crt(.18, .2)}"""
    return doc(content)


def p07_network():
    """Схема города в светлой гамме, крупно."""
    nn = (BRAND / "key" / "nn_map.svg").read_text(encoding="utf-8")
    for a, b in [("#2C2E36", "#D3CBB8"), ("#34353C", "#BDB6A6"), ("#4A4B52", "#8A8478"),
                 ('stroke="#C4F01A"', f'stroke="{TERRA}"'), ('fill="#121317" stroke', f'fill="{MARBLE}" stroke'),
                 ("#ECE8DF", VOID), ('fill="#D2602A"', f'fill="{VOID}"')]:
        nn = nn.replace(a, b)
    content = f"""
<rect width="{W}" height="{H}" fill="{MARBLE}"/>
<g transform="translate(-300,170) scale(3.6)">{nn}</g>
<rect x="0" y="0" width="{W}" height="300" fill="{MARBLE}"/>
{serif(56, 200, "VLG × OKA", 150, VOID)}
{mono(60, 250, "NODE 4011 · EDGE 286", 22, VOID)}
{sticker(60, 60, "GRID [ROUTED]", VOID, MARBLE, 18)}
{mono(W - 60, 88, "52", 30, TERRA, "end", 0, 800)}
<rect x="0" y="{H - 120}" width="{W}" height="120" fill="{VOID}"/>
{logo(60, H - 96, 0.62, MARBLE, LIME)}
{mono(W - 60, H - 48, "SRC: OPENSTREETMAP", 14, DIM, "end")}
{crt(.16, .18)}"""
    return doc(content)


def p08_helmet():
    """Только шлем гонца, огромный, со срезами."""
    k = 11.5
    tx, ty = -1150, -40
    bands = [(220, 60, 46), (430, 26, -70), (640, 44, 30), (900, 18, -40)]
    clips = "".join(f'<clipPath id="hb{i}"><rect x="0" y="{y}" width="{W}" height="{h}"/></clipPath>'
                    for i, (y, h, _) in enumerate(bands))
    slices = "".join(f'<g clip-path="url(#hb{i})" transform="translate({dx},0)">'
                     f'<rect x="{-dx}" y="{y}" width="{W}" height="{h}" fill="{LIME}"/>{runner_use(tx, ty, k)}</g>'
                     for i, (y, h, dx) in enumerate(bands))
    mosaic = "".join(f'<rect x="{60 + c * 22}" y="{1090 + r * 22}" width="17" height="17" fill="{[VOID, LIME, MARBLE, TERRA][(r * 7 + c * 3) % 4]}"/>'
                     for r in range(3) for c in range(9) if (r * 5 + c * 2) % 3)
    content = f"""
<rect width="{W}" height="{H}" fill="{TERRA}"/>
{runner_use(tx, ty, k)}
{slices}
{sticker(60, 60, "RUNNER [RETAINED]", VOID, LIME, 18)}
{mono(W - 60, 88, "Λ-490", 22, VOID, "end", 3)}
<g>{mosaic}</g>
<rect x="0" y="{H - 120}" width="{W}" height="120" fill="{VOID}"/>
{logo(60, H - 96, 0.62, MARBLE, LIME)}
{mono(W - 60, H - 48, "ΔΡΟΜΟΣ", 20, TERRA, "end", 6)}
{crt(.3, .22)}"""
    return doc(content, clips)


def p09_meander():
    """Стена меандра и лаймовое окно."""
    defs = (f'<pattern id="bigmeander" width="120" height="120" patternUnits="userSpaceOnUse">'
            f'<path d="M6,114 V6 H102 V90 H42 V42 H72 V66" fill="none" stroke="{TERRA}" stroke-width="15" stroke-linecap="square"/></pattern>')
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
<rect width="{W}" height="{H}" fill="url(#bigmeander)"/>
<rect x="120" y="360" width="840" height="520" fill="{LIME}"/>
<rect x="120" y="360" width="840" height="520" fill="url(#dots)" opacity=".12"/>
{logo(180, 520, 0.81, VOID, TERRA)}
{tektur(184, 700, "PROJECT", 46, VOID, ls=18)}
{mono(184, 820, "ΔΡΟΜΟΣ · ΜΑΡΑΘΩΝ · 42.195", 20, VOID, ls=3)}
<rect x="120" y="880" width="840" height="56" fill="{VOID}"/>
{mono(146, 916, "SYS SCAN [YES] . . . . . . . . . . . OK..", 18, LIME)}
{crt(.3, .2)}"""
    return doc(content, defs)


def p10_signal():
    """Лучи от точки слияния — весть уходит в Афины."""
    ox, oy = 170, 1050
    rays = []
    for i in range(46):
        ang = math.radians(-88 + i * 1.95)
        x2, y2 = ox + 2200 * math.cos(ang), oy + 2200 * math.sin(ang)
        rays.append(f'<path d="M{ox},{oy} L{x2:.0f},{y2:.0f}" stroke="{LIME if i % 6 else TERRA}" '
                    f'stroke-width="{2 if i % 6 else 3}" opacity="{.35 if i % 6 else .9}"/>')
    rings = "".join(f'<circle cx="{ox}" cy="{oy}" r="{r}" fill="none" stroke="{MARBLE}" stroke-width="1.5" opacity=".35" stroke-dasharray="3 9"/>'
                    for r in range(120, 1600, 140))
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{''.join(rays)}{rings}
<circle cx="{ox}" cy="{oy}" r="18" fill="{LIME}"/><circle cx="{ox}" cy="{oy}" r="40" fill="none" stroke="{LIME}" stroke-width="3"/>
{serif(60, 300, "MSG", 220, MARBLE)}
{serif(60, 500, "→ ATHENS", 150, MARBLE)}
{sticker(64, 540, "[UNSENT]", TERRA, VOID, 24, 18, 52)}
{mono(ox + 60, oy + 8, "ORIGIN N56.3269 E44.0059", 18, LIME)}
{mono(ox + 60, oy + 38, "DEST   N37.9838 E23.7275", 18, DIM)}
{sticker(W - 330, 60, "UPLINK [OK]", LIME, VOID, 18)}
<rect x="0" y="{H - 110}" width="{W}" height="110" fill="{VOID}"/>
{logo(60, H - 90, 0.6, MARBLE, LIME)}
{mono(W - 60, H - 44, "ΔΡΟΜΟΣ", 20, TERRA, "end", 6)}
{crt(.3, .22)}"""
    return doc(content)


POSTERS = {name: fn for name, fn in globals().items() if name[:1] == "p" and name[1:3].isdigit()}


def overview():
    files = sorted(POSTERS_DIR.glob("p[0-9][0-9]_*.png"))
    tw, th, cols = 270, 338, 5
    rows = math.ceil(len(files) / cols)
    sheet = Image.new("RGB", (cols * (tw + 10) + 10, rows * (th + 10) + 10), (14, 14, 16))
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGB").resize((tw, th), Image.LANCZOS)
        sheet.paste(im, (10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 10)))
    sheet.save(POSTERS_DIR / "_обзор.png")


if __name__ == "__main__":
    import series2  # вторая серия p11–p20
    import series3  # третья серия p21–p30
    POSTERS.update(series2.POSTERS)
    POSTERS.update(series3.POSTERS)
    OUT.mkdir(exist_ok=True)
    want = sys.argv[1:]
    for name, fn in POSTERS.items():
        if want and not any(name.startswith(w) for w in want):
            continue
        f = OUT / f"{name}.svg"
        f.write_text(fn(), encoding="utf-8")
        subprocess.run([sys.executable, str(BRAND / "tools" / "render.py"), str(f), str(POSTERS_DIR / f"{name}.png")], check=True)
    overview()
