"""Третья серия постеров (p21–p30): рельеф, данные OSM, вазовая роспись, буквы, 3D-скан.

Данные готовит tools/fetch_series3.py (OpenStreetMap, рельеф SRTM). Подключается из make_posters.py.
"""
import json
import math
from functools import lru_cache

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d, grey_opening, map_coordinates, median_filter

import fx
from make_posters import (BRAND, DIM, H, LIME, MARBLE, MET, STEEL, TERRA, VOID, W, asset, crt, doc, image, mono,
                          runner_use, sticker, tektur, text_width)
from series2 import LAM, footer, water_path

CLAY_DEFS = f"""
<filter id="clay" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.006 0.012" numOctaves="4" seed="9"/>
  <feColorMatrix type="matrix" values="0 0 0 0 0.07  0 0 0 0 0.07  0 0 0 0 0.09  0 0 0 -2.2 1.25"/>
</filter>
<pattern id="mndrV" width="40" height="40" patternUnits="userSpaceOnUse">
  <path d="M2,38 V2 H34 V30 H14 V14 H24 V22" fill="none" stroke="{VOID}" stroke-width="5" stroke-linecap="square"/>
</pattern>"""


def path_d(pts, close=False):
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + ("Z" if close else "")


# ---------------- p27: процессия ----------------
def meander_band(y, h=44):
    """Полоса меандра между двумя линиями, как пояс на вазе."""
    k = (h - 16) / 40
    return (f'<rect x="0" y="{y}" width="{W}" height="4" fill="{VOID}"/>'
            f'<g transform="translate(0,{y + 8}) scale({k:.3f})"><rect width="{W / k:.0f}" height="40" fill="url(#mndrV)"/></g>'
            f'<rect x="0" y="{y + h - 4}" width="{W}" height="4" fill="{VOID}"/>')


def rays(y, h, n=22):
    """Лучи у основания вазы."""
    w = W / n
    return "".join(f'<path d="M{i * w:.1f},{y + h} L{(i + .5) * w:.1f},{y} L{(i + 1) * w:.1f},{y + h} Z" fill="{VOID}"/>'
                   for i in range(n))


INC = f'fill="none" stroke="{TERRA}" stroke-width="3" stroke-linecap="round"'   # «процарапанная» линия


def wheel(cx, cy, r):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{VOID}"/><circle cx="{cx}" cy="{cy}" r="{r * .45:.1f}" {INC}/>'


def tram(x, y):
    """Трамвай силуэтом, как фигура на вазе. y — уровень рельса, едет вправо."""
    body = "M18,-150 H478 Q500,-150 503,-126 L508,-36 Q508,-20 492,-20 H14 Q0,-20 0,-36 V-132 Q0,-150 18,-150 Z"
    win = "".join(f'<rect x="{a}" y="-128" width="{w}" height="46" rx="4" {INC}/>'
                  for a, w in [(24, 62), (156, 64), (230, 64), (366, 62)])
    doors = "".join(f'<rect x="{a}" y="-130" width="50" height="104" rx="3" {INC}/><path d="M{a + 25},-128 V-28" {INC}/>'
                    for a in (96, 306))
    bogies = "".join(f'<rect x="{c - 58}" y="-30" width="116" height="14" fill="{VOID}"/>' + wheel(c - 30, -17, 17)
                     + wheel(c + 30, -17, 17) for c in (120, 396))
    panto = (f'<rect x="212" y="-170" width="88" height="20" fill="{VOID}"/>'
             f'<path d="M226,-170 L256,-226 L286,-170 M232,-232 H280" fill="none" stroke="{VOID}" stroke-width="5" stroke-linecap="round"/>')
    return (f'<g transform="translate({x},{y})"><path d="{body}" fill="{VOID}"/>{panto}{bogies}{win}{doors}'
            f'<rect x="442" y="-128" width="52" height="46" rx="6" {INC}/>'
            f'<path d="M8,-70 H500 M8,-52 H96 M146,-52 H306 M356,-52 H500" {INC}/></g>')


def bus(x, y, poles=False):
    """Автобус (или троллейбус со штангами) силуэтом. y — уровень дороги, едет вправо."""
    body = "M16,-150 H344 Q372,-150 378,-122 L386,-42 Q386,-26 370,-26 H14 Q0,-26 0,-42 V-134 Q0,-150 16,-150 Z"
    win = "".join(f'<rect x="{a}" y="-136" width="{w}" height="50" rx="4" {INC}/>' for a, w in [(20, 74), (100, 74), (222, 70)])
    doors = "".join(f'<rect x="{a}" y="-138" width="40" height="106" rx="3" {INC}/><path d="M{a + 20},-136 V-34" {INC}/>'
                    for a in (178, 298))
    shield = f'<path d="M346,-138 Q366,-138 370,-118 L374,-82 H346 Z" {INC}/>'
    extra = ""
    if poles:
        extra = (f'<rect x="56" y="-166" width="96" height="16" fill="{VOID}"/>'
                 f'<path d="M70,-164 L-88,-262 M98,-164 L-60,-276" stroke="{VOID}" stroke-width="5" stroke-linecap="round"/>')
    return (f'<g transform="translate({x},{y})">{extra}<path d="{body}" fill="{VOID}"/>{win}{doors}{shield}'
            f'<path d="M6,-74 H178 M218,-74 H298 M338,-74 H380" {INC}/>'
            + wheel(84, -24, 26) + wheel(300, -24, 26) + "</g>")


def label(x, y, text, size=24, rotate=0):
    """Подпись рядом с фигурой, как имена героев на вазах."""
    tr = f'transform="rotate({rotate} {x} {y})"' if rotate else ""
    return tektur(x, y, text, size, VOID, ls=4, extra=tr)


def p27_procession():
    """Процессия в манере чернофигурной вазы: гонец ведёт трамвай, троллейбус и автобус."""
    ya, yb = 540, 930
    content = f"""
<rect width="{W}" height="{H}" fill="{TERRA}"/>
<rect width="{W}" height="{H}" filter="url(#clay)" opacity=".2"/>
{tektur(56, 150, "ΠΟΜΠΗ", 116, VOID, ls=10)}
{mono(62, 192, "PROCESSION · 490 BC → NOW", 18, VOID, ls=3)}
{sticker(W - 268, 70, "[IN TRANSIT]", VOID, LIME, 20)}
{meander_band(212)}
<path d="M0,{ya - 236} H{W}" stroke="{VOID}" stroke-width="2"/>
{tram(70, ya)}
{runner_use(744, ya - 250, 0.96)}
<rect x="0" y="{ya}" width="{W}" height="7" fill="{VOID}"/>
{label(84, ya - 252, "ΤΡΑΜ")}
{label(980, ya - 238, "ΔΡΟΜΕΥΣ", 24, 90)}
{meander_band(566)}
<path d="M0,{yb - 262} H{W} M0,{yb - 276} H{W}" stroke="{VOID}" stroke-width="2"/>
{bus(150, yb, poles=True)}
{bus(620, yb)}
<rect x="0" y="{yb}" width="{W}" height="7" fill="{VOID}"/>
{label(176, yb - 186, "ΤΡΟΛΕΪ")}
{label(640, yb - 186, "ΛΕΩΦΟΡΕΙΟ")}
{meander_band(960)}
{rays(1014, 186)}
{footer()}
{crt(.22, .2)}"""
    return doc(content, CLAY_DEFS)


