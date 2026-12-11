"""OSM → data/site.json: геометрия места вокруг остановки «Улица Рождественская».

    python osm_prep.py            — берёт data/osm_raw.json, если он есть, иначе качает
    python osm_prep.py --fetch    — качает заново (Overpass, с повторами)

Система координат site.json (метры):
  • начало — центр павильона остановки на уровне земли;
  • X — вдоль Нижне-Волжской набережной на восток-северо-восток (по оси дороги);
  • Y — к Волге (на север-северо-запад), Z вверх.
Пересчёт из широты/долготы (то же делает функция to_local ниже):
    e = (lon - origin.lon) * kx;  n = (lat - origin.lat) * ky
    x =  e*cos(rot) + n*sin(rot);  y = -e*sin(rot) + n*cos(rot)
где rot = rot_deg — угол оси X от направления на восток против часовой стрелки.
"""
import json
import math
import statistics
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RAW = DATA / "osm_raw.json"
OUT = DATA / "site.json"

STOP_LAT, STOP_LON = 56.331015, 43.994635   # остановка из ТЗ
RADIUS = 330                                 # запрос с запасом, в site.json идёт всё
PAVILION_FROM_KERB = 2.4                     # центр павильона от бордюра, м (по панораме)
URLS = ["https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter"]
QUERY = f"""[out:json][timeout:60];
(
  way(around:{RADIUS},{STOP_LAT},{STOP_LON});
  node(around:{RADIUS},{STOP_LAT},{STOP_LON})[~"^(highway|amenity|public_transport|man_made|natural|barrier)$"~"."];
  relation(around:{RADIUS},{STOP_LAT},{STOP_LON})[~"^(building|natural|waterway|water)$"~"."];
);
out geom;
"""


def fetch():
    """Overpass часто отвечает 502/429: до 14 попыток, серверы по очереди, пауза растёт."""
    body = urllib.parse.urlencode({"data": QUERY}).encode()
    for i in range(14):
        url = URLS[i % len(URLS)]
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "promo-osm/1.0"})
            raw = urllib.request.urlopen(req, timeout=120).read()
            json.loads(raw)
            DATA.mkdir(exist_ok=True)
            RAW.write_bytes(raw)
            print(f"OSM: {url}, {len(raw) // 1024} КБ")
            return
        except Exception as e:  # noqa: BLE001
            print(f"  попытка {i + 1}: {url}: {str(e)[:80]}")
            time.sleep(8 + 4 * i)
    raise SystemExit("Overpass не ответил")


KX = 111320.0 * math.cos(math.radians(STOP_LAT))
KY = 111132.95 - 559.85 * math.cos(2 * math.radians(STOP_LAT))


