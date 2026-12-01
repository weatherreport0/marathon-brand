"""Вторая серия постеров (p11–p20). Подключается из make_posters.py."""
import json
import math

import numpy as np
from PIL import Image, ImageFilter
from shapely.geometry import LineString, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

import fx
from make_posters import (BRAND, DIM, H, LIME, MARBLE, MET, SAT, STEEL, TERRA, VOID, W, asset, crt, doc,
                          image, logo, mono, reg, serif, sticker, tektur, vstrip)

SAT_BBOX = (56.24, 56.40, 43.82, 44.12)      # lat0, lat1, lon0, lon1 снимка
LAM = "M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z"


def footer(right="ΔΡΟΜΟΣ", h=120):
    return (f'<rect x="0" y="{H - h}" width="{W}" height="{h}" fill="{VOID}"/>'
            + logo(60, H - h + 24, 0.62, MARBLE, LIME)
            + mono(W - 60, H - 44, right, 20 if right == "ΔΡΟΜΟΣ" else 14, TERRA if right == "ΔΡΟΜΟΣ" else DIM, "end",
                   6 if right == "ΔΡΟΜΟΣ" else 1.5))


def sat_crop(cx, cy, zoom):
    """Обрезка спутникового снимка под постер + функция lat/lon → пиксели постера."""
    src = Image.open(SAT)
    scale = max(W / src.width, H / src.height) * zoom
    x0 = min(max(src.width * scale * cx - W / 2, 0), src.width * scale - W)
    y0 = min(max(src.height * scale * cy - H / 2, 0), src.height * scale - H)
    img = src.resize((int(src.width * scale), int(src.height * scale)), Image.LANCZOS).crop(
        (int(x0), int(y0), int(x0) + W, int(y0) + H))
    lat0, lat1, lon0, lon1 = SAT_BBOX

    def proj(lat, lon):
        return ((lon - lon0) / (lon1 - lon0) * src.width * scale - x0,
                (lat1 - lat) / (lat1 - lat0) * src.height * scale - y0)
    return img, proj


def water_path(proj):
    """Волга и Ока из OSM в координатах постера."""
    polys = []
    for e in json.loads((BRAND / "data" / "water_full.json").read_text(encoding="utf-8"))["elements"]:
        def ln(g):
            return LineString([proj(p["lat"], p["lon"]) for p in g if p])
        if e["type"] == "way":
            pts = [proj(p["lat"], p["lon"]) for p in e["geometry"]]
            if len(pts) > 3:
                polys.append(Polygon(pts).buffer(0))
        else:
            outer = [ln(m["geometry"]) for m in e["members"] if m.get("role") == "outer" and m.get("geometry")]
            inner = [ln(m["geometry"]) for m in e["members"] if m.get("role") == "inner" and m.get("geometry")]
            o = unary_union(list(polygonize(linemerge(outer))))
            polys.append(o.difference(unary_union(list(polygonize(linemerge(inner))))) if inner else o)
    g = unary_union(polys).intersection(box(-20, -20, W + 20, H + 20)).simplify(1.0)
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon":
            continue
        for ring in [p.exterior, *p.interiors]:
            out.append("M" + " L".join(f"{x:.0f},{y:.0f}" for x, y in ring.coords) + "Z")
    return "".join(out)


def p11_rivers():
    """Реки из OSM лаймом поверх полутона спутникового снимка."""
    img, proj = sat_crop(0.52, 0.47, 1.15)
    ht = fx.halftone(img, 9, STEEL, VOID, invert=True)
    a = asset("p11_sat_ht", ht)
    sx, sy = proj(56.3346, 43.9763)
    content = f"""
{image(a)}
<path d="{water_path(proj)}" fill="{LIME}" fill-rule="evenodd"/>
<circle cx="{sx:.0f}" cy="{sy:.0f}" r="70" fill="none" stroke="{MARBLE}" stroke-width="2"/>
<path d="M{sx - 110:.0f},{sy:.0f} H{sx + 110:.0f} M{sx:.0f},{sy - 110:.0f} V{sy + 110:.0f}" stroke="{MARBLE}" stroke-width="1.5"/>
{tektur(60, 150, "ΒΟΛΓΑ", 110, MARBLE, ls=6)}
{tektur(60, 250, "× ΟΚΑ", 110, LIME, ls=6)}
{sticker(64, 290, "HYDRO [MASKED]", MARBLE, VOID, 18)}
{vstrip(1046, 360, "VLG × OKA × VLG × OKA × VLG × OKA ×", LIME, 18)}
{footer("SRC: NASA HLS · OSM")}
{crt(.3, .22)}"""
    return doc(content)


