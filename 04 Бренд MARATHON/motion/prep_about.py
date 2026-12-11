"""Данные для ролика «О проекте»: город из модели (08 Модель) в координатах кадра 1920×1080.

Берёт сеть и базовый расчёт модели: все маршруты с загрузкой, воду, дороги, остановки
и самый перегруженный участок (автобус 40). Пишет motion/data_about.js (window.DATA_ABOUT).
Запуск: python motion/prep_about.py   (нужен node: данные модели лежат в .js)
"""
import json
import math
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent.parent / "08 Модель" / "site" / "data"
W, H = 1920, 1080

# Весь город по высоте кадра, карта сдвинута вправо: слева место под текст.
LAT_C, LON_C = 56.277, 43.851
PX_PER_KM = 27.5
CX, CY = 1215, 540
KM_LAT = 111.2
KM_LON = 111.32 * math.cos(math.radians(LAT_C))


def xy(lat, lon):
    return [round(CX + (lon - LON_C) * KM_LON * PX_PER_KM, 1), round(CY - (lat - LAT_C) * KM_LAT * PX_PER_KM, 1)]


def load_model():
    js = """
    global.window = {};
    for (const f of ['city.js', 'results.js', 'basemap.js']) require(process.argv[1] + '/' + f);
    const C = window.DATA_CITY, R = window.DATA_RESULTS, B = window.DATA_BASEMAP;
    process.stdout.write(JSON.stringify({
      stops: C.stops, routes: C.routes.map(r => ({ id: r.id, ref: r.ref, mode: r.mode, name: r.name, stops: r.stops, shape: r.shape })),
      status: R.imbalance.routes.map(r => ({ id: r.id, avgLoad: r.avgLoad, peakLoad: r.peakLoad, status: r.status })),
      problems: R.imbalance.problems, kpi: R.kpi, zones: C.zones.length,
      water: B.water, roads: B.roads, rivers: B.rivers }));
    """
    out = subprocess.run(["node", "-e", js, str(MODEL)], capture_output=True, check=True)
    return json.loads(out.stdout.decode("utf-8"))


def simplify(pts, eps=1.2):
    """Отбрасывает точки ближе eps пикселей к предыдущей: короче data.js, линия та же."""
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= eps:
            out.append(p)
    if out[-1] is not pts[-1]:
        out.append(pts[-1])
    return out


def main():
    m = load_model()
    status = {s["id"]: s for s in m["status"]}
    strelka = xy(56.3305, 43.9750)

    routes = []
    for r in m["routes"]:
        pts = simplify([xy(lat, lon) for lat, lon in r["shape"]])
        if len(pts) < 2:
            continue
        s = status.get(r["id"], {})
        d = min(math.hypot(x - strelka[0], y - strelka[1]) for x, y in pts)
        routes.append({"id": r["id"], "m": r["mode"][0], "p": pts, "load": round(s.get("avgLoad", 0), 3),
                       "peak": round(s.get("peakLoad", 0), 3), "st": {"overloaded": "x", "empty": "e"}.get(s.get("status"), "k"), "d": round(d)})

    # самый перегруженный участок — первый в списке проблем модели
    top = next(p for p in m["problems"] if p["kind"] == "overload")
    route = next(r for r in m["routes"] if r["id"] == top["routeId"])
    stops = route["stops"]
    seg_ids = stops[top["segFrom"]: top["segTo"] + 1]
    bus = {
        "id": route["id"], "ref": route["ref"], "name": route["name"],
        "line": simplify([xy(lat, lon) for lat, lon in route["shape"]]),
        "seg": [xy(m["stops"][i]["lat"], m["stops"][i]["lon"]) for i in seg_ids],
        "from": m["stops"][top["fromStop"]]["name"], "to": m["stops"][top["toStop"]]["name"],
        "peakLoad": top["peakLoad"], "peakHour": top["peakHour"], "flow": top["flow"], "capacity": top["capacity"],
    }

    def rings(g):          # контур — список точек; в подложке бывают и списки контуров (полигон с дырами)
        if g and isinstance(g[0][0], (int, float)):
            yield g
        else:
            for sub in g:
                yield from rings(sub)

    water = [simplify([xy(lat, lon) for lat, lon in ring], 1.0) for poly in m["water"] for ring in rings(poly)]
    rivers = [simplify([xy(lat, lon) for lat, lon in r["g"]], 1.5) for r in m["rivers"]]
    roads = [{"k": r["k"], "p": simplify([xy(lat, lon) for lat, lon in r["g"]], 1.5)} for r in m["roads"]]
    stop_pts = [xy(s["lat"], s["lon"]) for s in m["stops"]]

    k = m["kpi"]
    counts = {"zones": m["zones"], "overloaded": sum(1 for s in m["status"] if s["status"] == "overloaded"),
              "empty": sum(1 for s in m["status"] if s["status"] == "empty")}
    data = {"routes": routes, "bus": bus, "water": water, "rivers": rivers, "roads": roads, "stops": stop_pts,
            "strelka": strelka, "kpi": {"avgLoad": k["avgLoad"], "trips": k["trips"], "crowdedShare": k["crowdedShare"]},
            "counts": {"routes": len(m["routes"]), "stops": len(m["stops"]), **counts}}
    (HERE / "data_about.js").write_text("window.DATA_ABOUT = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                        encoding="utf-8")
    print("маршрутов:", len(routes), "| остановок:", len(stop_pts), "| перегружено:", counts["overloaded"],
          "| пустых:", counts["empty"], "| автобус", bus["ref"], f"{bus['peakLoad']:.0%}", bus["from"], "→", bus["to"],
          "| data_about.js КБ:", (HERE / "data_about.js").stat().st_size // 1024)


if __name__ == "__main__":
    main()