# ---------------- p29: греческие буквы в кириллице ----------------
PAIRS = [("Α", "А", "ALPHA"), ("Β", "В", "BETA"), ("Γ", "Г", "GAMMA"), ("Δ", "Д", "DELTA"), ("Ε", "Е", "EPSILON"),
         ("Ζ", "З", "ZETA"), ("Η", "И", "ETA"), ("Κ", "К", "KAPPA"), ("Λ", "Л", "LAMBDA"), ("Μ", "М", "MU"),
         ("Ν", "Н", "NU"), ("Ο", "О", "OMICRON"), ("Π", "П", "PI"), ("Ρ", "Р", "RHO"), ("Σ", "С", "SIGMA"),
         ("Τ", "Т", "TAU"), ("Φ", "Ф", "PHI"), ("Χ", "Х", "CHI")]


def p29_alphabet():
    """Буквы, которые кириллица взяла у греческого. Λ → Л подсвечена: она же в нашем логотипе."""
    cw, ch, x0, y0 = 160, 250, 60, 320
    cells = []
    for i, (gr, cy, name) in enumerate(PAIRS):
        x, y = x0 + (i % 6) * cw, y0 + (i // 6) * ch
        cx = x + cw / 2
        hot = gr == "Λ"
        if hot:
            cells.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" fill="{LIME}"/>')
        cells.append(mono(x + 14, y + 28, name + (" [LOGO]" if hot else ""), 12, VOID, ls=1.5))
        cells.append(tektur(cx, y + 124, gr, 92, VOID, "middle"))
        cells.append(f'<path d="M{cx - 22},{y + 146} H{cx + 22}" stroke="{VOID if hot else DIM}" stroke-width="2"/>')
        cells.append(tektur(cx, y + 226, cy, 92, VOID if hot else TERRA, "middle"))
    grid = "".join(f'<path d="M{x0 + c * cw},{y0} V{y0 + 3 * ch}" stroke="#CFC8BA" stroke-width="1.5"/>' for c in range(7))
    grid += "".join(f'<path d="M{x0},{y0 + r * ch} H{x0 + 6 * cw}" stroke="#CFC8BA" stroke-width="1.5"/>' for r in range(4))
    notes = ["Β → В · BETA READ AS [V] IN BYZANTINE GREEK", "Η → И · ETA READ AS [I]", "Σ → С · VIA LUNATE SIGMA"]
    content = f"""
<rect width="{W}" height="{H}" fill="{MARBLE}"/>
{sticker(60, 60, "GLYPH LINK [18]", VOID, LIME, 18)}
{mono(W - 60, 90, "ΑΛΦΑΒΗΤΟΣ", 20, VOID, "end", 6)}
{tektur(56, 220, "GREEK", 92, VOID, ls=2)}{tektur(392, 220, "→ CYRILLIC", 92, TERRA, ls=2)}
{mono(62, 268, "GREEK UNCIAL → CYRILLIC · 9TH–10TH C.", 18, VOID, ls=2)}
{grid}{''.join(cells)}
{''.join(mono(60, 1122 + i * 30, t, 16, VOID, ls=1.5) for i, t in enumerate(notes))}
{footer()}
{crt(.14, .18)}"""
    return doc(content)


# ---------------- p30: 3D-скан амфоры ----------------
def vase_profile(path, n=480):
    """Профиль сосуда r(h) по фотографии: маска по цвету, ручки отсекаются, профиль сглаживается."""
    src = Image.open(path).convert("RGB")
    im = src.resize((src.width * n // src.height, n), Image.LANCZOS)
    hsv = np.asarray(im.convert("HSV")).astype(int)
    mask = (hsv[..., 1] > 45) | (hsv[..., 2] < 110)
    rows = np.where(mask.sum(1) > 4)[0]
    top, bot = rows[0], rows[-1]
    body = [r for r in range(top + (bot - top) // 3, bot - (bot - top) // 5)]
    cx = int(np.median([np.mean(np.where(mask[r])[0][[0, -1]]) for r in body]))
    half = []
    for r in range(top, bot + 1):
        line = mask[r]
        lft = rgt = cx
        gap = 0
        while lft > 0 and gap < 4:
            lft -= 1
            gap = 0 if line[lft] else gap + 1
        gap = 0
        while rgt < len(line) - 1 and gap < 4:
            rgt += 1
            gap = 0 if line[rgt] else gap + 1
        half.append((rgt - lft - 8) / 2)
    raw = np.array(half, float)
    opened = grey_opening(raw, size=45, mode="nearest")        # срезает узкие выступы — места крепления ручек
    lip = int(len(raw) * 0.07)                                 # венчик сверху не трогаем
    body = np.where((raw > opened * 1.05) & (np.arange(len(raw)) >= lip), opened, raw)
    r = gaussian_filter1d(median_filter(body, 9, mode="nearest"), 2.0)
    return np.clip(r, 2, None), im.crop((max(cx - (bot - top) // 2, 0), top, cx + (bot - top) // 2, bot))


def p30_mesh():
    """Амфора Никия как 3D-сетка: профиль снят с фотографии музея, ручки отброшены."""
    prof, photo = vase_profile(MET / "orig_255627_0.jpg")
    n = len(prof)
    k = 860 / n                                    # пиксели постера на строку профиля
    tilt = math.radians(16)
    ox, oy = 420, 246                              # центр оси сверху
    dr = np.gradient(prof)                         # dr/dh, h вниз

    def screen(h, ang):
        rr = prof[h] * k
        return ox + rr * math.cos(ang), oy + h * k * math.cos(tilt) + rr * math.sin(ang) * math.sin(tilt)

    def visible(h, ang):
        # нормаль смотрит на зрителя: камера чуть сверху
        return math.sin(ang) * math.cos(tilt) + dr[h] * math.sin(tilt) > 0

    def strokes(points):
        front, back, cur, cur_vis = [], [], [], None
        for p, vis in points:
            if cur_vis is not None and vis != cur_vis:
                (front if cur_vis else back).append(cur + [p])
                cur = [p]
            else:
                cur.append(p)
            cur_vis = vis
        if cur:
            (front if cur_vis else back).append(cur)
        return front, back

    front, back = [], []
    angs = np.linspace(0, 2 * math.pi, 97)
    rings = np.linspace(4, n - 2, 34).astype(int)
    for h in rings:
        f, b = strokes([(screen(h, a), visible(h, a)) for a in angs])
        front += f
        back += b
    for a in np.linspace(0, 2 * math.pi, 33)[:-1]:
        f, b = strokes([(screen(h, a), visible(h, a)) for h in range(0, n, 3)])
        front += f
        back += b
    sil = [screen(h, 0) for h in range(n)] + [screen(h, math.pi) for h in range(n - 1, -1, -1)]
    hmax = int(np.argmax(prof[n // 4:])) + n // 4
    ratio = 2 * prof[hmax] / n
    mx = ox + prof[hmax] * k
    ymax = screen(hmax, 0)[1]

    grid = "".join(f'<path d="M{x},0 V{H}" stroke="{STEEL}" stroke-width="1" opacity=".35"/>' for x in range(0, W, 54))
    grid += "".join(f'<path d="M0,{y} H{W}" stroke="{STEEL}" stroke-width="1" opacity=".35"/>' for y in range(0, H, 54))
    pw = 220
    ph = int(pw * photo.height / photo.width)
    a = asset("p30_photo", fx.duotone(photo, VOID, MARBLE, contrast=1.4))
    chart_x, chart_y, chart_h = 830, 690, 280
    cpts = [(chart_x + prof[h] / prof.max() * 170, chart_y + h / n * chart_h) for h in range(0, n, 2)]
    corners = "".join(f'<path d="M{x},{y + dy * 18} V{y} H{x + dx * 18}" fill="none" stroke="{LIME}" stroke-width="2"/>'
                      for x, y, dx, dy in [(800, 236, 1, 1), (800 + pw, 236, -1, 1), (800, 236 + ph, 1, -1), (800 + pw, 236 + ph, -1, -1)])
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{grid}
<ellipse cx="{ox}" cy="{oy + n * k * math.cos(tilt) + 6:.0f}" rx="{prof[-1] * k * 2.2:.0f}" ry="{prof[-1] * k * 2.2 * math.sin(tilt):.0f}" fill="none" stroke="{STEEL}" stroke-width="2" stroke-dasharray="4 6"/>
<g fill="none" stroke="{STEEL}" stroke-width="1.2" opacity=".9">{''.join(f'<path d="{path_d(s)}"/>' for s in back)}</g>
<g fill="none" stroke="{LIME}" stroke-width="1.5">{''.join(f'<path d="{path_d(s)}"/>' for s in front)}</g>
<path d="{path_d(sil, True)}" fill="none" stroke="{MARBLE}" stroke-width="2.2"/>
<path d="M{2 * ox - mx:.0f},{ymax:.0f} H{mx:.0f}" stroke="{TERRA}" stroke-width="2"/>
<path d="M{2 * ox - mx:.0f},{ymax - 12:.0f} V{ymax + 12:.0f} M{mx:.0f},{ymax - 12:.0f} V{ymax + 12:.0f}" stroke="{TERRA}" stroke-width="2"/>
{sticker(mx + 18, ymax - 22, f"Ø MAX = {ratio:.2f} H", TERRA, VOID, 16, 12, 36)}
{sticker(60, 60, "SCAN [COMPLETE]", LIME, VOID, 18)}
{tektur(60, 170, "ΑΜΦΟΡΕΥΣ", 64, MARBLE, ls=6)}
{image(a, 800, 236, pw, ph)}{corners}
{mono(800, 236 + ph + 30, "SRC IMG · MET 1978.11.13", 13, DIM)}
<path d="M{chart_x},{chart_y} V{chart_y + chart_h}" stroke="{DIM}" stroke-width="1.5"/>
<path d="{path_d(cpts)}" fill="none" stroke="{LIME}" stroke-width="2"/>
{mono(chart_x, chart_y - 16, "PROFILE r(h)", 13, DIM)}
{mono(800, 1000, f"MESH 32 × {len(rings)}", 16, MARBLE)}
{mono(800, 1028, "TILT 16°", 16, MARBLE)}
{mono(800, 1056, "HANDLES [OMITTED]", 16, TERRA)}
<g transform="translate(96,1150)" stroke-width="3" fill="none">
  <path d="M0,0 H56" stroke="{TERRA}"/><path d="M0,0 V-56" stroke="{LIME}"/><path d="M0,0 L-30,24" stroke="{MARBLE}"/>
</g>
{mono(158, 1156, "X", 14, TERRA)}{mono(90, 1084, "Y", 14, LIME)}{mono(54, 1190, "Z", 14, MARBLE)}
{footer()}
{crt(.3, .22)}"""
    return doc(content)


# ---------------- данные OSM и рельефа ----------------
DATA = BRAND / "data"
ROUTES = BRAND.parent / "02 Данные и запрос в министерство" / "data" / "osm_routes_nn_2026-10-15.json"
STRELKA = (56.3346, 43.9763)
MODES = [("bus", "BUS", LIME), ("tram", "TRAM", TERRA), ("trolleybus", "TROLLEY", MARBLE), ("share_taxi", "SHARE TAXI", DIM)]
MODE_COLOR = {m: c for m, _, c in MODES}


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def routes():
    """Маршруты из выгрузки OSM без междугородних: те, что длиннее 100 км, отбрасываются."""
    ways = load("route_ways.json")
    out = []
    for r in json.loads(ROUTES.read_text(encoding="utf-8"))["elements"]:
        length = sum(line_km(ways[str(m["ref"])]["g"]) for m in r["members"]
                     if m["type"] == "way" and str(m["ref"]) in ways)
        if length <= 100:
            r["km"] = length
            out.append(r)
    return out


def projector(lat_c, lon_c, px_per_km, cx, cy):
    kx = 111.32 * math.cos(math.radians(lat_c)) * px_per_km
    ky = 111.2 * px_per_km
    return lambda lat, lon: (cx + (lon - lon_c) * kx, cy - (lat - lat_c) * ky)


def km(a, b):
    """Расстояние между точками (lat, lon) в километрах."""
    la = math.radians((a[0] + b[0]) / 2)
    return math.hypot((b[1] - a[1]) * 111.32 * math.cos(la), (b[0] - a[0]) * 111.2)


def line_km(g):
    return sum(km(g[i], g[i + 1]) for i in range(len(g) - 1))


def stop_groups():
    """Остановки, сгруппированные по названию (узлы ближе 300 м), и маршруты через каждую."""
    nodes = load("stop_nodes.json")
    by_node = {}
    for r in routes():
        key = (r["tags"].get("route"), r["tags"].get("ref", ""))
        for m in r["members"]:
            if m["type"] == "node":
                by_node.setdefault(str(m["ref"]), set()).add(key)
    groups = []
    for nid, (lat, lon, name) in nodes.items():
        if not name:
            continue
        for g in groups:
            if g["name"] == name and km((lat, lon), (g["lat"], g["lon"])) < 0.3:
                g["pts"].append((lat, lon))
                g["ids"].append(nid)
                g["routes"] |= by_node.get(nid, set())
                g["lat"] = sum(p[0] for p in g["pts"]) / len(g["pts"])
                g["lon"] = sum(p[1] for p in g["pts"]) / len(g["pts"])
                break
        else:
            groups.append({"name": name, "lat": lat, "lon": lon, "pts": [(lat, lon)], "ids": [nid],
                           "routes": set(by_node.get(nid, set()))})
    return groups


def hub():
    return max(stop_groups(), key=lambda g: len(g["routes"]))


def ref_key(ref):
    digits = "".join(ch for ch in ref if ch.isdigit())
    return (int(digits) if digits else 9999, ref)


LAT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
               ["a", "b", "v", "g", "d", "e", "yo", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t",
                "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def translit(name):
    """Латиница для названий, у которых в OSM нет name:en."""
    return "".join(LAT.get(ch.lower(), ch) for ch in name)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ---------------- p21: рельеф ----------------
def dem_load():
    d = np.load(DATA / "dem_nn.npz")
    z, tx0, ty0 = int(d["z"]), int(d["tx0"]), int(d["ty0"])

    def px(lat, lon):
        n = 2 ** z
        y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
        return ((lon + 180) / 360 * n - tx0) * 256, (y - ty0) * 256
    elev = d["dm"] / 10.0
    bad = (elev < 20) | (elev > 320)            # редкие выбросы на стыках тайлов — заменяем медианой соседей
    if bad.any():
        elev = np.where(bad, median_filter(elev, 7), elev)
    return elev, px


def ridgelines(bbox, rows, cols, left, right, top, bottom, rise, land=LIME, water=STEEL):
    """Рельеф линиями по высотам SRTM: каждая строка поднимается на высоту местности, передние линии закрывают задние.

    bbox — (lat0, lat1, lon0, lon1); rise — на сколько пикселей поднимается самая высокая точка.
    Возвращает SVG и сведения для подписей: lo/hi (м), place(lat, lon) → (x, y), peak → (x, y).
    """
    elev, px = dem_load()
    lat0, lat1, lon0, lon1 = bbox
    xa, ya = px(lat1, lon0)
    xb, yb = px(lat0, lon1)
    gy, gx = np.meshgrid(np.linspace(ya, yb, rows), np.linspace(xa, xb, cols), indexing="ij")
    e = gaussian_filter(map_coordinates(elev, [gy, gx], order=1), (0.6, 1.2))
    lo, hi = np.percentile(e, 1), e.max()
    step = (bottom - top) / (rows - 1)
    amp = rise / (hi - lo)
    sx = np.linspace(left, right, cols)

    def line_y(i, j):
        return top + i * step - max(e[i, j] - lo, 0) * amp

    parts = []
    for i in range(rows):
        base = top + i * step
        yv = base - np.clip(e[i] - lo, 0, None) * amp
        pts = list(zip(sx, yv))
        parts.append(f'<path d="{path_d(pts + [(right, base + 4), (left, base + 4)], True)}" fill="{VOID}"/>')
        flat = e[i] < lo + 3
        cur, cur_w = [], None
        for x, y, wv in zip(sx, yv, flat):
            if cur_w is not None and wv != cur_w:
                parts.append(f'<path d="{path_d(cur + [(x, y)])}" fill="none" stroke="{water if cur_w else land}" stroke-width="{1.4 if cur_w else 1.8}"/>')
                cur = []
            cur.append((x, y))
            cur_w = wv
        parts.append(f'<path d="{path_d(cur)}" fill="none" stroke="{water if cur_w else land}" stroke-width="{1.4 if cur_w else 1.8}"/>')

    def place(lat, lon):
        x, y = px(lat, lon)
        fi, fj = (y - ya) / (yb - ya) * (rows - 1), (x - xa) / (xb - xa) * (cols - 1)
        return left + fj / (cols - 1) * (right - left), line_y(int(round(fi)), int(round(fj)))

    mi, mj = np.unravel_index(np.argmax(e), e.shape)
    return "".join(parts), {"lo": lo, "hi": hi, "place": place, "peak": (sx[mj], line_y(mi, mj))}


def p21_relief():
    """Рельеф Нижнего настоящими высотами (SRTM): правый берег поднимается над Волгой и Окой."""
    rows = 70
    lines, info = ridgelines((56.235, 56.385, 43.84, 44.08), rows, 300, 40, W - 40, 330, 1150, 150)
    lo, hi = info["lo"], info["hi"]
    s_x, s_y = info["place"](*STRELKA)
    m_x, m_y = info["peak"]
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{lines}
<circle cx="{s_x:.0f}" cy="{s_y:.0f}" r="7" fill="{TERRA}"/>
<path d="M{s_x:.0f},{s_y - 14:.0f} V{s_y - 120:.0f}" stroke="{TERRA}" stroke-width="2"/>
{sticker(s_x - 74, s_y - 166, "VLG×OKA", TERRA, VOID, 16, 12, 36)}
<path d="M{m_x:.0f},{m_y - 8:.0f} L{m_x + 60:.0f},{m_y - 68:.0f} H{m_x + 84:.0f}" fill="none" stroke="{MARBLE}" stroke-width="2"/>
{mono(m_x + 90, m_y - 63, f"MAX {hi:.0f} M", 16, MARBLE)}
{sticker(60, 60, "TERRAIN [SCANNED]", LIME, VOID, 18)}
{mono(W - 60, 90, f"MIN {lo:.0f} M · MAX {hi:.0f} M", 18, MARBLE, "end")}
{tektur(56, 250, f"ΔH {hi - lo:.0f} M", 150, MARBLE, ls=-2)}
{mono(60, 1196, "SRC: SRTM · TERRAIN TILES", 14, DIM)}
{mono(W - 60, 1196, f"ROWS {rows} · N56.235–56.385", 14, DIM, "end")}
{footer()}
{crt(.3, .22)}"""
    return doc(content)


# ---------------- p22: город из названий ----------------
def p22_toponymy():
    """Все названия остановок на своих местах: центр города сливается в фактуру."""
    groups = stop_groups()
    proj = projector(56.300, 43.925, 44, W / 2, 770)
    top = hub()
    words = []
    for g in groups:
        x, y = proj(g["lat"], g["lon"])
        if -40 < x < W + 40 and 330 < y < H - 150 and g is not top:
            words.append(f'<text x="{x:.1f}" y="{y:.1f}">{esc(g["name"])}</text>')
    hx, hy = proj(top["lat"], top["lon"])
    content = f"""
<rect width="{W}" height="{H}" fill="{MARBLE}"/>
<path d="{water_path(proj)}" fill="{TERRA}" fill-rule="evenodd" opacity=".5"/>
<rect x="0" y="0" width="{W}" height="320" fill="{MARBLE}"/>
<g font-family="JetBrainsMono" font-size="9" fill="{VOID}" text-anchor="middle">{''.join(words)}</g>
<circle cx="{hx:.0f}" cy="{hy:.0f}" r="6" fill="{LIME}" stroke="{VOID}" stroke-width="2"/>
{sticker(hx + 16, hy - 50, esc(top["name"].upper()), VOID, LIME, 14, 10, 30)}
{mono(hx + 18, hy - 60, f"HUB · {len(top['routes'])} ROUTES", 13, VOID)}
{tektur(56, 210, "TOPONYMY", 128, VOID, ls=2)}
{mono(62, 258, f"{len(groups)} NAMED STOPS · ON THEIR PLACES", 18, VOID, ls=2)}
{sticker(60, 60, "INDEX [BUILT]", VOID, LIME, 18)}
{mono(W - 60, 90, "SRC: OPENSTREETMAP", 16, VOID, "end")}
{footer()}
{crt(.14, .18)}"""
    return doc(content)


# ---------------- p23: спектр маршрутов ----------------
def route_stats():
    out = []
    for r in routes():
        t = r["tags"]
        length = r["km"]
        stops_n = len({m["ref"] for m in r["members"] if m["type"] == "node" and m.get("role", "").startswith("stop")})
        out.append({"mode": t.get("route"), "ref": t.get("ref", "?"), "km": length, "stops": stops_n})
    return out


def p23_spectrum():
    """286 маршрутов как спектр: вверх — длина в км, вниз — число остановок."""
    stats = route_stats()
    order = {m: i for i, (m, _, _) in enumerate(MODES)}
    stats.sort(key=lambda s: (order.get(s["mode"], 9), ref_key(s["ref"])))
    n = len(stats)
    left, right, base = 44, W - 44, 900
    bw = (right - left) / n
    kmax = max(s["km"] for s in stats)
    smax = max(s["stops"] for s in stats)
    bars = []
    for i, s in enumerate(stats):
        x = left + i * bw
        c = MODE_COLOR.get(s["mode"], DIM)
        hu = s["km"] / kmax * 520
        hd = s["stops"] / smax * 190
        bars.append(f'<rect x="{x:.2f}" y="{base - hu:.1f}" width="{bw * .78:.2f}" height="{hu:.1f}" fill="{c}"/>')
        bars.append(f'<rect x="{x:.2f}" y="{base + 6}" width="{bw * .78:.2f}" height="{hd:.1f}" fill="{c}" opacity=".45"/>')
    longest = max(stats, key=lambda s: s["km"])
    li = stats.index(longest)
    lx = left + li * bw
    counts = {m: sum(1 for s in stats if s["mode"] == m) for m, _, _ in MODES}
    legend, x = [], 60
    for m, name, c in MODES:
        t = f"{name} {counts[m]}"
        legend.append(f'<rect x="{x}" y="1130" width="14" height="14" fill="{c}"/>' + mono(x + 24, 1143, t, 16, MARBLE))
        x += 44 + len(t) * 11
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{''.join(f'<path d="M{left},{base - k / kmax * 520:.0f} H{right}" stroke="{STEEL}" stroke-width="1" stroke-dasharray="2 6"/>' + mono(right, base - k / kmax * 520 - 6, f"{k} KM", 12, DIM, "end") for k in range(10, int(kmax), 10))}
{''.join(bars)}
<path d="M{left},{base + 3} H{right}" stroke="{MARBLE}" stroke-width="1.5"/>
<path d="M{lx + bw * .39:.1f},{base - 528} V{base - 586}" stroke="{MARBLE}" stroke-width="1.5"/>
{mono(min(lx, right - 250), base - 598, f"MAX {longest['km']:.1f} KM · ROUTE {esc(longest['ref'])}", 15, MARBLE)}
{mono(left, base - 538, "▲ LENGTH, KM", 13, DIM)}{mono(left, base + 222, "▼ STOPS", 13, DIM)}
{tektur(56, 200, "SPECTRUM", 132, MARBLE, ls=2)}
{mono(62, 246, f"{n} ROUTES · CITY + SUBURBS · BY MODE AND NUMBER", 18, LIME, ls=2)}
{sticker(60, 60, "ROUTE INDEX [READ]", LIME, VOID, 18)}
{mono(W - 60, 90, "SRC: OPENSTREETMAP · 15.10.2026", 14, DIM, "end")}
{''.join(legend)}
{footer()}
{crt(.3, .22)}"""
    return doc(content)


# ---------------- p24: остановка Λ ----------------
def chips(x, y, refs, color, fg, max_w):
    out, cx, cy = [], x, y
    for ref in refs:
        w = 16 + len(ref) * 13
        if cx + w > x + max_w:
            cx, cy = x, cy + 40
        out.append(f'<rect x="{cx}" y="{cy}" width="{w}" height="32" rx="4" fill="{color}"/>'
                   + mono(cx + w / 2, cy + 22, esc(ref), 18, fg, "middle", 0, 700))
        cx += w + 8
    return "".join(out), cy + 40


def p24_stop():
    """Табличка остановки, где вместо «А» — наша Λ. Маршруты — настоящие, с самой загруженной остановки города."""
    h = hub()
    by_mode = {}
    for mode, ref in h["routes"]:
        by_mode.setdefault(mode, set()).add(ref)
    board, y = [], 650
    for mode, name, c in MODES:
        refs = sorted(by_mode.get(mode, ()), key=ref_key)
        if not refs:
            continue
        board.append(mono(330, y + 22, name, 14, DIM, ls=2))
        ch, y = chips(470, y, refs, c, VOID, 470)
        board.append(ch)
        y += 14
    name = h["name"].upper()
    size = min(34, 440 / text_width(name, "Tektur", 1))
    total = len({r for r in h["routes"]})
    content = f"""
<rect width="{W}" height="{H}" fill="{TERRA}"/>
<rect width="{W}" height="{H}" filter="url(#clay)" opacity=".12"/>
<rect x="{W / 2 - 9}" y="560" width="18" height="{H - 560}" fill="{STEEL}"/>
<rect x="390" y="150" width="300" height="300" rx="22" fill="{LIME}"/>
<rect x="404" y="164" width="272" height="272" rx="14" fill="none" stroke="{VOID}" stroke-width="5"/>
<path transform="translate(450,200) scale(1.8)" d="{LAM}" fill="{VOID}"/>
<rect x="300" y="470" width="480" height="96" rx="6" fill="{MARBLE}"/>
{tektur(W / 2, 528 + size * .3, esc(name), size, VOID, "middle", 1)}
<rect x="300" y="600" width="480" height="{y - 590}" rx="6" fill="#16171B"/>
{''.join(board)}
{sticker(60, 60, "BOARDING [OPEN]", VOID, LIME, 18)}
{mono(W - 60, 90, f"STOP ID {h['ids'][0]}", 16, VOID, "end")}
{mono(60, 760, "ROUTES", 16, VOID, ls=3)}{tektur(56, 860, str(total), 110, VOID)}
{mono(60, 900, "THROUGH ONE STOP", 14, VOID, ls=2)}
{mono(W - 60, 760, "WAIT", 16, VOID, "end", 3)}{mono(W - 60, 836, "--:--", 56, VOID, "end", 2, 700)}
{mono(60, 1180, f"N{h['lat']:.4f} E{h['lon']:.4f}", 16, VOID)}
{mono(W - 60, 1180, "SRC: OPENSTREETMAP", 14, VOID, "end")}
{footer()}
{crt(.22, .2)}"""
    return doc(content, CLAY_DEFS)


# ---------------- p25: коридоры ----------------
def p25_corridors():
    """Сколько маршрутов проходит по каждому участку улицы: так видно, куда стянуто предложение."""
    ways = load("route_ways.json")
    use = {}
    for r in routes():
        key = (r["tags"].get("route"), r["tags"].get("ref", ""))
        for m in r["members"]:
            if m["type"] == "way":
                use.setdefault(str(m["ref"]), set()).add(key)
    proj = projector(56.305, 43.94, 42, W / 2, 770)
    items = sorted(((len(use.get(wid, ())), wid) for wid in ways), key=lambda t: t[0])
    cmax = items[-1][0]
    paths, glow = [], []
    for c, wid in items:
        pts = [proj(lat, lon) for lat, lon in ways[wid]["g"]]
        if all(not (-50 < x < W + 50 and 280 < y < H) for x, y in pts):
            continue
        t = c / cmax
        color = LIME if t > .5 else MARBLE if t > .22 else DIM if t > .08 else STEEL
        paths.append(f'<path d="{path_d(pts)}" stroke="{color}" stroke-width="{1 + 7.5 * t:.2f}"/>')
        if color == LIME:
            glow.append(f'<path d="{path_d(pts)}" stroke="{LIME}" stroke-width="{10 + 10 * t:.1f}"/>')
    peak = max(ways, key=lambda wid: (len(use.get(wid, ())), line_km(ways[wid]["g"])))
    pg = ways[peak]["g"]
    px_, py_ = proj(*pg[len(pg) // 2])
    pname = ways[peak]["name"] or "—"
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
<path d="{water_path(proj)}" fill="#1A1B20" fill-rule="evenodd"/>
<g fill="none" stroke-linecap="round" filter="url(#glow)" opacity=".35">{''.join(glow)}</g>
<g fill="none" stroke-linecap="round" stroke-linejoin="round">{''.join(paths)}</g>
<circle cx="{px_:.0f}" cy="{py_:.0f}" r="16" fill="none" stroke="{TERRA}" stroke-width="3"/>
<path d="M{px_ + 12:.0f},{py_ - 12:.0f} L{px_ + 70:.0f},{py_ - 70:.0f} H{px_ + 90:.0f}" fill="none" stroke="{TERRA}" stroke-width="2"/>
{sticker(px_ + 92, py_ - 90, f"PEAK · {cmax} ROUTES", TERRA, VOID, 16, 12, 36)}
{mono(px_ + 94, py_ - 34, esc(pname.upper()), 14, MARBLE)}
<rect x="0" y="0" width="{W}" height="280" fill="{VOID}"/>
{tektur(56, 200, "CORRIDORS", 128, MARBLE, ls=2)}
{mono(62, 246, "ROUTES PER STREET SEGMENT · OSM", 18, LIME, ls=2)}
{sticker(60, 60, "SUPPLY MAP [LIVE]", LIME, VOID, 18)}
{''.join(f'<rect x="{W - 300 + i * 60}" y="70" width="52" height="{2 + i * 2}" fill="{c}"/>' for i, c in enumerate([STEEL, DIM, MARBLE, LIME]))}
{mono(W - 300, 100, "1", 13, DIM)}{mono(W - 68, 100, str(cmax), 13, LIME, "end")}
{footer()}
{crt(.3, .22)}"""
    return doc(content, '<filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="7"/></filter>')


# ---------------- p26: канатная дорога ----------------
def p26_cable():
    """Канатная дорога через Волгу: план сверху и разрез по линии каната в одном масштабе.

    Линия, опоры и станции — из OSM, рельеф по линии — из SRTM.
    """
    data = load("cable.json")
    line = max(data["lines"], key=lambda l: line_km(l["g"]))
    g = line["g"]
    a, b = g[0], g[-1]
    elev, px = dem_load()
    n = 360
    pxy = np.array([px(la, lo) for la, lo in zip(np.linspace(a[0], b[0], n), np.linspace(a[1], b[1], n))])
    prof = gaussian_filter1d(map_coordinates(elev, [pxy[:, 1], pxy[:, 0]], order=1), 1.2)
    if prof[0] < prof[-1]:                      # высокий берег — слева
        prof, a, b = prof[::-1], b, a
    length = line_km(g)
    left, right = 70, W - 70
    kx = (right - left) / length                # пикселей на км — общий для плана и разреза
    vx = 8                                      # вертикальное преувеличение разреза

    # --- план: повёрнут так, чтобы канат шёл слева направо, как на разрезе
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

    def local(lat, lon):
        return (lon - mid[1]) * 111.32 * math.cos(math.radians(mid[0])), (lat - mid[0]) * 111.2

    bx, by = local(*b)
    rot = -math.atan2(by, bx)
    pcx, pcy = W / 2, 470

    def plan(lat, lon):
        x, y = local(lat, lon)
        xr, yr = x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot)
        return pcx + xr * kx, pcy - yr * kx

    roads = []
    for e in load("roads.json")["elements"]:
        pts = [plan(p["lat"], p["lon"]) for p in e.get("geometry", [])]
        if any(0 < x < W and 300 < y < 640 for x, y in pts):
            roads.append(f'<path d="{path_d(pts)}"/>')
    pyl_plan, pylons_s = [], []
    for nd in data["nodes"]:
        if nd["kind"] != "pylon":
            continue
        x, y = plan(nd["lat"], nd["lon"])
        pyl_plan.append(f'<rect x="{x - 5:.0f}" y="{y - 5:.0f}" width="10" height="10" fill="{MARBLE}"/>')
        pylons_s.append(km((a[0], a[1]), (nd["lat"], nd["lon"])))
    cable_plan = [plan(la, lo) for la, lo in g]
    nx, ny = -math.sin(rot), -math.cos(rot)     # куда смотрит север на повёрнутом плане
    ax_, ay_ = plan(*a)
    bx_, by_ = plan(*b)

    # --- разрез
    base = 1030
    xs = np.linspace(left, right, n)
    ys = base - 40 - (prof - prof.min()) * kx * vx / 1000
    ground = list(zip(xs, ys))
    water = prof < prof.min() + 2.5
    wxm = float(xs[water].mean()) if water.any() else W / 2
    t0 = (ys[0] - 46, ys[-1] - 30)
    cable = [(x, t0[0] + (t0[1] - t0[0]) * (x - left) / (right - left) + 24 * math.sin(math.pi * (x - left) / (right - left)))
             for x in np.linspace(left, right, 120)]
    cx_, cy_ = [p[0] for p in cable], [p[1] for p in cable]
    cab = []
    for i in range(1, 15):
        x, y = cable[int(i * 119 / 15)]
        cab.append(f'<path d="M{x:.0f},{y:.0f} V{y + 16:.0f}" stroke="{LIME}" stroke-width="2"/>'
                   f'<rect x="{x - 8:.0f}" y="{y + 16:.0f}" width="16" height="14" rx="3" fill="{LIME}"/>')
    pylons = []
    for s in pylons_s:
        if 0.05 < s < length - 0.05:
            x = left + s * kx
            gy, cy = float(np.interp(x, xs, ys)), float(np.interp(x, cx_, cy_))
            pylons.append(f'<path d="M{x - 10:.0f},{gy:.0f} L{x:.0f},{cy + 3:.0f} L{x + 10:.0f},{gy:.0f}" fill="none" stroke="{MARBLE}" stroke-width="3"/>')
    dh = prof.max() - prof.min()
    clip = '<clipPath id="planbox"><rect x="40" y="300" width="1000" height="340"/></clipPath>'
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
<g clip-path="url(#planbox)">
  <rect x="40" y="300" width="1000" height="340" fill="#16171B"/>
  <path d="{water_path(plan)}" fill="{STEEL}" fill-rule="evenodd" opacity=".75"/>
  <g fill="none" stroke="{STEEL}" stroke-width="1.2">{''.join(roads)}</g>
  <path d="{path_d(cable_plan)}" fill="none" stroke="{LIME}" stroke-width="3"/>
  {''.join(pyl_plan)}
  {mono(wxm, pcy + 56, "VOLGA", 15, MARBLE, "middle", 6)}
</g>
<rect x="40" y="300" width="1000" height="340" fill="none" stroke="{STEEL}" stroke-width="1.5"/>
{mono(56, 326, "PLAN", 14, DIM, ls=3)}
<path d="M{ax_:.0f},{ay_ - 34:.0f} V{ay_ + 34:.0f} M{bx_:.0f},{by_ - 34:.0f} V{by_ + 34:.0f}" stroke="{TERRA}" stroke-width="5"/>
{tektur(ax_ - 22, ay_ - 42, "A", 26, TERRA, "middle")}{tektur(bx_ + 22, by_ - 42, "A", 26, TERRA, "middle")}
<g transform="translate(990,346)"><path d="M0,0 L{nx * 26:.1f},{ny * 26:.1f}" stroke="{MARBLE}" stroke-width="3"/>
  <circle cx="{nx * 26:.1f}" cy="{ny * 26:.1f}" r="4" fill="{MARBLE}"/></g>
{mono(990 + nx * 26 - 28, 346 + ny * 26 + 6, "N", 14, MARBLE)}
{mono(56, 690, "SECTION A–A", 14, DIM, ls=3)}{mono(W - 56, 690, f"VERTICAL ×{vx}", 14, DIM, "end", 2)}
<path d="{path_d(ground + [(right, base + 30), (left, base + 30)], True)}" fill="#1A1B20"/>
{''.join(f'<path d="M{x:.0f},{float(np.interp(x, xs, ys)) + 6:.0f} V{base + 30}" stroke="{STEEL}" stroke-width="1"/>' for x in xs[water][::3])}
<path d="{path_d(ground)}" fill="none" stroke="{MARBLE}" stroke-width="2.5"/>
{''.join(pylons)}
<path d="{path_d(cable)}" fill="none" stroke="{LIME}" stroke-width="3"/>
{''.join(cab)}
<rect x="{left - 14}" y="{t0[0] - 6:.0f}" width="28" height="{ys[0] - t0[0] + 6:.0f}" fill="{MARBLE}"/>
<rect x="{right - 14}" y="{t0[1] - 6:.0f}" width="28" height="{ys[-1] - t0[1] + 6:.0f}" fill="{MARBLE}"/>
{mono(left, t0[0] - 22, "NIZHNY", 15, MARBLE)}{mono(right, t0[1] - 22, "BOR", 15, MARBLE, "end")}
<path d="M{left},{base + 64} H{right} M{left},{base + 52} V{base + 76} M{right},{base + 52} V{base + 76}" stroke="{MARBLE}" stroke-width="2"/>
{sticker(W / 2 - 84, base + 44, f"L = {length:.2f} KM", MARBLE, VOID, 18, 14, 40)}
{mono(left, base + 116, f"ΔH {dh:.0f} M · {len(pylons_s)} PYLONS · 14 CABINS SHOWN", 14, DIM)}
{mono(right, base + 116, "SRC: OSM · SRTM", 14, DIM, "end")}
{tektur(56, 200, "VLG CROSSING", 104, MARBLE, ls=2)}
{mono(62, 246, "AERIAL LINE OVER THE VOLGA · PLAN + SECTION", 18, LIME, ls=2)}
{sticker(60, 60, "LINK [ESTABLISHED]", LIME, VOID, 18)}
{mono(W - 60, 90, f"N{a[0]:.4f} → N{b[0]:.4f}", 14, DIM, "end")}
{footer()}
{crt(.3, .22)}"""
    return doc(content, clip)


# ---------------- p28: радиус марафона ----------------
NIGHT = BRAND / "source" / "sat" / "nn_region_night.jpg"
NIGHT_BBOX = (55.70, 56.95, 42.85, 45.10)     # как в tools/fetch_series3.py


def p28_radius():
    """Куда можно дойти за один марафон от Стрелки: круг 42,195 км поверх ночных огней области.

    Огни — NASA Black Marble, города, трассы и реки — из OSM (data/region.json, если он скачан).
    """
    cx, cy, R = W / 2, 720, 400
    proj = projector(STRELKA[0], STRELKA[1], R / 42.195, cx, cy)
    lat0, lat1, lon0, lon1 = NIGHT_BBOX
    x0, y0 = proj(lat1, lon0)
    x1, y1 = proj(lat0, lon1)
    top, bottom = 290, H - 120
    g = Image.open(NIGHT).convert("L").point(lambda v: max(0, v - 42) * 2)
    g = g.resize((int(x1 - x0), int(y1 - y0)), Image.LANCZOS).crop((int(-x0), int(top - y0), int(-x0) + W, int(bottom - y0)))
    a = asset("p28_night", fx.halftone(g.convert("RGB"), 9, LIME, VOID, invert=True))

    region = load("region.json") if (DATA / "region.json").exists() else {"places": [], "roads": [], "rivers": []}
    roads = "".join(f'<path d="{path_d([proj(la, lo) for la, lo in rd["g"]])}"/>'
                    for rd in region["roads"] if rd["hw"] in ("motorway", "trunk"))
    rivers = "".join(f'<path d="{path_d([proj(la, lo) for la, lo in rv["g"]])}"/>' for rv in region["rivers"])
    towns, boxes, inside = [], [], 0
    pop = lambda p: int(p["pop"]) if str(p["pop"]).isdigit() else 0  # noqa: E731
    for p in sorted(region["places"], key=lambda p: -pop(p)):
        x, y = proj(p["lat"], p["lon"])
        d = km(STRELKA, (p["lat"], p["lon"]))
        if not (20 < x < W - 20 and top + 20 < y < bottom - 20) or d < 3:
            continue
        ok = d <= 42.195
        inside += ok
        label = f"{(p['en'] or translit(p['name'])).upper()} {d:.1f}"
        w = len(label) * 8.4 + 8
        lx = x + 12 if x + 12 + w < W - 10 else x - 12 - w
        box = (lx - 4, y - 16, lx + w, y + 8)
        free = all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3] for b in boxes)
        towns.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{5 if ok else 3.5}" fill="{MARBLE if ok else DIM}"/>')
        if free:
            boxes.append(box)
            towns.append(f'<rect x="{lx - 4:.0f}" y="{y - 15:.0f}" width="{w:.0f}" height="22" fill="{VOID}" opacity=".8"/>'
                         + mono(lx, y + 2, esc(label), 13, MARBLE if ok else DIM, ls=0.5))
    ticks = []
    for deg in range(0, 360, 10):
        t = math.radians(deg - 90)
        r2 = R + (16 if deg % 90 == 0 else 9)
        ticks.append(f'<path d="M{cx + R * math.cos(t):.1f},{cy + R * math.sin(t):.1f} L{cx + r2 * math.cos(t):.1f},{cy + r2 * math.sin(t):.1f}"/>')
    compass = "".join(mono(cx + (R + 34) * math.cos(math.radians(d - 90)), cy + (R + 34) * math.sin(math.radians(d - 90)) + 6,
                           s, 15, LIME, "middle") for d, s in [(90, "E"), (180, "S"), (270, "W")])
    rings = "".join(f'<circle cx="{cx}" cy="{cy}" r="{R * k / 42.195:.1f}"/>' for k in (10, 20, 30))
    sweep = (f'<path d="M{cx},{cy} L{cx + R * math.cos(math.radians(-64)):.1f},{cy + R * math.sin(math.radians(-64)):.1f} '
             f'A{R},{R} 0 0 1 {cx + R * math.cos(math.radians(-20)):.1f},{cy + R * math.sin(math.radians(-20)):.1f} Z" fill="url(#sweep)"/>')
    defs = (f'<clipPath id="mapbox"><rect x="0" y="{top}" width="{W}" height="{bottom - top}"/></clipPath>'
            f'<linearGradient id="sweep" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="{LIME}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{LIME}" stop-opacity=".2"/></linearGradient>')
    sub = f"FROM VLG × OKA · {inside} TOWNS IN RANGE" if region["places"] else "FROM VLG × OKA · NIGHT LIGHTS IN RANGE"
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
{image(a, 0, top, W, bottom - top)}
<g clip-path="url(#mapbox)" fill="none" stroke-linecap="round" stroke-linejoin="round">
  <g stroke="{MARBLE}" stroke-width="1.2" opacity=".35">{roads}</g>
  <g stroke="{TERRA}" stroke-width="2.5">{rivers}</g>
  <g stroke="{STEEL}" stroke-width="1.4" stroke-dasharray="3 7">{rings}</g>
  {sweep}
  <circle cx="{cx}" cy="{cy}" r="{R}" stroke="{LIME}" stroke-width="3.5"/>
  <g stroke="{LIME}" stroke-width="2">{''.join(ticks)}</g>
  {compass}
  {''.join(towns)}
</g>
<rect x="{cx - 7}" y="{cy - 7}" width="14" height="14" fill="{TERRA}"/>
{sticker(cx + 16, cy + 14, "STRELKA", TERRA, VOID, 14, 10, 30)}
{sticker(cx - 70, cy - R - 22, "42.195 KM", LIME, VOID, 18, 12, 40)}
{tektur(56, 196, "ONE MARATHON", 104, MARBLE, ls=2)}
{mono(62, 244, sub, 18, LIME, ls=2)}
{sticker(60, 60, "RANGE [SCANNED]", LIME, VOID, 18)}
{mono(W - 60, 90, "RINGS 10 KM", 14, DIM, "end")}
{mono(60, bottom - 18, "LIGHTS: NASA BLACK MARBLE · MAP: OSM", 13, DIM)}
{footer()}
{crt(.3, .22)}"""
    return doc(content, defs)


POSTERS = {name: fn for name, fn in dict(globals()).items() if name[:1] == "p" and name[1:3].isdigit()}
