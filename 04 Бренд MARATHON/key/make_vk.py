"""Аватар и обложка сообщества ВКонтакте. Сообщество работает и как бот.

Размеры — по справке ВКонтакте: обложка 1920×768, аватар не меньше 400×400 (миниатюра — круг 200×200).
Делает в «05 Картинки/Сообщество ВК»:
    аватар.png, аватар — тёмный.png  — 1000×1000, знак «Λ_»: наша Λ и курсор, как у бота в терминале
    обложка.png                      — 1920×768, рельеф города линиями (SRTM) и логотип
    обложка — лайм.png               — 1920×768, схема центра города из OSM и логотип на панели
    обложка — разметка.png           — обложка с зонами, которые ВК может обрезать или перекрыть
    проверка аватара.png             — аватар кружком в размерах, в которых его покажет ВК
Запуск: python key/make_vk.py
"""
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import box

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
sys.path.insert(0, str(BRAND / "posters"))
sys.path.insert(0, str(BRAND / "tools"))
import nn_map  # noqa: E402
from make_posters import COMMON_DEFS, DIM, EXTRA_DEFS, LIME, MARBLE, STEEL, TERRA, VOID, logo, mono, sticker, tektur  # noqa: E402
from paths import VK_DIR  # noqa: E402
from series3 import LAM, STRELKA, ridgelines  # noqa: E402

CW, CH = 1920, 768          # обложка
AV = 1000                   # аватар
OUT = HERE / "vk"
STRIP = "MΛRΛTHON × ΔΡΟΜΟΣ × 42.195 × VLG/OKA × Λ-490 × "


def doc(w, h, content, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}" width="{w}" height="{h}"><defs>{COMMON_DEFS}{EXTRA_DEFS}{defs}</defs>{content}</svg>')


def crt(w, h, scan=.3, noise=.2):
    """Мониторный шум под любой размер: виньетка, сканлайны, зерно."""
    return (f'<rect width="{w}" height="{h}" fill="url(#vig)"/>'
            f'<rect width="{w}" height="{h}" fill="url(#scan)" opacity="{scan}"/>'
            f'<rect width="{w}" height="{h}" filter="url(#grain)" opacity="{noise}" style="mix-blend-mode:overlay"/>')


def status(x, y, size=20, color=LIME, text_color=MARBLE):
    """Строка состояния бота: точка «в сети» и метки в духе игры."""
    r = size * .4
    return (f'<circle cx="{x + r:.0f}" cy="{y - size * .3:.0f}" r="{r:.0f}" fill="{color}"/>'
            + mono(x + r * 2 + 10, y, "BOT [ONLINE]", size, text_color, ls=2)
            + mono(x + r * 2 + 10, y + size * 1.5, "UPLINK [OK]", size * .8, DIM, ls=2))


# ---------------- аватар ----------------
def avatar(bg, mark, cursor):
    """Λ и курсор «_» — знак бота. Группа чуть поднята: масса Λ внизу, и в круге она иначе кажется опущенной."""
    s = 4.3
    gw = 100 * s + 40 + 150
    x0 = (AV - gw) / 2
    y0 = (AV - 100 * s) / 2 - 24
    return doc(AV, AV, f"""
<rect width="{AV}" height="{AV}" fill="{bg}"/>
<path transform="translate({x0:.0f},{y0:.0f}) scale({s})" d="{LAM}" fill="{mark}"/>
<rect x="{x0 + 100 * s + 40:.0f}" y="{y0 + 100 * s - 50:.0f}" width="150" height="50" fill="{cursor}"/>
{crt(AV, AV, .22, .16)}""")