def en(lat, lon, lat0=STOP_LAT, lon0=STOP_LON):
    return (lon - lon0) * KX, (lat - lat0) * KY


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if "--fetch" in sys.argv or not RAW.exists():
        fetch()
    els = json.loads(RAW.read_text(encoding="utf-8"))["elements"]

    # --- поворот: ось набережной рядом с остановкой (главная ось облака точек)
    pts = []
    for e in els:
        t = e.get("tags", {})
        if e["type"] == "way" and t.get("highway") == "secondary" and "набережная" in t.get("name", ""):
            for p in e["geometry"]:
                q = en(p["lat"], p["lon"])
                if math.hypot(*q) < 130:
                    pts.append(q)
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    syy = sum((p[1] - my) ** 2 for p in pts)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
    rot = 0.5 * math.atan2(2 * sxy, sxx - syy)
    ca, sa = math.cos(rot), math.sin(rot)

    def rot_xy(lat, lon):
        e_, n_ = en(lat, lon)
        return e_ * ca + n_ * sa, -e_ * sa + n_ * ca

    # --- поперечник дороги: ось и южный бордюр есть в OSM, северный — симметрично
    centre = statistics.mean(-(p[0] - 0) * sa + p[1] * ca for p in pts if abs(p[0] * ca + p[1] * sa) < 60)
    south = []
    for e in els:
        if e["type"] == "way" and e.get("tags", {}).get("barrier") == "kerb":
            for p in e["geometry"]:
                x, y = rot_xy(p["lat"], p["lon"])
                if -30 < x < 41 and 9 < centre - y < 15:
                    south.append(y)
    south_kerb = statistics.median(south)
    half = centre - south_kerb
    north_kerb = centre + half
    y0 = north_kerb + PAVILION_FROM_KERB      # центр павильона в повёрнутой системе
    # начало координат обратно в градусы
    e0, n0 = -y0 * sa, y0 * ca
    lat0, lon0 = STOP_LAT + n0 / KY, STOP_LON + e0 / KX

    def to_local(lat, lon):
        x, y = rot_xy(lat, lon)
        return [round(x, 2), round(y - y0, 2)]

    def line(e):
        return [to_local(p["lat"], p["lon"]) for p in e["geometry"]]

    def rings(e):
        """Внешние кольца: путь или отношение-мультиполигон (куски сшиваются по концам)."""
        if e["type"] == "way":
            return [line(e)]
        parts = [[to_local(p["lat"], p["lon"]) for p in m["geometry"]]
                 for m in e.get("members", []) if m["type"] == "way" and m.get("role") != "inner" and "geometry" in m]
        out = []
        while parts:
            cur = parts.pop(0)
            grown = True
            while grown and cur[0] != cur[-1]:
                grown = False
                for i, p in enumerate(parts):
                    if p[0] == cur[-1]:
                        cur += p[1:]
                    elif p[-1] == cur[-1]:
                        cur += p[-2::-1]
                    elif p[-1] == cur[0]:
                        cur = p[:-1] + cur
                    elif p[0] == cur[0]:
                        cur = p[:0:-1] + cur
                    else:
                        continue
                    parts.pop(i)
                    grown = True
                    break
            out.append(cur)
        return out

    def near(poly, r=RADIUS):
        return any(math.hypot(*p) < r for p in poly)

    site = {
        "source": "OpenStreetMap (ODbL), Overpass API",
        "origin": {"lat": round(lat0, 7), "lon": round(lon0, 7),
                   "what": "центр павильона остановки, уровень земли"},
        "stop": {"lat": STOP_LAT, "lon": STOP_LON},
        "rot_deg": round(math.degrees(rot), 3),
        "kx": round(KX, 3), "ky": round(KY, 3),
        "axes": "X вдоль набережной на ВСВ, Y к Волге, Z вверх; "
                "e=(lon-origin.lon)*kx, n=(lat-origin.lat)*ky, x=e*cos+n*sin, y=-e*sin+n*cos",
        "road": {
            "centre_y": round(centre - y0, 2),
            "south_kerb_y": round(south_kerb - y0, 2),
            "north_kerb_y": round(north_kerb - y0, 2),
            "width": round(2 * half, 2),
            "lanes": 6,
            "note": "ось и южный бордюр из OSM; северного бордюра в OSM нет — принят симметричным",
        },
        "roads": [], "paths": [], "kerbs": [], "grass": [], "fences": [], "walls": [],
        "buildings": [], "piers": [], "shore": [], "points": [],
    }

    for e in els:
        t = e.get("tags", {})
        if e["type"] == "node":
            kind = (t.get("highway") if t.get("highway") in ("street_lamp", "traffic_signals", "crossing", "bus_stop")
                    else "tree" if t.get("natural") == "tree"
                    else t.get("amenity") if t.get("amenity") in ("bench", "waste_basket") else None)
            if kind:
                site["points"].append({"kind": kind, "xy": to_local(e["lat"], e["lon"])})
            continue
        if "building" in t:
            for ring in rings(e):
                if len(ring) >= 4 and near(ring):
                    site["buildings"].append({
                        "id": e["id"], "levels": float(t.get("building:levels", 0) or 0),
                        "height": float(t["height"]) if t.get("height", "").replace(".", "").isdigit() else None,
                        "colour": t.get("building:colour"), "roof": t.get("roof:shape"),
                        "roof_colour": t.get("roof:colour"), "name": t.get("name"),
                        "addr": " ".join(filter(None, [t.get("addr:street"), t.get("addr:housenumber")])) or None,
                        "poly": ring})
        if e["type"] != "way":
            if t.get("natural") == "water":
                for m in e.get("members", []):
                    if m["type"] == "way" and "geometry" in m:
                        ln = [to_local(p["lat"], p["lon"]) for p in m["geometry"]]
                        ln = [p for p in ln if math.hypot(*p) < 520]
                        if len(ln) > 1:
                            site["shore"].append({"name": t.get("name"), "pts": ln})
            continue
        ln = line(e)
        if not near(ln):
            continue
        hw = t.get("highway")
        if hw in ("secondary", "unclassified", "residential", "service", "living_street", "pedestrian"):
            lanes = int(t.get("lanes", 1 if hw == "service" else 2))
            site["roads"].append({"id": e["id"], "kind": hw, "name": t.get("name"), "lanes": lanes,
                                  "width": float(t["width"]) if "width" in t else None, "pts": ln})
        elif hw in ("footway", "cycleway", "steps", "path"):
            site["paths"].append({"id": e["id"], "kind": hw, "sub": t.get("footway"),
                                  "surface": t.get("surface"),
                                  "width": float(t["width"]) if "width" in t else None, "pts": ln})
        elif t.get("barrier") == "kerb":
            site["kerbs"].append(ln)
        elif t.get("barrier") == "fence":
            site["fences"].append(ln)
        elif t.get("barrier") in ("retaining_wall", "wall"):
            site["walls"].append(ln)
        elif t.get("landuse") == "grass":
            site["grass"].append(ln)
        if t.get("man_made") == "pier":
            site["piers"].append({"name": t.get("name"), "poly": ln})

    OUT.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    r = site["road"]
    print(f"site.json: поворот {site['rot_deg']}°, дорога {r['width']} м "
          f"(бордюры y={r['north_kerb_y']} и {r['south_kerb_y']}), "
          f"зданий {len(site['buildings'])}, дорог {len(site['roads'])}, "
          f"дорожек {len(site['paths'])}, причалов {len(site['piers'])}, "
          f"точек {len(site['points'])}, {OUT.stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main()
