"""Данные для третьей серии постеров (p21–p30): OpenStreetMap и рельеф.

Пишет в data/:
    route_ways.json  — геометрия путей, по которым идут маршруты из «02 Данные…/data»
    stop_nodes.json  — остановки этих маршрутов с названиями
    cable.json       — канатная дорога через Волгу: линия, опоры, станции
    region.json      — города, крупные дороги, Волга и Ока на ~65 км вокруг Стрелки
    dem_nn.npz       — высоты рельефа Нижнего (Terrain Tiles на AWS, источник SRTM)
и в source/sat/nn_region_night.jpg — ночные огни области (NASA VIIRS Black Marble, 2012).
Запуск: python tools/fetch_series3.py [ways stops cable region dem night]  — без аргументов всё
"""
import io
import json
import math
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image
from shapely.geometry import LineString

from paths import BRAND, PROJECT

DATA = BRAND / "data"
ROUTES = PROJECT / "02 Данные и запрос в министерство" / "data" / "osm_routes_nn_2026-10-15.json"
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.private.coffee/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter"]
UA = {"User-Agent": "marathon-project/1.0 (educational project)"}
STRELKA = (56.3346, 43.9763)


def overpass(q, rounds=4):
    """Запрос к Overpass: перебираем серверы, при перегрузке ждём и пробуем ещё раз."""
    for attempt in range(rounds):
        for url in SERVERS:
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=400) as r:
                    d = json.loads(r.read().decode("utf-8"))
                if "elements" in d:
                    return d["elements"]
                print("   нет elements:", url, flush=True)
            except Exception as e:  # noqa: BLE001 — пробуем следующий сервер
                print("  ", url, "→", e, flush=True)
            time.sleep(3)
        time.sleep(30 * (attempt + 1))
    raise SystemExit("Overpass недоступен")


def save(name, obj):
    tmp = DATA / f"{name}.tmp"
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(DATA / name)
    print(f"{name}: {(DATA / name).stat().st_size // 1024} КБ")


def coords(e, simplify=0.0):
    pts = [(p["lon"], p["lat"]) for p in e["geometry"]]
    if simplify and len(pts) > 2:
        pts = list(LineString(pts).simplify(simplify).coords)
    return [[round(lat, 5), round(lon, 5)] for lon, lat in pts]


def routes():
    return json.loads(ROUTES.read_text(encoding="utf-8"))["elements"]


def ways():
    ids = sorted({m["ref"] for r in routes() for m in r["members"] if m["type"] == "way"})
    els = overpass(f"[out:json][timeout:300];way(id:{','.join(map(str, ids))});out tags geom;")
    save("route_ways.json", {e["id"]: {"name": e.get("tags", {}).get("name", ""), "g": coords(e)}
                             for e in els if e.get("geometry")})


def stops():
    ids = sorted({m["ref"] for r in routes() for m in r["members"] if m["type"] == "node"})
    els = overpass(f"[out:json][timeout:300];node(id:{','.join(map(str, ids))});out;")
    save("stop_nodes.json", {e["id"]: [round(e["lat"], 5), round(e["lon"], 5), e.get("tags", {}).get("name", "")]
                             for e in els})


def cable():
    bb = "56.28,43.95,56.42,44.12"
    els = overpass(f'[out:json][timeout:120];(way["aerialway"]({bb});node["aerialway"]({bb}););out tags geom;')
    save("cable.json", {
        "lines": [{"id": e["id"], "kind": e["tags"].get("aerialway"), "name": e["tags"].get("name", ""), "g": coords(e)}
                  for e in els if e["type"] == "way" and e.get("geometry")],
        "nodes": [{"kind": e["tags"].get("aerialway"), "name": e["tags"].get("name", ""),
                   "lat": round(e["lat"], 5), "lon": round(e["lon"], 5)} for e in els if e["type"] == "node"],
    })


def region():
    lat, lon = STRELKA
    bb = f"{lat - 0.6:.3f},{lon - 1.08:.3f},{lat + 0.6:.3f},{lon + 1.08:.3f}"
    places = overpass(f'[out:json][timeout:120];node["place"~"^(city|town)$"]({bb});out;')
    roads = overpass(f'[out:json][timeout:300];way["highway"~"^(motorway|trunk|primary)$"]({bb});out tags geom;')
    rivers = overpass(f'[out:json][timeout:300];way["waterway"="river"]["name"~"^(Волга|Ока)$"]({bb});out tags geom;')
    save("region.json", {
        "places": [{"name": e["tags"].get("name", ""), "en": e["tags"].get("name:en", ""), "kind": e["tags"]["place"],
                    "pop": e["tags"].get("population", ""), "lat": e["lat"], "lon": e["lon"]} for e in places],
        "roads": [{"hw": e["tags"]["highway"], "ref": e["tags"].get("ref", ""), "g": coords(e, 0.0015)}
                  for e in roads if e.get("geometry")],
        "rivers": [{"name": e["tags"]["name"], "g": coords(e, 0.001)} for e in rivers if e.get("geometry")],
    })


def tile_xy(lat, lon, z):
    n = 2 ** z
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return (lon + 180) / 360 * n, y


def dem(z=12, bbox=(56.18, 56.44, 43.74, 44.16)):
    """Мозаика тайлов terrarium: высота = R·256 + G + B/256 − 32768 (метры)."""
    lat0, lat1, lon0, lon1 = bbox
    tx0, ty0 = (int(v) for v in tile_xy(lat1, lon0, z))
    tx1, ty1 = (int(v) for v in tile_xy(lat0, lon1, z))
    rows = []
    for ty in range(ty0, ty1 + 1):
        row = []
        for tx in range(tx0, tx1 + 1):
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                a = np.asarray(Image.open(io.BytesIO(r.read())).convert("RGB")).astype(np.float64)
            row.append(a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768)
        rows.append(np.hstack(row))
    elev = np.vstack(rows)
    np.savez_compressed(DATA / "dem_nn.npz", dm=np.round(elev * 10).astype(np.int16), z=z, tx0=tx0, ty0=ty0)
    print(f"dem_nn.npz: {elev.shape[1]}×{elev.shape[0]} px, {elev.min():.0f}…{elev.max():.0f} м")


NIGHT_BBOX = (55.70, 56.95, 42.85, 45.10)     # lat0, lat1, lon0, lon1 — с запасом вокруг круга 42,195 км


def night():
    lat0, lat1, lon0, lon1 = NIGHT_BBOX
    url = ("https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0"
           f"&LAYERS=VIIRS_Black_Marble&STYLES=&CRS=EPSG:4326&BBOX={lat0},{lon0},{lat1},{lon1}"
           "&WIDTH=1600&HEIGHT=1600&FORMAT=image/jpeg")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        im = Image.open(io.BytesIO(r.read())).convert("RGB")
    dst = BRAND / "source" / "sat" / "nn_region_night.jpg"
    im.save(dst, quality=92)
    print(f"{dst.name}: {im.size[0]}×{im.size[1]}")


if __name__ == "__main__":
    jobs = {"ways": ways, "stops": stops, "cable": cable, "region": region, "dem": dem, "night": night}
    for name in sys.argv[1:] or jobs:
        print("→", name, flush=True)
        jobs[name]()
