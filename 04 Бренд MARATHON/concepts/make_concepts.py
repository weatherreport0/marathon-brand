"""Три концепт-постера 1080×1080 для выбора направления бренда.

A — «Пиксельный гонец»: пиксельный бегун, сканлайны, шлейф-глитч.
B — «Кислотный постер»: лаймовый фон, огромный обрезанный логотип, наклейки.
C — «Графический реализм»: амфора на мраморе, глитч-срезы, баннер как в игре.
Запуск: python concepts/make_concepts.py  (PNG рендерит tools/render.py)
"""
import random
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
VOID, PANEL, MARBLE, DIM, LIME, TERRA = "#121317", "#1A1B20", "#ECE8DF", "#8E8F94", "#C4F01A", "#D2602A"

# --- бегун из svg/runner.svg (векторизован из картинки ChatGPT), вписан в рамку 220×260.
# Процарапанные линии — прорези в контуре, сквозь них виден фон, поэтому #Ri пустой.
src = (BRAND / "svg" / "runner.svg").read_text(encoding="utf-8")
vx, vy, vw, vh = map(float, re.search(r'viewBox="([^"]+)"', src).group(1).split())
path = re.search(r'<path[^>]*/>', src).group(0)
k = 260 / vh
RUNNER_DEFS = f"""
<g id="R" transform="translate({(220 - vw * k) / 2:.1f},0) scale({k:.4f}) translate({-vx},{-vy})">{path}</g>
<g id="Ri"></g>"""

# --- логотип из svg/logo.svg
logo_src = (BRAND / "svg" / "logo.svg").read_text(encoding="utf-8")
LETTERS = re.search(r'<g fill="[^"]+" fill-rule="evenodd">(.*?)</g>', logo_src, re.S).group(1)
LAMBDAS = re.search(r'<g fill="#C4F01A">(.*?)</g>', logo_src, re.S).group(1)


def logo(x, y, scale, base, accent):
    return (f'<g transform="translate({x},{y}) scale({scale})"><g fill="{base}" fill-rule="evenodd">{LETTERS}</g>'
            f'<g fill="{accent}">{LAMBDAS}</g></g>')


COMMON_DEFS = f"""
<filter id="grain" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="3" seed="7" stitchTiles="stitch"/>
  <feColorMatrix type="saturate" values="0"/>
</filter>
<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="2" fill="#000" opacity=".28"/></pattern>
<pattern id="dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="6" cy="6" r="2.2" fill="{VOID}"/></pattern>
<pattern id="meander" width="40" height="40" patternUnits="userSpaceOnUse">
  <path d="M2,38 V2 H34 V30 H14 V14 H24 V22" fill="none" stroke="{TERRA}" stroke-width="5" stroke-linecap="square"/>
</pattern>
{RUNNER_DEFS}"""


def grain(opacity=.16):
    return f'<rect width="1080" height="1080" filter="url(#grain)" opacity="{opacity}" style="mix-blend-mode:overlay"/>'


def reg(x, y, label, color, right=False):
    """Метка-прицел: перекрестие, квадратик и подпись."""
    sq = x - 46 if right else x + 38
    tx = x - 56 if right else x + 56
    anchor = "end" if right else "start"
    return (f'<g stroke="{color}" stroke-width="2"><path d="M{x - 28},{y} H{x + 28} M{x},{y - 28} V{y + 28}"/></g>'
            f'<rect x="{sq}" y="{y - 4}" width="8" height="8" fill="{color}"/>'
            f'<text x="{tx}" y="{y + 5}" text-anchor="{anchor}" font-family="JetBrainsMono" font-size="15" '
            f'letter-spacing="1.5" fill="{color}">{label}</text>')


def svg(content, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1080" width="1080" height="1080">'
            f'<defs>{COMMON_DEFS}{defs}</defs>{content}</svg>')


# ---------------- A: пиксельный гонец ----------------
def pixel_runner(cell, x0, y0, color):
    """Растеризует силуэт бегуна в крупные пиксели."""
    tmp = HERE / "_runner_mask.svg"
    tmp.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 260" width="440" height="520">'
        f'<rect width="220" height="260" fill="#fff"/><defs>{RUNNER_DEFS}</defs>'
        f'<use href="#R" color="#000"/></svg>', encoding="utf-8")
    png = HERE / "_runner_mask.png"
    subprocess.run([sys.executable, str(BRAND / "tools" / "render.py"), str(tmp), str(png)], check=True,
                   capture_output=True)
    im = Image.open(png).convert("L").resize((44, 52), Image.BILINEAR)
    tmp.unlink(); png.unlink()
    out = []
    for yy in range(im.height):
        for xx in range(im.width):
            if im.getpixel((xx, yy)) < 140:
                out.append(f'<rect x="{x0 + xx * cell}" y="{y0 + yy * cell}" width="{cell}" height="{cell}"/>')
    return f'<g fill="{color}">{"".join(out)}</g>'