def cutout(im, tol=38):
    """Маска объекта на ровном светлом фоне музейной съёмки."""
    a = np.asarray(im.convert("RGB")).astype(int)
    bg = np.median(np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3)]), axis=0)
    mask = (np.abs(a - bg).sum(axis=2) > tol).astype("uint8") * 255
    return Image.fromarray(mask).filter(ImageFilter.MedianFilter(7))


def p12_fragment():
    """Осколок амфоры как музейная карточка на лайме."""
    src = Image.open(MET / "orig_255855_0.jpg").convert("RGB")
    src = src.resize((src.width * 2, src.height * 2), Image.LANCZOS)
    tone = fx.duotone(src, VOID, MARBLE, contrast=1.8).convert("RGBA")
    tone.putalpha(cutout(src))
    a = asset("p12_fragment", tone)
    fw = 960
    fh = int(fw * src.height / src.width)
    fy = 330
    ry = fy + fh + 50
    ticks = "".join(f'<path d="M{100 + i * 30},{ry} V{ry - (20 if i % 5 else 32)}" stroke="{VOID}" stroke-width="2"/>'
                    for i in range(21))
    nums = "".join(mono(100 + i * 150, ry + 30, f"{i * 5}", 16, VOID, "middle", 0) for i in range(5))
    content = f"""
<rect width="{W}" height="{H}" fill="{LIME}"/>
<rect width="{W}" height="{H}" fill="url(#dots)" opacity=".1"/>
{image(a, 60, fy, fw, fh)}
<path d="M100,{ry} H700" stroke="{VOID}" stroke-width="2"/>{ticks}{nums}
{mono(714, ry + 6, "CM", 16, VOID)}
{reg(80, fy - 30, "FRAG. A + B", VOID)}
{reg(W - 80, ry + 110, "ORIENTATION [UNKNOWN]", VOID, right=True)}
{serif(56, 230, "FRAGMENT", 150, VOID)}
{sticker(60, 60, "SRC MET 1986.11.1A,B", VOID, LIME, 18)}
{mono(W - 60, 88, "C. 500 BC", 22, VOID, "end", 3)}
{footer()}
{crt(.28, .2)}"""
    return doc(content)