# ---------------- обложка: рельеф ----------------
def cover_dark():
    lines, info = ridgelines((56.255, 56.375, 43.78, 44.14), 38, 520, -20, CW + 20, 400, 800, 170)
    sx, sy = info["place"](*STRELKA)
    lw = 890 * 1.2
    content = f"""
<rect width="{CW}" height="{CH}" fill="{VOID}"/>
{lines}
<circle cx="{sx:.0f}" cy="{sy:.0f}" r="7" fill="{TERRA}"/>
<path d="M{sx + 6:.0f},{sy - 6:.0f} L{sx + 46:.0f},{sy - 46:.0f} H{sx + 70:.0f}" fill="none" stroke="{TERRA}" stroke-width="2"/>
{sticker(sx + 74, sy - 64, "VLG×OKA", TERRA, VOID, 16, 12, 36)}
{logo((CW - lw) / 2, 176, 1.2, MARBLE, LIME)}
{tektur(CW / 2, 354, "PROJECT", 40, MARBLE, "middle", 24)}
{sticker(330, 72, "СИРИУС.ЛЕТО · НИЖНИЙ НОВГОРОД", VOID, MARBLE, 22, 0, 52)}
{status(1330, 106, 26)}
<rect x="0" y="{CH - 44}" width="{CW}" height="44" fill="{VOID}"/>
{mono(CW / 2, CH - 16, STRIP * 3, 16, DIM, "middle", 4)}
{crt(CW, CH, .3, .2)}"""
    return doc(CW, CH, content)


# ---------------- обложка: лайм и схема города ----------------
def city(w, h, lat_c, lon0, lon1):
    """Схема центра из OSM под нужный кадр (как в motion/prep.py)."""
    km_w = (lon1 - lon0) * 111.32 * math.cos(math.radians(lat_c))
    dlat = km_w * h / w / 111.2
    nn_map.W, nn_map.H = w, h
    nn_map.LAT0, nn_map.LAT1, nn_map.LON0, nn_map.LON1 = lat_c - dlat / 2, lat_c + dlat / 2, lon0, lon1
    nn_map.FRAME = box(0, 0, w, h)
    water = nn_map.water()
    roads, bridges = nn_map.roads()
    return water, roads, nn_map.river_bridges(bridges, water), nn_map.trams()


def cover_lime():
    water, roads, bridges, tram = city(CW, CH, 56.325, 43.805, 44.095)
    sx, sy = nn_map.xy(*STRELKA)
    p = nn_map.path_d
    content = f"""
<rect width="{CW}" height="{CH}" fill="{LIME}"/>
<path d="{p(water)}" fill="{VOID}" fill-rule="evenodd"/>
<g fill="none" stroke="{VOID}" stroke-linecap="round" stroke-linejoin="round">
  <path d="{p(roads['minor'])}" stroke-width="1" opacity=".35"/>
  <path d="{p(roads['mid'])}" stroke-width="1.8" opacity=".6"/>
  <path d="{p(roads['main'])}" stroke-width="3"/>
</g>
<path d="{p(tram)}" fill="none" stroke="{TERRA}" stroke-width="2.6" stroke-linecap="round"/>
<path d="{p(bridges)}" fill="none" stroke="{LIME}" stroke-width="5" stroke-linecap="square"/>
<rect width="{CW}" height="{CH}" fill="url(#dots)" opacity=".08"/>
<rect x="{sx - 9:.0f}" y="{sy - 9:.0f}" width="18" height="18" fill="{TERRA}"/>
<path d="M{sx - 46:.0f},{sy:.0f} H{sx + 46:.0f} M{sx:.0f},{sy - 46:.0f} V{sy + 46:.0f}" stroke="{MARBLE}" stroke-width="2"/>
{sticker(sx + 30, sy + 26, "VLG×OKA [LOCK]", VOID, LIME, 18)}
<rect x="320" y="236" width="740" height="300" rx="6" fill="{VOID}"/>
{mono(352, 276, "ZONE // НИЖНИЙ НОВГОРОД", 16, DIM, ls=2)}
{mono(1028, 276, "52", 22, LIME, "end", 0, 800)}
{logo(352, 322, 0.75, MARBLE, LIME)}
{tektur(356, 452, "PROJECT", 30, MARBLE, ls=18)}
{status(700, 494, 22)}
{sticker(1330, 600, "KM 00.0 / 42.195", VOID, MARBLE, 18)}
{sticker(330, 600, "СИРИУС.ЛЕТО", MARBLE, VOID, 18)}
{crt(CW, CH, .26, .18)}"""
    return doc(CW, CH, content)


