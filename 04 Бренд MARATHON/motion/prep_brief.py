"""Данные для ролика «Сводка»: город и расчёт модели (08 Модель) в координатах кадра 1920×1080.

Берёт то же, что prep_about.py (сеть, вода, дороги, остановки), плюс два перегруженных участка,
о которых докладывают районы (автобусы 18 и 55), загрузку по видам транспорта и огибающие
громкости реплик (для индикатора голоса). Пишет motion/data_brief.js (window.DATA_BRIEF).
Запуск: python motion/prep_brief.py [--solo]   (после brief_voice.py; нужен node)
"""
import json
import math
import sys
import wave
from pathlib import Path

import numpy as np

from prep_about import load_model, simplify, xy

HERE = Path(__file__).resolve().parent
SUFFIX = "_solo" if "--solo" in sys.argv else ""      # вариант «один голос»
VOICE = HERE / "out" / f"brief_voice{SUFFIX}"
FPS = 30
REPORTS = {"upper": "18", "sormovo": "55"}      # реплика → маршрут, о котором доклад


def envelope(f):
    """Громкость реплики по кадрам ролика, 0..1."""
    with wave.open(str(f)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
        sr = w.getframerate()
    n = sr // FPS
    rms = np.array([np.sqrt(np.mean(x[i:i + n] ** 2)) for i in range(0, len(x) - n, n)])
    return [round(float(v), 2) for v in np.clip(rms / (np.percentile(rms, 95) + 1e-9), 0, 1)]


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

    reports = {}
    for key, ref in REPORTS.items():
        top = max((p for p in m["problems"] if p["kind"] == "overload" and p["ref"] == ref), key=lambda p: p["peakLoad"])
        route = next(r for r in m["routes"] if r["id"] == top["routeId"])
        need = top.get("hint", {}).get("need", {})
        reports[key] = {
            "ref": ref, "line": simplify([xy(lat, lon) for lat, lon in route["shape"]]),
            "seg": [xy(m["stops"][i]["lat"], m["stops"][i]["lon"]) for i in route["stops"][top["segFrom"]: top["segTo"] + 1]],
            "from": m["stops"][top["fromStop"]]["name"], "to": m["stops"][top["toStop"]]["name"],
            "peakLoad": top["peakLoad"], "peakHour": top["peakHour"], "flow": top["flow"], "capacity": top["capacity"],
            "headwayNow": need.get("headwayNow"), "headwayNeed": need.get("headway"),
        }

    def rings(g):
        if g and isinstance(g[0][0], (int, float)):
            yield g
        else:
            for sub in g:
                yield from rings(sub)

    modes = {}
    for r in m["routes"]:
        modes.setdefault(r["mode"], []).append(status.get(r["id"], {}).get("avgLoad", 0))
    k = m["kpi"]
    data = {
        "routes": routes, "reports": reports, "strelka": strelka,
        "water": [simplify([xy(lat, lon) for lat, lon in ring], 1.0) for poly in m["water"] for ring in rings(poly)],
        "rivers": [simplify([xy(lat, lon) for lat, lon in r["g"]], 1.5) for r in m["rivers"]],
        "roads": [{"k": r["k"], "p": simplify([xy(lat, lon) for lat, lon in r["g"]], 1.5)} for r in m["roads"]],
        "stops": [xy(s["lat"], s["lon"]) for s in m["stops"]],
        "modes": {name: {"n": len(v), "load": round(sum(v) / len(v), 3)} for name, v in modes.items()},
        "kpi": {"avgLoad": k["avgLoad"], "trips": k["trips"]},
        "counts": {"routes": len(m["routes"]), "stops": len(m["stops"]),
                   "overloaded": sum(1 for s in m["status"] if s["status"] == "overloaded"),
                   "empty": sum(1 for s in m["status"] if s["status"] == "empty")},
        "env": {f.stem: envelope(f) for f in sorted(VOICE.glob("*.wav"))},
    }
    out = HERE / f"data_brief{SUFFIX}.js"
    out.write_text("window.DATA_BRIEF = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    for key, r in reports.items():
        print(f"{key}: автобус {r['ref']} {r['peakLoad']:.0%} · {r['from']} → {r['to']} · {r['flow']}/{r['capacity']} чел/ч · интервал {r['headwayNow']} → {r['headwayNeed']}")
    print("виды:", data["modes"], "| счётчики:", data["counts"], "| средняя загрузка:", k["avgLoad"], "| КБ:", out.stat().st_size // 1024)


if __name__ == "__main__":
    main()
