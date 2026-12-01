"""Данные для 30-секундного тизера: настоящая сеть маршрутов, узлы-пересадки, матрицы и цифры проекта.

Пишет motion/data_t30.js (window.T30 = {...}). Всё считается из выгрузок OpenStreetMap и рельефа (posters/series3.py).
Запуск: python motion/prep_t30.py
"""
import heapq
import json
import sys
from pathlib import Path

from shapely.geometry import LineString

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
sys.path.insert(0, str(BRAND / "posters"))
import series3 as s3  # noqa: E402

W, H = 1920, 1080
proj = s3.projector(56.305, 43.94, 52, W / 2, 560)


def inside(pts, pad=60):
    return any(-pad < x < W + pad and -pad < y < H + pad for x, y in pts)


def main():
    rels = s3.routes()
    ways = s3.load("route_ways.json")
    use = {}
    for r in rels:
        key = (r["tags"].get("route"), r["tags"].get("ref", ""))
        for m in r["members"]:
            if m["type"] == "way":
                use.setdefault(str(m["ref"]), set()).add(key)
    lines, total_km = [], 0.0
    for wid, w in ways.items():
        if wid not in use:
            continue
        total_km += s3.line_km(w["g"])
        pts = [proj(la, lo) for la, lo in w["g"]]
        if len(pts) < 2 or not inside(pts):
            continue
        pts = list(LineString(pts).simplify(1.2).coords)
        modes = {m for m, _ in use[wid]}
        mode = "tram" if "tram" in modes else "trolleybus" if "trolleybus" in modes else "bus"
        lines.append({"c": len(use[wid]), "m": mode, "p": [[round(x, 1), round(y, 1)] for x, y in pts]})
    lines.sort(key=lambda l: l["c"])

    stops = []
    for lat, lon, _ in s3.load("stop_nodes.json").values():
        x, y = proj(lat, lon)
        if 0 <= x <= W and 0 <= y <= H:
            stops.append([round(x, 1), round(y, 1)])

    groups = sorted(s3.stop_groups(), key=lambda g: -len(g["routes"]))
    hubs, seen = [], set()
    for g in groups:
        x, y = proj(g["lat"], g["lon"])
        if g["name"] in seen or not (120 < x < W - 120 and 120 < y < H - 120):
            continue
        seen.add(g["name"])
        hubs.append({"name": g["name"], "x": round(x, 1), "y": round(y, 1), "n": len(g["routes"]),
                     "lat": g["lat"], "lon": g["lon"], "routes": g["routes"]})
        if len(hubs) == 10:
            break
    n = len(hubs)
    shared = [[len(hubs[i]["routes"] & hubs[j]["routes"]) if i != j else hubs[i]["n"] for j in range(n)] for i in range(n)]
    dist = [[round(s3.km((hubs[i]["lat"], hubs[i]["lon"]), (hubs[j]["lat"], hubs[j]["lon"])), 1) for j in range(n)]
            for i in range(n)]

    # Дейкстра между самыми далёкими пересадками; ребро — общий маршрут, вес — расстояние, км
    edges = [(i, j) for i in range(n) for j in range(i + 1, n) if shared[i][j] > 0]
    adj = {i: [] for i in range(n)}
    for i, j in edges:
        adj[i].append((j, dist[i][j]))
        adj[j].append((i, dist[i][j]))

    def dijkstra(a, b):
        best, prev, order, heap = {a: 0.0}, {}, [], [(0.0, a)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > best.get(u, 1e9) or u in order:
                continue
            order.append(u)
            if u == b:
                break
            for v, w in adj[u]:
                if d + w < best.get(v, 1e9):
                    best[v], prev[v] = d + w, u
                    heapq.heappush(heap, (d + w, v))
        if b not in best:
            return None
        path = [b]
        while path[-1] != a:
            path.append(prev[path[-1]])
        return {"a": a, "b": b, "order": order, "path": path[::-1], "km": round(best[b], 1)}

    trips = [dijkstra(a, b) for a in range(n) for b in range(n) if a < b]
    trip = max((t for t in trips if t and len(t["path"]) >= 3), key=lambda t: (len(t["path"]), t["km"]), default=None)

    peak = max(ways, key=lambda wid: (len(use.get(wid, ())), s3.line_km(ways[wid]["g"])))
    stats = route_counts(rels)
    stats.update({"stops": len(s3.load("stop_nodes.json")), "named": len(groups), "net_km": round(total_km),
                  "peak": len(use[peak]), "peak_name": ways[peak]["name"]})
    for h in hubs:
        del h["routes"], h["lat"], h["lon"]
    import series2
    series2.W, series2.H = W, H          # water_path обрезает воду по размеру кадра — у постеров он 1080×1350
    data = {"water": series2.water_path(proj), "lines": lines, "stops": stops, "hubs": hubs, "shared": shared, "dist": dist,
            "edges": edges, "trip": trip, "stats": stats}
    (HERE / "data_t30.js").write_text("window.T30 = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print("линий:", len(lines), "| остановок:", len(stops), "| пересадок:", n, "| путь:", trip and trip["path"],
          "| data_t30.js КБ:", (HERE / "data_t30.js").stat().st_size // 1024)
    print(json.dumps(stats, ensure_ascii=False))


def route_counts(rels):
    out = {"routes": len(rels)}
    for m in ("bus", "tram", "trolleybus", "share_taxi"):
        out[m] = sum(1 for r in rels if r["tags"].get("route") == m)
    return out


if __name__ == "__main__":
    main()
