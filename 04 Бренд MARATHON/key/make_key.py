"""Ключевой визуал MΛRΛTHON PROJECT (выбранное направление: компоновка B + мониторный шум из A).

Делает:
    key/poster.svg → 05 Картинки/Ключевой постер/poster.png  — постер 1080×1080
    key/avatar.svg → 05 Картинки/Аватарка беседы/avatar.png — аватарка беседы 1024×1024
Запуск: python key/make_key.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
sys.path.insert(0, str(BRAND / "concepts"))
sys.path.insert(0, str(BRAND / "tools"))
from make_concepts import (DIM, LIME, MARBLE, TERRA, VOID, LAMBDAS, grain, logo, reg,  # noqa: E402
                           svg)

ICONS = (BRAND / "svg" / "icons.svg").read_text(encoding="utf-8")
ICON_DEFS = ICONS[ICONS.index("<symbol"):ICONS.rindex("</svg>")]
LAMBDA = '<path d="M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z"/>'


def crt(scan=.3, noise=.22):
    """Мониторный шум: сканлайны + зерно + виньетка."""
    return (f'<rect width="100%" height="100%" fill="url(#vig)"/>'
            f'<rect width="100%" height="100%" fill="url(#scan)" opacity="{scan}"/>'
            f'{grain(noise)}')


EXTRA_DEFS = f"""{ICON_DEFS}
<radialGradient id="vig" cx="50%" cy="50%" r="72%">
  <stop offset="60%" stop-color="#000" stop-opacity="0"/><stop offset="100%" stop-color="#000" stop-opacity=".35"/>
</radialGradient>"""


def card(x, y):
    """Техническая вставка с косвенными намёками.

    Схема — настоящий центр Нижнего Новгорода из OpenStreetMap (key/nn_map.py):
    Волга и Ока, основные улицы, мосты белым, трамвайные пути лаймом, Стрелка терракотой.
    NODE 4011 / EDGE 286 — остановки и маршруты из разведки данных, поданные как граф.
    MSG→ATHENS — весть Фидиппида и наш запрос в министерство одновременно.
    """
    nn_map = (HERE / "nn_map.svg").read_text(encoding="utf-8")
    return "".join([
        f'<g transform="translate({x},{y})">',
        f'<clipPath id="cardclip"><rect width="400" height="350" rx="6"/></clipPath>',
        f'<g clip-path="url(#cardclip)">',
        f'<rect width="400" height="350" fill="{VOID}"/>',
        f'<g transform="translate(0,50)">{nn_map}</g>',
        f'<rect y="270" width="400" height="80" fill="{VOID}"/>',
        '</g>',
        f'<text x="24" y="36" font-family="JetBrainsMono" font-size="14" letter-spacing="1" fill="{DIM}">SRC-ID N56.3269.E44.0059</text>',
        f'<text x="376" y="36" text-anchor="end" font-family="Tektur" font-weight="800" font-size="18" fill="{LIME}">52</text>',
        f'<text x="243" y="111" font-family="JetBrainsMono" font-size="12" letter-spacing="1" fill="{TERRA}">VLG×OKA</text>',
        f'<rect x="0" y="270" width="400" height="1" fill="#2C2D33"/>',
        f'<g font-family="JetBrainsMono" font-size="15" letter-spacing="1">',
        f'<text x="24" y="300" fill="{MARBLE}">NODE 4011 <tspan fill="{DIM}">·</tspan> EDGE 286</text>',
        f'<text x="24" y="328" fill="{DIM}">MSG→ATHENS <tspan fill="{TERRA}">[UNSENT]</tspan></text>',
        '</g></g>'])


def poster():
    content = f"""
<rect width="1080" height="1080" fill="{LIME}"/>
<rect x="540" y="560" width="540" height="520" fill="url(#dots)" opacity=".22"/>
{logo(-60, 690, 2.5, VOID, TERRA)}
<g transform="translate(330,40) scale(3.3)"><use href="#R" color="{VOID}"/></g>
{card(60, 60)}
<g font-family="JetBrainsMono" font-size="20" letter-spacing="2">
  <rect x="60" y="470" width="290" height="44" fill="{VOID}"/><text x="78" y="499" fill="{LIME}">UPLINK [OK]</text>
  <rect x="60" y="522" width="290" height="44" fill="{MARBLE}"/><text x="78" y="551" fill="{VOID}">KM 00.0/42.195</text>
  <rect x="770" y="60" width="250" height="44" fill="{VOID}"/><text x="788" y="89" fill="{MARBLE}">PACE --:-- /KM</text>
</g>
<text transform="translate(1046,130) rotate(90)" font-family="Tektur" font-weight="700" font-size="22" letter-spacing="4" fill="{VOID}">MΛRΛTHON × ΔΡΟΜΟΣ × 42.195 × VLG/OKA × Λ-490 × </text>
{reg(60, 640, "SYS SCAN [YES]..", VOID)}
<rect x="0" y="1000" width="1080" height="80" fill="{VOID}"/>
<text x="60" y="1050" font-family="Tektur" font-weight="800" font-size="30" letter-spacing="3" fill="{LIME}">MΛRΛTHON PROJECT</text>
<text x="1020" y="1050" text-anchor="end" font-family="JetBrainsMono" font-size="22" letter-spacing="6" fill="{TERRA}">ΔΡΟΜΟΣ</text>
{crt()}"""
    return svg(content, EXTRA_DEFS)


def avatar():
    # всё важное — внутри вписанного круга: гонец по центру с запасом сверху и снизу
    k = 3.1                        # масштаб гонца (рамка 220×260)
    rw, rh = 220 * k, 260 * k
    rx, ry = (1080 - rw) / 2 + 10, (1080 - rh) / 2 - 10   # чуть выше центра: ноги визуально тяжелее шлема
    lam = 6.4                      # масштаб Λ (100×100)
    lx, ly = (1080 - 100 * lam) / 2, 168                   # вершина Λ на уровне шлема
    content = f"""
<rect width="1080" height="1080" fill="{LIME}"/>
<rect x="0" y="0" width="1080" height="1080" fill="url(#dots)" opacity=".14"/>
<g transform="translate({lx:.0f},{ly:.0f}) scale({lam})" fill="{TERRA}">{LAMBDA}</g>
<g transform="translate({rx:.0f},{ry:.0f}) scale({k})"><use href="#R" color="{VOID}"/></g>
{crt(.34, .24)}"""
    # аватарка — квадрат 1024, рисуем в поле 1080 и масштабируем
    return svg(content, EXTRA_DEFS).replace('width="1080" height="1080">', 'width="1024" height="1024">', 1)


if __name__ == "__main__":
    from paths import AVATAR_DIR, KEY_DIR
    png_out = {"poster": KEY_DIR / "poster.png", "avatar": AVATAR_DIR / "avatar.png"}
    for name, fn in [("poster", poster), ("avatar", avatar)]:
        f = HERE / f"{name}.svg"
        f.write_text(fn(), encoding="utf-8")
        subprocess.run([sys.executable, str(BRAND / "tools" / "render.py"), str(f), str(png_out[name])], check=True)
