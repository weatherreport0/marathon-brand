"""«CODEX»: штифтовая доска с графом настоящих остановок и кратчайшим путём.

CODEX из «Словаря надписей» = база знаний, разборы алгоритмов. Граф — 16 остановок
центра Нижнего из OpenStreetMap, рёбра — граф Габриэля, лаймовый шнур — кратчайший путь
по Дейкстре с запада на восток (сначала python graph_prep.py).
Штифты стоят в перфорированной доске, шнуры натянуты между шейками штифтов.

Шаги: scene → body → pegs → cords → details → text → light → check
Без окна, всё сразу:
    blender -b --python codex.py -- out.png [сэмплы] [размер]
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl,  # noqa: E402
                 give, materials, prism, render, rrect, setup_scene, studio_light, text_obj)

GRAPH = HERE / "tex" / "graph_nn.json"

BW, BD, BR = 4.6, 3.4, 0.3        # основание
Z0, TOP = 0.12, 0.55
BX, BY, BWW, BDD = 0.0, 0.1, 3.9, 2.7   # перфорированная доска
SPAN = (3.5, 2.3)                 # куда ложится окно карты
CORD_Z = TOP + 0.22               # высота шнуров (шейка штифта)
HEAD_Z = TOP + 0.32


def load_graph():
    g = json.loads(GRAPH.read_text(encoding="utf-8"))
    W, H = g["window_m"]
    pts = [(x / W * SPAN[0] + BX, y / H * SPAN[1] + BY) for x, y in g["nodes"]]
    return g, pts


def step_scene():
    setup_scene(target_z=0.45, ortho=7.6)


def step_body():
    """Алюминиевое основание с утопленной перфорированной доской."""
    c = coll("BODY")
    M = materials()
    base = prism("base", rrect(BW + 0.12, BD + 0.12, BR + 0.06), 0.0, Z0 + 0.02, c)
    give(base, M["graphite"])
    bevel(base, 0.03)
    body = prism("body", rrect(BW, BD, BR), Z0, TOP, c)
    give(body, M["alu"])
    clear_booleans(body)
    cc = coll("CUTTERS")
    pocket = prism("cut_board", rrect(BWW, BDD, 0.12, BX, BY), TOP - 0.05, TOP + 0.1, cc)
    cut(body, pocket, "cut_board")
    bevel(body, 0.035)
    board = prism("board", rrect(BWW - 0.02, BDD - 0.02, 0.11, BX, BY), TOP - 0.05, TOP - 0.02, c)
    give(board, M["grille"])
    print("body ok")


def step_pegs():
    """Штифт на каждую остановку: воротник, стержень, шляпка.

    Начало и конец пути — терракотовые, промежуточные — лаймовые, остальные — алюминий.
    """
    c = coll("PEGS")
    M = materials()
    g, pts = load_graph()
    path = g["path"]
    for i, (x, y) in enumerate(pts):
        col = cyl(f"collar_{i}", 0.085, TOP - 0.021, TOP - 0.005, x, y, c, verts=48)
        give(col, M["rubber"])
        shaft = cyl(f"peg_{i}", 0.04, TOP - 0.08, HEAD_Z, x, y, c, verts=48)
        give(shaft, M["alu_bead"])
        if i in (path[0], path[-1]):
            hm = M["terra"]
        elif i in path:
            hm = M["lime_plastic"]
        else:
            hm = M["alu"]
        head = cyl(f"head_{i}", 0.085, HEAD_Z, HEAD_Z + 0.07, x, y, c, verts=64)
        give(head, hm)
        bevel(head, 0.025)
        # канавка на шейке, куда ложатся шнуры
        neck = cyl(f"neck_{i}", 0.05, CORD_Z - 0.03, CORD_Z + 0.03, x, y, c, verts=48)
        give(neck, M["graphite"])
    print("pegs ok", len(pts))


def cord(name, a, b, r, c, m):
    va, vb = Vector((a[0], a[1], CORD_Z)), Vector((b[0], b[1], CORD_Z))
    d = vb - va
    L = d.length - 0.1  # шнур уходит в канавки штифтов, не в их середину
    ob = cyl(name, r, -L / 2, L / 2, 0, 0, c, verts=24)
    ob.location = (va + vb) / 2
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = d.to_track_quat("Z", "Y")
    give(ob, m)
    return ob


def step_cords():
    """Рёбра графа шнурами; кратчайший путь — светящийся лаймовый шнур."""
    c = coll("CORDS")
    M = materials()
    g, pts = load_graph()
    p = g["path"]
    on_path = {tuple(sorted(e)) for e in zip(p, p[1:])}
    for a, b in g["edges"]:
        hot = (min(a, b), max(a, b)) in on_path
        cord(f"cord_{a}_{b}", pts[a], pts[b], 0.022 if hot else 0.011, c, M["light"] if hot else M["rubber"])
    print("cords ok", len(g["edges"]))


def step_details():
    """Винты и шильдик."""
    c = coll("DETAILS")
    M = materials()
    for j, (x, y) in enumerate(((-2.1, -1.5), (2.1, -1.5), (-2.1, 1.5), (2.1, 1.5))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    tag = box("tag", 0.78, 0.02, 0.18, 1.45, -BD / 2 - 0.004, (Z0 + TOP) / 2, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("details ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    z = TOP + 0.0005
    text_obj("t_codex", "CODEX", MONT, 0.2, -1.75, -1.62, z, 0, c, M["print"])
    text_obj("t_graph", "NODE 4011 · EDGE 286", MONO, 0.085, 0.35, -1.6, z, 0, c, M["print"])
    text_obj("t_tag", "[MAPPED]", MONO, 0.08, 1.2, -BD / 2 - 0.016, (Z0 + TOP) / 2 - 0.03,
             (math.radians(90), 0, 0), c, M["print"])
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.09, -1.95, -BD / 2 - 0.006, (Z0 + TOP) / 2 - 0.03,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_board",), skip=("body", "base", "shadow", "board"))


STEPS = [step_scene, step_body, step_pegs, step_cords, step_details, step_text, step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
