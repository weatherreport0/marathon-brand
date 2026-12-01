"""Готовит ресурсы для моушн-роликов: картинки, геометрию города, иконки, контуры.

Пишет motion/assets/* и motion/data.js (window.DATA = {...}).
Запуск: python motion/prep.py
"""
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from shapely.geometry import box

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
ASSETS = HERE / "assets"
sys.path.insert(0, str(BRAND / "key"))
sys.path.insert(0, str(BRAND / "posters"))
sys.path.insert(0, str(BRAND / "tools"))
import fx  # noqa: E402
import nn_map  # noqa: E402
from build_kit import ICONS  # noqa: E402
from paths import POSTERS_DIR  # noqa: E402

VOID, LIME, TERRA, MARBLE = "#121317", "#C4F01A", "#D2602A", "#ECE8DF"
W, H = 1920, 1080
MET = BRAND / "source" / "met"
SAT = BRAND / "source" / "sat" / "nn_2024-06-11.jpg"


def save(im, name, q=92):
    ASSETS.mkdir(exist_ok=True)
    p = ASSETS / name
    if name.endswith(".jpg"):
        im.convert("RGB").save(p, quality=q)
    else:
        im.save(p)
    return name


def images():
    out = {}
    close = Image.open(MET / "orig_248902_4.jpg").convert("RGB")
    close = close.resize((2400, int(2400 * close.height / close.width)), Image.LANCZOS)
    out["amphClose"] = save(fx.duotone(close, VOID, TERRA, contrast=1.5, gamma=0.9), "amph_close.jpg")

    frieze = Image.open(MET / "orig_248902_2.jpg").convert("RGB")
    for name, cx, cy, zoom, dark, light in [("runA", .30, .50, 1.6, VOID, TERRA), ("runB", .55, .47, 2.2, VOID, LIME),
                                            ("runC", .74, .50, 1.8, VOID, MARBLE), ("runD", .44, .52, 2.6, VOID, TERRA)]:
        im = fx.crop_cover(frieze, 2112, 1188, cx=cx, cy=cy, zoom=zoom)
        out[name] = save(fx.duotone(im, dark, light, contrast=1.6), f"{name}.jpg")

    # обработки одного кадра для шоурила
    base = fx.crop_cover(Image.open(MET / "orig_248902_4.jpg").convert("RGB"), W, H, cx=.45, cy=.5, zoom=1.05)
    out["trSrc"] = save(base, "tr_src.jpg")
    out["trDuo"] = save(fx.duotone(base, VOID, TERRA, contrast=1.5), "tr_duo.jpg")
    out["trHalf"] = save(fx.halftone(base, 14, VOID, MARBLE, clean=0.18), "tr_half.png")
    g = np.asarray(base.convert("L").resize((W // 24, H // 24), Image.BOX)).astype(float)
    q = np.quantile(g, [0.3, 0.55, 0.8])
    pal = np.array([fx.hex_rgb(c) for c in (VOID, TERRA, LIME, MARBLE)])
    px = pal[np.searchsorted(q, g)].astype("uint8")
    out["trPix"] = save(Image.fromarray(px).resize((W, H), Image.NEAREST), "tr_pix.png")

    sat = Image.open(SAT).convert("RGB")
    out["satLime"] = save(fx.duotone(sat, VOID, LIME, contrast=1.7, gamma=1.15), "sat_lime.jpg", 94)
    out["satHalf"] = save(fx.halftone(sat, 9, "#3B3C42", VOID, invert=True), "sat_half.png")

    (ASSETS / "posters").mkdir(parents=True, exist_ok=True)
    posters = []
    for f in sorted(POSTERS_DIR.glob("p[0-9][0-9]_*.png")):
        im = Image.open(f).convert("RGB").resize((432, 540), Image.LANCZOS)
        posters.append(save(im, f"posters/{f.stem}.jpg", 90))
    out["posters"] = posters
    return out


def city():
    """Геометрия центра Нижнего под кадр 1920×1080 (реки, улицы, трамвай, мосты, остановки)."""
    lon0, lon1 = 43.82, 44.09
    km_w = (lon1 - lon0) * 111.32 * math.cos(math.radians(56.315))
    dlat = km_w * H / W / 111.2
    lat_c = 56.315
    nn_map.W, nn_map.H = W, H
    nn_map.LAT0, nn_map.LAT1, nn_map.LON0, nn_map.LON1 = lat_c - dlat / 2, lat_c + dlat / 2, lon0, lon1
    nn_map.FRAME = box(0, 0, W, H)

    water = nn_map.water()
    roads, bridges = nn_map.roads()
    bridges = nn_map.river_bridges(bridges, water)
    tram = nn_map.trams()

    def lines(g, cls):
        out = []
        for ln in getattr(g, "geoms", [g]):
            if ln.is_empty or ln.length < 4:
                continue
            pts = [[round(x, 1), round(y, 1)] for x, y in ln.coords]
            out.append({"c": cls, "p": pts})
        return out

    all_lines = (lines(roads["minor"], "minor") + lines(roads["mid"], "mid") + lines(roads["main"], "main")
                 + lines(tram, "tram") + lines(bridges, "bridge"))
    stops = []
    for n in json.loads((BRAND / "data" / "stops.json").read_text(encoding="utf-8"))["elements"]:
        x, y = nn_map.xy(n["lat"], n["lon"])
        if 0 <= x <= W and 0 <= y <= H:
            stops.append([round(x, 1), round(y, 1)])
    sx, sy = nn_map.xy(*nn_map.STRELKA)
    return {"water": nn_map.path_d(water.simplify(0.6)), "lines": all_lines, "stops": stops,
            "strelka": [round(sx, 1), round(sy, 1)]}


def shapes():
    runner = (BRAND / "svg" / "runner.svg").read_text(encoding="utf-8")
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', runner).group(1).split()]
    d = re.search(r' d="([^"]+)"', runner).group(1)
    icons = {k: v for k, v in ICONS.items()}
    return {"runner": {"vb": vb, "d": d}, "icons": icons}


if __name__ == "__main__":
    data = {"img": images(), "city": city(), **shapes(),
            "satSize": list(Image.open(SAT).size), "satStrelka": [964, 727]}
    (HERE / "data.js").write_text("window.DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print("линий города:", len(data["city"]["lines"]), "| остановок:", len(data["city"]["stops"]),
          "| постеров:", len(data["img"]["posters"]), "| data.js КБ:", (HERE / "data.js").stat().st_size // 1024)
