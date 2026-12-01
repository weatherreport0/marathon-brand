"""Граф для доски «CODEX»: настоящие остановки центра Нижнего и кратчайший путь.

Из data/stop_nodes.json берёт остановки в окне около 4×3 км, выбирает 16 равномерно
разнесённых (каждая следующая — самая далёкая от уже выбранных), соединяет соседей
графом Габриэля (рёбра без пересечений) и ищет алгоритмом Дейкстры кратчайший путь
между самой западной и самой восточной остановкой.

    python graph_prep.py   →   3d/tex/graph_nn.json
"""
import json
import math
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import Delaunay

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OUT = HERE / "tex" / "graph_nn.json"

CENTER = (56.315, 43.995)          # Нагорная часть, южнее Стрелки
HALF_LAT, HALF_LON = 0.017, 0.0435  # окно ~3,8 × 5,4 км, пропорции доски 3,4 : 2,4
K = 16


def main():
    raw = json.loads((DATA / "stop_nodes.json").read_text(encoding="utf-8"))
    lat0, lon0 = CENTER
    kx = 111320 * math.cos(math.radians(lat0))
    pts, names = [], []
    for lat, lon, name in raw.values():
        if abs(lat - lat0) <= HALF_LAT and abs(lon - lon0) <= HALF_LON:
            pts.append(((lon - lon0) * kx, (lat - lat0) * 110540))
            names.append(name)
    P = np.array(pts)
    # равномерная выборка: каждая следующая точка — самая далёкая от выбранных
    pick = [int(np.argmin(P[:, 0]))]
    d = np.linalg.norm(P - P[pick[0]], axis=1)
    while len(pick) < K:
        i = int(np.argmax(d))
        pick.append(i)
        d = np.minimum(d, np.linalg.norm(P - P[i], axis=1))
    Q = P[pick]
    # граф Габриэля: ребро Делоне остаётся, если в круге на нём как на диаметре нет других точек
    edges = set()
    for s in Delaunay(Q).simplices:
        for a, b in ((s[0], s[1]), (s[1], s[2]), (s[0], s[2])):
            a, b = min(a, b), max(a, b)
            m, r = (Q[a] + Q[b]) / 2, np.linalg.norm(Q[a] - Q[b]) / 2
            if all(np.linalg.norm(Q[k] - m) >= r for k in range(K) if k not in (a, b)):
                edges.add((int(a), int(b)))
    edges = sorted(edges)
    w = np.zeros((K, K))
    for a, b in edges:
        w[a, b] = w[b, a] = np.linalg.norm(Q[a] - Q[b])
    src, dst = int(np.argmin(Q[:, 0])), int(np.argmax(Q[:, 0]))
    dist, prev = dijkstra(csr_matrix(w), directed=False, indices=src, return_predecessors=True)
    path, k = [dst], dst
    while k != src:
        k = int(prev[k])
        path.append(k)
    path = path[::-1]
    info = {
        "nodes": [[round(float(x), 1), round(float(y), 1)] for x, y in Q],
        "names": [names[i] for i in pick],
        "edges": edges,
        "path": path,
        "path_m": round(float(dist[dst])),
        "window_m": [round(2 * HALF_LON * kx), round(2 * HALF_LAT * 110540)],
        "stops_in_window": len(P),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"остановок в окне {len(P)}, узлов {K}, рёбер {len(edges)}, путь {path} = {info['path_m']} м")


if __name__ == "__main__":
    main()