# ---------------- проверки ----------------
def font(size):
    return ImageFont.truetype(str(BRAND / "fonts" / "JetBrainsMono.ttf"), size)


def guides(src, dst):
    """Зоны обложки, которые ВК может обрезать или перекрыть. Цифры примерные: ВК подстраивает обложку под экран."""
    im = Image.open(src).convert("RGBA")
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    shade = (210, 96, 42, 120)
    for rect in [(0, 0, CW, 85), (0, 85, 320, CH), (CW - 320, 85, CW, CH), (320, CH - 130, CW - 320, CH)]:
        d.rectangle(rect, fill=shade)
    d.rectangle((320, 85, CW - 320, CH - 130), outline=(196, 240, 26, 255), width=4)
    f = font(22)
    d.text((340, 30), "сверху на телефоне может лечь панель приложения", font=f, fill=(255, 255, 255, 255))
    d.text((24, 330), "на телефоне\nкрая\nобрезаются", font=f, fill=(255, 255, 255, 255), spacing=8)
    d.text((CW - 296, 330), "на телефоне\nкрая\nобрезаются", font=f, fill=(255, 255, 255, 255), spacing=8)
    d.text((340, CH - 110), "снизу может заходить аватар сообщества", font=f, fill=(255, 255, 255, 255))
    d.rectangle((326, CH - 176, 900, CH - 140), fill=(18, 19, 23, 230))
    d.text((340, CH - 172), "безопасная зона: логотип и главное — здесь", font=f, fill=(196, 240, 26, 255))
    Image.alpha_composite(im, over).convert("RGB").save(dst)


def avatar_check(srcs, dst):
    """Аватар кружком в размерах ВК: миниатюра 200 px и маленькая иконка в сообщениях."""
    sheet = Image.new("RGB", (760, 300), (236, 232, 223))
    d = ImageDraw.Draw(sheet)
    x = 30
    for src in srcs:
        im = Image.open(src).convert("RGB")
        for size in (200, 56):
            a = im.resize((size, size), Image.LANCZOS)
            mask = Image.new("L", (size * 4, size * 4), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
            sheet.paste(a, (x, 40 + (200 - size) // 2), mask.resize((size, size), Image.LANCZOS))
            x += size + 30
        x += 20
    d.text((30, 260), "так аватар выглядит в ВК: 200 px на странице и маленьким в сообщениях", font=font(16), fill=(18, 19, 23))
    sheet.save(dst)


def render(svg_text, name, png):
    OUT.mkdir(exist_ok=True)
    f = OUT / f"{name}.svg"
    f.write_text(svg_text, encoding="utf-8")
    subprocess.run([sys.executable, str(BRAND / "tools" / "render.py"), str(f), str(png)], check=True)


if __name__ == "__main__":
    VK_DIR.mkdir(parents=True, exist_ok=True)
    render(avatar(LIME, VOID, TERRA), "avatar", VK_DIR / "аватар.png")
    render(avatar(VOID, LIME, TERRA), "avatar_dark", VK_DIR / "аватар — тёмный.png")
    render(cover_dark(), "cover", VK_DIR / "обложка.png")
    render(cover_lime(), "cover_lime", VK_DIR / "обложка — лайм.png")
    guides(VK_DIR / "обложка.png", VK_DIR / "обложка — разметка.png")
    avatar_check([VK_DIR / "аватар.png", VK_DIR / "аватар — тёмный.png"], VK_DIR / "проверка аватара.png")
