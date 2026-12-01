"""Схема центра Нижнего Новгорода из данных OpenStreetMap для карточки постера.

Берёт выгрузки из brand/data/: water_full.json (Волга и Ока), roads.json (основные улицы),
trams.json (трамвайные пути). Пишет key/nn_map.svg — группу <g> под рамку W×H.
Запуск: python key/nn_map.py
"""
import json
import math
from pathlib import Path

from shapely.geometry import LineString, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

BRAND = Path(__file__).resolve().parent.parent
DATA = BRAND / "data"
W, H = 400, 220
# рамка вокруг Стрелки — места слияния Оки и Волги
LAT0, LAT1 = 56.2745, 56.3555
LON0, LON1 = 43.827, 44.093
STRELKA = (56.3346, 43.9763)

WATER, ROAD, MAIN, BRIDGE, TRAM, TERRA = "#2C2E36", "#34353C", "#4A4B52", "#ECE8DF", "#C4F01A", "#D2602A"


def xy(lat, lon):
    return (lon - LON0) / (LON1 - LON0) * W, (LAT1 - lat) / (LAT1 - LAT0) * H


FRAME = box(0, 0, W, H)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))["elements"]


def line(geom):
    return LineString([xy(p["lat"], p["lon"]) for p in geom if p])


def path_d(g):
    if g.is_empty:
        return ""
    parts = getattr(g, "geoms", [g])
    out = []
    for p in parts:
        if p.geom_type == "Polygon":
            for ring in [p.exterior, *p.interiors]:
                c = list(ring.coords)
                out.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in c) + "Z")
        elif p.geom_type == "LineString":
            c = list(p.coords)
            if len(c) > 1:
                out.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in c))
    return "".join(out)


def water():
    polys = []
    for e in load("water_full.json"):
        if e["type"] == "way":
            pts = [xy(p["lat"], p["lon"]) for p in e["geometry"]]
            if len(pts) > 3:
                polys.append(Polygon(pts).buffer(0))
        else:
            outer = [line(m["geometry"]) for m in e["members"] if m.get("role") == "outer" and m.get("geometry")]
            inner = [line(m["geometry"]) for m in e["members"] if m.get("role") == "inner" and m.get("geometry")]
            o = unary_union(list(polygonize(linemerge(outer))))
            i = unary_union(list(polygonize(linemerge(inner)))) if inner else None
            polys.append(o.difference(i) if i is not None else o)
    return unary_union(polys).intersection(FRAME).simplify(0.35)


ROAD_CLASS = {"motorway": "main", "trunk": "main", "primary": "main",
              "secondary": "mid", "tertiary": "minor"}


def merged(lines):
    """Склеивает отрезки в непрерывные линии и только потом упрощает — так не появляются разрывы."""
    g = unary_union([ln for ln in lines if not ln.is_empty])
    if g.geom_type == "MultiLineString":
        g = linemerge(g)
    return g.simplify(0.4)


def roads():
    groups = {"main": [], "mid": [], "minor": []}
    bridges = []
    for e in load("roads.json"):
        g = line(e["geometry"]).intersection(FRAME)
        if g.is_empty:
            continue
        kind = ROAD_CLASS[e["tags"]["highway"].replace("_link", "")]
        groups[kind].append(g)
        if e["tags"].get("bridge") == "yes" and kind != "minor":
            bridges.append(g)
    return {k: merged(v) for k, v in groups.items()}, merged(bridges)


def trams():
    rails = [line(e["geometry"]).intersection(FRAME) for e in load("trams.json")
             if e["tags"].get("service") not in ("yard", "siding", "spur", "crossover")]
    g = merged(rails)
    # убираем только короткие тупики (отстойники): на схеме они выглядят как обрывки
    comps = list(getattr(g, "geoms", [g]))
    loose = set(dangling(g))
    keep = [ln for ln in comps
            if ln.length >= 8 or not ({tuple(map(round, ln.coords[0])), tuple(map(round, ln.coords[-1]))} & loose)]
    # мелкие кусочки удаляем по одному, если это не создаёт новых висящих концов
    for ln in sorted([c for c in keep if c.length < 5], key=lambda c: c.length):
        trial = [c for c in keep if c is not ln]
        if len(dangling(unary_union(trial))) <= len(dangling(unary_union(keep))):
            keep = trial
    return unary_union(keep)


def dangling(g, tol=1.0):
    """Концы линий, которые ни с чем не соединены и не упираются в край схемы."""
    ends = []
    for ln in getattr(g, "geoms", [g]):
        c = list(ln.coords)
        ends += [c[0], c[-1]]
    others = getattr(g, "geoms", [g])
    out = []
    for x, y in ends:
        if min(x, y, W - x, H - y) < 3:
            continue
        pt = LineString([(x, y), (x + 1e-6, y)])
        touching = sum(1 for o in others if o.distance(pt) < tol)
        if touching < 2:
            out.append((round(x), round(y)))
    return out


def river_bridges(bridges, water_geom):
    """Оставляет только мосты через Волгу и Оку, не обрезанные краем схемы."""
    edge = FRAME.exterior
    keep = [b for b in getattr(bridges, "geoms", [bridges])
            if b.length > 6 and b.intersection(water_geom.buffer(1.5)).length > 0.35 * b.length
            and b.distance(edge) > 2]
    return unary_union(keep) if keep else LineString()


def main():
    rd, bridges = roads()
    water_geom = water()
    bridges = river_bridges(bridges, water_geom)
    tram = trams()
    loose = dangling(tram)
    print("висящие концы трамвая:", loose or "нет")
    sx, sy = xy(*STRELKA)
    st = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    svg = (f'<g>'
           f'<path d="{path_d(water_geom)}" fill="{WATER}" fill-rule="evenodd"/>'
           f'<path d="{path_d(rd["minor"])}" {st} stroke="{ROAD}" stroke-width=".6" opacity=".8"/>'
           f'<path d="{path_d(rd["mid"])}" {st} stroke="{ROAD}" stroke-width="1"/>'
           f'<path d="{path_d(rd["main"])}" {st} stroke="{MAIN}" stroke-width="1.5"/>'
           f'<path d="{path_d(tram)}" {st} stroke="{TRAM}" stroke-width="1.3"/>'
           + "".join(f'<circle cx="{x}" cy="{y}" r="2.4" fill="#121317" stroke="{TRAM}" stroke-width="1.2"/>'
                     for x, y in loose) +
           f'<path d="{path_d(bridges)}" {st} stroke="{BRIDGE}" stroke-width="2"/>'
           f'<rect x="{sx - 5:.1f}" y="{sy - 5:.1f}" width="10" height="10" fill="{TERRA}"/>'
           f'</g>')
    (BRAND / "key" / "nn_map.svg").write_text(svg, encoding="utf-8")
    print(f"nn_map.svg: {len(svg) // 1024} КБ, Стрелка в ({sx:.0f}, {sy:.0f})")


if __name__ == "__main__":
    main()