def concept_a():
    random.seed(3)
    px = pixel_runner(13, 250, 190, VOID)
    trail = "".join(
        f'<g opacity="{op}" clip-path="url(#band{i})" transform="translate({-dx},0)">{pixel_runner(13, 250, 190, LIME)}</g>'
        for i, (dx, op) in enumerate([(78, .9), (150, .55), (214, .3)]))
    bands = "".join(
        f'<clipPath id="band{i}"><rect x="0" y="{y}" width="1080" height="{h}"/></clipPath>'
        for i, (y, h) in enumerate([(300, 120), (430, 90), (560, 140)]))
    mosaic = "".join(
        f'<rect x="{820 + c * 18}" y="{760 + r * 18}" width="14" height="14" fill="{random.choice([LIME, TERRA, PANEL, PANEL, VOID])}"/>'
        for r in range(5) for c in range(12))
    content = f"""
<rect width="1080" height="1080" fill="{VOID}"/>
<rect x="190" y="150" width="700" height="740" fill="{TERRA}"/>
<rect x="166" y="126" width="748" height="788" fill="none" stroke="url(#meander)" stroke-width="40"/>
{trail}
{px}
<rect x="190" y="150" width="700" height="740" fill="url(#scan)"/>
{reg(80, 80, "БЕГУН [В СТРОЮ]", LIME)}
{reg(1000, 80, "ΛΘ-490 [ОТКРЫТ]", LIME, right=True)}
{reg(80, 1000, "KM 00.0 / 42.195", LIME)}
<g>{mosaic}</g>
<rect x="0" y="930" width="1080" height="150" fill="{VOID}"/>
{logo(150, 955, 0.88, MARBLE, LIME)}
<text x="1000" y="1052" text-anchor="end" font-family="Handjet" font-weight="600" font-size="34" letter-spacing="6" fill="{DIM}">PROJECT</text>
<text x="60" y="1052" font-family="Handjet" font-weight="500" font-size="30" letter-spacing="3" fill="{TERRA}">ΝΕΝΙΚΗΚΑΜΕΝ</text>
<rect width="1080" height="1080" fill="url(#scan)" opacity=".5"/>
{grain(.2)}"""
    return svg(content, bands)


# ---------------- B: кислотный постер ----------------
def concept_b():
    content = f"""
<rect width="1080" height="1080" fill="{LIME}"/>
<rect x="540" y="560" width="540" height="520" fill="url(#dots)" opacity=".22"/>
{logo(-60, 690, 2.5, VOID, TERRA)}
<g transform="translate(330,40) scale(3.3)">
  <use href="#R" color="{VOID}"/><use href="#Ri" color="{LIME}"/>
</g>
<!-- наклейка-медаль -->
<g transform="translate(190,250) rotate(-10)">
  <circle r="128" fill="{TERRA}"/>
  <circle r="106" fill="none" stroke="url(#meander)" stroke-width="30"/>
  <circle r="86" fill="{VOID}"/>
  <text y="-8" text-anchor="middle" font-family="Tektur" font-weight="800" font-size="46" fill="{LIME}">490</text>
  <text y="30" text-anchor="middle" font-family="JetBrainsMono" font-size="17" letter-spacing="2" fill="{MARBLE}">ДО Н.Э.</text>
</g>
<!-- чёрные наклейки -->
<g font-family="JetBrainsMono" font-size="20" letter-spacing="2">
  <rect x="60" y="470" width="300" height="44" fill="{VOID}"/><text x="78" y="499" fill="{LIME}">БЕГУН [В СТРОЮ]</text>
  <rect x="60" y="522" width="250" height="44" fill="{MARBLE}"/><text x="78" y="551" fill="{VOID}">KM 00.0/42.195</text>
  <rect x="694" y="60" width="326" height="44" fill="{VOID}"/><text x="712" y="89" fill="{MARBLE}">N56.3269 / E44.0059</text>
</g>
<text transform="translate(1046,130) rotate(90)" font-family="Tektur" font-weight="700" font-size="26" letter-spacing="5" fill="{VOID}">MΛRΛTHON PROJECT × СИРИУС.ЛЕТО × НИЖНИЙ НОВГОРОД</text>
<rect x="0" y="1000" width="1080" height="80" fill="{VOID}"/>
<text x="60" y="1050" font-family="Tektur" font-weight="800" font-size="30" letter-spacing="3" fill="{LIME}">MΛRΛTHON PROJECT</text>
<text x="1020" y="1050" text-anchor="end" font-family="JetBrainsMono" font-size="22" letter-spacing="4" fill="{TERRA}">ΝΕΝΙΚΗΚΑΜΕΝ</text>
{reg(60, 640, "ОТРЕЗОК [00]", VOID)}
{grain(.22)}"""
    return svg(content)