def p13_pixel_vase():
    """Амфора с бегунами крупной пиксельной мозаикой в цветах бренда."""
    src = Image.open(MET / "orig_254864_0.jpg").convert("RGB")
    img = fx.crop_cover(src, 960, 1104, cx=0.5, cy=0.42, zoom=1.15)
    g = np.asarray(img.convert("L").resize((960 // 24, 1104 // 24), Image.BOX)).astype(float)
    q = np.quantile(g, [0.3, 0.55, 0.8])
    pal = [VOID, TERRA, LIME, MARBLE]
    cells = []
    for y in range(g.shape[0]):
        for x in range(g.shape[1]):
            c = pal[int(np.searchsorted(q, g[y, x]))]
            if c != MARBLE:
                cells.append(f'<rect x="{60 + x * 24}" y="{110 + y * 24}" width="22" height="22" fill="{c}"/>')
    content = f"""
<rect width="{W}" height="{H}" fill="{MARBLE}"/>
{''.join(cells)}
{sticker(60, 40, "RES 24 PX", VOID, LIME, 18)}
{mono(W - 60, 70, "SRC MET 56.171.6", 18, VOID, "end")}
{footer("366 BC")}
{crt(.2, .18)}"""
    return doc(content)


def p14_stops():
    """Все остановки города светящимися точками."""
    nodes = json.loads((BRAND / "data" / "stops.json").read_text(encoding="utf-8"))["elements"]
    lat_c, lon0, lon1 = 56.30, 43.70, 44.14
    kx = W / (lon1 - lon0)
    ky = kx / math.cos(math.radians(lat_c))     # равные метры по осям
    pts = []
    for n in nodes:
        x = (n["lon"] - lon0) * kx
        y = 700 + (lat_c - n["lat"]) * ky
        if 0 <= x <= W and 260 <= y <= H - 150:
            pts.append((x, y))
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.3"/>' for x, y in pts)
    defs = '<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>'
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
<g fill="{LIME}" filter="url(#glow)" opacity=".55">{dots}</g>
<g fill="{LIME}">{dots}</g>
{tektur(60, 170, f"{len(pts)}", 150, MARBLE, ls=-2)}
{mono(66, 214, "STOP NODES [SCANNED]", 20, LIME, ls=3)}
{sticker(W - 320, 60, "SRC: OPENSTREETMAP", MARBLE, VOID, 16)}
{reg(80, H - 190, "DENSITY MAP . . . OK..", LIME)}
{footer()}
{crt(.3, .22)}"""
    return doc(content, defs)


def p15_ticket():
    """Проездной билет Марафон → Афины."""
    bars, x = [], 0
    for i in range(70):
        w = 2 + (i * 7 % 5)
        if i % 3 != 1:
            bars.append(f'<rect x="{x}" y="0" width="{w}" height="90" fill="{VOID}"/>')
        x += w + 2
    holes = "".join(f'<circle cx="{120 + i * 40}" cy="900" r="7" fill="{VOID}"/>' for i in range(21))
    defs = f'<pattern id="bigdots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="11" cy="11" r="2" fill="{STEEL}"/></pattern>'
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
<rect width="{W}" height="{H}" fill="url(#bigdots)" opacity=".5"/>
<g transform="rotate(-5 540 675)">
  <rect x="100" y="230" width="880" height="900" rx="16" fill="{MARBLE}"/>
  <rect x="100" y="230" width="880" height="110" rx="16" fill="{LIME}"/><rect x="100" y="300" width="880" height="40" fill="{LIME}"/>
  {tektur(140, 305, "RUNNER PASS", 46, VOID, ls=3)}
  {mono(940, 300, "Nº 0490", 22, VOID, "end")}
  {mono(140, 410, "FROM", 18, DIM, ls=3)}{tektur(140, 480, "ΜΑΡΑΘΩΝ", 64, VOID)}
  {mono(560, 410, "TO", 18, DIM, ls=3)}{tektur(560, 480, "ΑΘΗΝΑΙ", 64, VOID)}
  <path d="M140,520 H940" stroke="{VOID}" stroke-width="2" stroke-dasharray="2 8"/>
  {mono(140, 580, "DIST", 18, DIM, ls=3)}{mono(140, 624, "42.195 KM", 34, VOID, ls=1, weight=700)}
  {mono(560, 580, "CLASS", 18, DIM, ls=3)}{mono(560, 624, "ON FOOT", 34, VOID, ls=1, weight=700)}
  {mono(140, 700, "DEPART", 18, DIM, ls=3)}{mono(140, 744, "490 BC", 34, VOID, ls=1, weight=700)}
  {mono(560, 700, "VIA", 18, DIM, ls=3)}{mono(560, 744, "VLG × OKA", 34, VOID, ls=1, weight=700)}
  <g transform="translate(140,780)">{''.join(bars)}</g>
  {holes}
  {logo(140, 950, 0.62, VOID, TERRA)}
  <g transform="translate(700,960) rotate(-12)">
    <rect x="0" y="0" width="250" height="110" rx="8" fill="none" stroke="{TERRA}" stroke-width="6"/>
    {tektur(125, 72, "VALID", 52, TERRA, "middle", 4)}
  </g>
</g>
{mono(60, 90, "ΕΙΣΙΤΗΡΙΟ", 22, LIME, ls=8)}
{mono(W - 60, 90, "TAP TO VALIDATE", 18, DIM, "end")}
{crt(.3, .22)}"""
    return doc(content, defs)


def flaps(x, y, text, n, fg, bg="#1E1F24", cw=40, ch=60):
    """Ряд перекидных табличек, по букве на табличку."""
    out = []
    for i in range(n):
        c = text[i] if i < len(text) else " "
        cx = x + i * (cw + 4)
        out.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="{ch}" rx="3" fill="{bg}"/>'
                   f'<rect x="{cx}" y="{y + ch / 2 - 1}" width="{cw}" height="2" fill="#000" opacity=".6"/>')
        if c != " ":
            out.append(tektur(cx + cw / 2, y + ch * 0.74, c, ch * 0.62, fg, "middle"))
    return "".join(out)


def p16_departures():
    """Табло отправлений: от Марафона во все стороны."""
    rows = [("ΑΘΗΝΑΙ", "42.195", "ON TIME", LIME), ("ΣΠΑΡΤΗ", "246", "ULTRA", TERRA),
            ("ΜΑΡΑΘΩΝ", "0", "ORIGIN", MARBLE), ("N.NOVGOROD", "?", "PENDING", MARBLE)]
    body = []
    for i, (dest, km, st, col) in enumerate(rows):
        y = 400 + i * 120
        body.append(flaps(60, y, dest, 10, MARBLE))
        body.append(flaps(510, y, km.rjust(6), 6, col))
        body.append(mono(790, y + 40, f"[{st}]", 22, col, ls=2))
    content = f"""
<rect width="{W}" height="{H}" fill="{TERRA}"/>
<rect x="30" y="300" width="{W - 60}" height="580" rx="10" fill="#0C0D10"/>
{tektur(60, 180, "DEPARTURES", 104, VOID, ls=2)}
{mono(64, 230, "ΑΝΑΧΩΡΗΣΕΙΣ", 22, VOID, ls=8)}
{mono(60, 370, "DEST", 16, DIM, ls=3)}{mono(510, 370, "KM", 16, DIM, ls=3)}{mono(790, 370, "STATUS", 16, DIM, ls=3)}
{''.join(body)}
{sticker(60, 940, "PACE --:-- /KM", VOID, LIME, 20)}
{mono(60, 1060, "Афины — путь Фидиппида.", 22, VOID, ls=0)}
{mono(60, 1096, "Спарта — 246 км, сегодня это Спартатлон.", 22, VOID, ls=0)}
{footer()}
{crt(.28, .2)}"""
    return doc(content)


def p17_frames():
    """Бегуны с амфоры раскадровкой, как плёнка."""
    src = Image.open(MET / "orig_248902_2.jpg").convert("RGB")
    strips = []
    for i, (cx, tint) in enumerate([(0.38, MARBLE), (0.5, LIME), (0.62, MARBLE)]):
        im = fx.duotone(fx.crop_cover(src, 960, 300, cx=cx, cy=0.48, zoom=1.9), VOID, tint, contrast=1.6)
        a = asset(f"p17_frame{i}", im)
        y = 250 + i * 330
        sprockets = "".join(f'<rect x="{70 + k * 48}" y="{y - 22}" width="24" height="12" rx="2" fill="{MARBLE}" opacity=".7"/>'
                            f'<rect x="{70 + k * 48}" y="{y + 310}" width="24" height="12" rx="2" fill="{MARBLE}" opacity=".7"/>'
                            for k in range(20))
        strips.append(f'{image(a, 60, y, 960, 300)}{sprockets}'
                      + mono(1000, y + 286, f"FR 0{i + 1}", 18, VOID if tint == LIME else MARBLE, "end", 2))
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{''.join(strips)}
{tektur(60, 160, "SEQUENCE", 96, MARBLE, ls=2)}
{sticker(W - 300, 60, "SRC MET 14.130.12", LIME, VOID, 16)}
{footer()}
{crt(.3, .22)}"""
    return doc(content)


def p18_marble():
    """Мраморная плита с высеченной надписью."""
    defs = """
<filter id="marbleTex" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="turbulence" baseFrequency="0.0035 0.012" numOctaves="6" seed="21"/>
  <feColorMatrix type="matrix" values="0 0 0 0 0.55  0 0 0 0 0.54  0 0 0 0 0.52  -1.6 0 0 0 1.05"/>
</filter>"""
    carved = []
    for i, t in enumerate(["NENIKE", "KAMEN"]):
        y = 560 + i * 230
        carved.append(serif(W / 2 + 3, y + 4, t, 236, "#FFFFFF", "middle", 'opacity=".8"'))
        carved.append(serif(W / 2, y, t, 236, "#9A958A", "middle"))
    content = f"""
<rect width="{W}" height="{H}" fill="{MARBLE}"/>
<rect width="{W}" height="{H}" filter="url(#marbleTex)" opacity=".55"/>
{''.join(carved)}
{mono(W / 2, 900, "ΝΕΝΙΚΗΚΑΜΕΝ · «МЫ ПОБЕДИЛИ»", 22, "#6E6A62", "middle", 4)}
{sticker(60, 60, "INSCRIPTION [READ]", VOID, LIME, 18)}
{mono(W - 60, 90, "Λ-490", 22, VOID, "end", 3)}
{footer()}
{crt(.16, .2)}"""
    return doc(content, defs)


def p19_textwall():
    """Стена из слова ΔΡΟΜΟΣ."""
    rows = []
    for i in range(9):
        y = 150 + i * 128
        shift = -((i * 137) % 360)
        txt = "ΔΡΟΜΟΣ " * 4
        if i == 5:
            rows.append(f'<rect x="0" y="{y - 108}" width="{W}" height="128" fill="{VOID}"/>')
            rows.append(tektur(shift, y, txt, 128, LIME, ls=4))
        elif i % 2:
            rows.append(tektur(shift, y, txt, 128, "none", ls=4, extra=f'stroke="{VOID}" stroke-width="2"'))
        else:
            rows.append(tektur(shift, y, txt, 128, VOID, ls=4))
    content = f"""
<rect width="{W}" height="{H}" fill="{LIME}"/>
{''.join(rows)}
{sticker(60, H - 190, "ΔΡΟΜΟΣ = RUN · ROAD", VOID, MARBLE, 20)}
{footer("ROUTE = ΔΡΟΜΟΣ")}
{crt(.28, .2)}"""
    return doc(content)


def p20_lambda_grid():
    """Сетка из Λ — одна горит."""
    cells = []
    cols, rows_, size, gap = 7, 8, 112, 30
    x0 = (W - (cols * size + (cols - 1) * gap)) / 2
    for r in range(rows_):
        for c in range(cols):
            x, y = x0 + c * (size + gap), 150 + r * (size + gap)
            k = size / 100
            if (r, c) == (4, 2):
                cells.append(f'<path transform="translate({x:.0f},{y}) scale({k})" d="{LAM}" fill="{LIME}"/>')
                cells.append(mono(x + size / 2, y + size + 22, "[ACTIVE]", 13, LIME, "middle", 1))
            elif (r, c) == (1, 5):
                cells.append(f'<path transform="translate({x:.0f},{y}) scale({k})" d="{LAM}" fill="{TERRA}"/>')
            else:
                cells.append(f'<path transform="translate({x:.0f},{y}) scale({k})" d="{LAM}" fill="none" '
                             f'stroke="{STEEL}" stroke-width="{1.6 / k:.2f}"/>')
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{''.join(cells)}
{mono(60, 100, "Λ × 56", 22, MARBLE, ls=3)}
{mono(W - 60, 100, "1 SIGNAL [FOUND]", 18, LIME, "end")}
{footer()}
{crt(.3, .22)}"""
    return doc(content)


POSTERS = {name: fn for name, fn in dict(globals()).items() if name[:1] == "p" and name[1:3].isdigit()}