# ---------------- C: графический реализм ----------------
def concept_c():
    amphora = ("M380,170 H700 V196 H660 C660,230 640,250 630,262 C760,300 820,420 800,560 "
               "C780,700 700,790 640,830 L660,880 H420 L440,830 C380,790 300,700 280,560 "
               "C260,420 320,300 450,262 C440,250 420,230 420,196 H380 Z")
    defs = f"""
<filter id="marble" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="turbulence" baseFrequency="0.004 0.018" numOctaves="5" seed="11"/>
  <feColorMatrix type="matrix" values="0 0 0 0 0.93  0 0 0 0 0.91  0 0 0 0 0.87  -2.4 0 0 0 1.25"/>
</filter>
<clipPath id="amph"><path d="{amphora}"/></clipPath>
<clipPath id="slice1"><rect x="0" y="380" width="1080" height="40"/></clipPath>
<clipPath id="slice2"><rect x="0" y="560" width="1080" height="22"/></clipPath>
<radialGradient id="vig" cx="50%" cy="45%" r="70%"><stop offset="55%" stop-color="#000" stop-opacity="0"/><stop offset="100%" stop-color="#000" stop-opacity=".7"/></radialGradient>"""
    vase = f"""
<g>
  <path d="{amphora}" fill="{VOID}"/>
  <g clip-path="url(#amph)">
    <rect x="270" y="330" width="540" height="420" fill="{TERRA}"/>
    <rect x="270" y="318" width="540" height="12" fill="{VOID}"/>
    <rect x="270" y="742" width="540" height="40" fill="url(#meander)"/>
    <g transform="translate(372,350) scale(1.6)"><use href="#R" color="{VOID}"/><use href="#Ri" color="{TERRA}"/></g>
  </g>
</g>"""
    content = f"""
<rect width="1080" height="1080" fill="{VOID}"/>
<rect x="0" y="0" width="1080" height="1080" fill="{PANEL}" filter="url(#marble)" opacity=".16"/>
<rect x="200" y="880" width="680" height="200" fill="{MARBLE}" filter="url(#marble)"/>
<rect x="200" y="880" width="680" height="200" fill="{MARBLE}" opacity=".55"/>
{vase}
<g clip-path="url(#slice1)" transform="translate(26,0)">{vase}</g>
<g clip-path="url(#slice1)" transform="translate(-10,0)" opacity=".85"><rect x="0" y="380" width="1080" height="6" fill="{LIME}"/></g>
<g clip-path="url(#slice2)" transform="translate(-34,0)">{vase}</g>
<!-- сетка плюсов -->
<g stroke="#34353C" stroke-width="2">{''.join(f'<path d="M{x - 7},{y} H{x + 7} M{x},{y - 7} V{y + 7}"/>' for x in range(120, 1000, 110) for y in range(150, 860, 110))}</g>
<!-- баннер как «EXFILTRATED» -->
<rect x="90" y="700" width="900" height="150" fill="{LIME}"/>
<rect x="104" y="714" width="10" height="10" fill="none" stroke="{VOID}" stroke-width="2"/><rect x="966" y="714" width="10" height="10" fill="none" stroke="{VOID}" stroke-width="2"/>
<rect x="104" y="826" width="10" height="10" fill="none" stroke="{VOID}" stroke-width="2"/><rect x="966" y="826" width="10" height="10" fill="none" stroke="{VOID}" stroke-width="2"/>
<rect x="78" y="688" width="12" height="12" fill="{LIME}"/><rect x="990" y="850" width="12" height="12" fill="{LIME}"/>
<path d="M150,770 H220 M185,750 V790 M860,770 H930 M895,750 V790" stroke="{VOID}" stroke-width="2"/>
<text x="540" y="792" text-anchor="middle" font-family="PlayfairDisplay" font-weight="500" font-size="74" fill="{VOID}">МАРАФОН НАЧАТ</text>
<rect x="90" y="806" width="900" height="1.5" fill="{VOID}"/>
<text x="540" y="840" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="24" fill="{VOID}">ОТРЕЗОК 00 | СТАРТ</text>
{reg(80, 80, "БЕГУН [В СТРОЮ]", LIME)}
{reg(1000, 80, "ΛΘ-490 [ОТКРЫТ]", LIME, right=True)}
<g font-family="JetBrainsMono" font-size="13" fill="{DIM}" letter-spacing="1">
  <text x="60" y="150">SRC-ID N56.3269.E44.0059</text><text x="60" y="168">GROUP ΛΘ-0490 / МОДУЛЬ Λ-03</text>
  <text x="1020" y="150" text-anchor="end">ЯДРО 1 . . . OK..  ЯДРО 2 . . .</text>
</g>
{logo(250, 960, 0.65, VOID, TERRA)}
<rect width="1080" height="1080" fill="url(#vig)"/>
<rect width="1080" height="1080" fill="url(#scan)" opacity=".35"/>
{grain(.2)}"""
    return svg(content, defs)


if __name__ == "__main__":
    sys.path.insert(0, str(BRAND / "tools"))
    from paths import EARLY_DIR
    for name, fn in [("A_pixel", concept_a), ("B_acid", concept_b), ("C_realism", concept_c)]:
        f = HERE / f"{name}.svg"
        f.write_text(fn(), encoding="utf-8")
        subprocess.run([sys.executable, str(BRAND / "tools" / "render.py"), str(f), str(EARLY_DIR / "Концепты" / f"{name}.png")], check=True)
