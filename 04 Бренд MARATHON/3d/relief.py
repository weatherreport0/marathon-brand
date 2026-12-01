"""Рельефный стол «ZONE 52»: настоящий рельеф Нижнего Новгорода вокруг Стрелки.

Квадрат около 10×10 км по данным SRTM (сначала python relief_prep.py).
Высоты подняты примерно в 10 раз и разбиты на террасы через 15 м — как фрезерованная
модель из слоёв. Поверх уровня рек лежит лаймовое стекло: Волга и Ока проступают
сами там, где земля ниже воды. На Стрелке — булавка с флажком VLG×OKA.
ZONE и 52 (код региона), VLG×OKA — из «Словаря надписей».

Шаги: scene → body → terrain → water → marker → details → text → light → check
Без окна, всё сразу:
    blender -b --python relief.py -- out.png [сэмплы] [размер]
"""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl,  # noqa: E402
                 give, link, mat, materials, prism, render, rrect, setup_scene, setv, srgb,
                 studio_light, text_obj, LIME)

HEIGHTS = HERE / "tex" / "relief_nn.npy"

BW, BR = 4.4, 0.3                 # основание: сторона, радиус углов
Z0, TOP = 0.12, 0.7               # низ и верх основания
TW = 3.6                          # ниша под рельеф
TF = TOP - 0.42                   # дно ниши
RS = 3.5                          # сторона рельефа
LIFT = 0.55                       # высота рельефа от низшей точки до высшей
STEP_M = 15.0                     # шаг террас, м
WATER_M = 62.5                    # уровень воды: на сглаженном SRTM реки лежат на 60…62 м
TURN = True                       # рельеф повёрнут на 180°: Нагорная часть сзади, иначе её обрыв закрывает Оку


def load_heights():
    h = np.load(HEIGHTS)
    return h[::-1, ::-1] if TURN else h


def plaster():
    m, nt, b = mat("PLASTER")
    setv(b, "Base Color", srgb("#C9C4B9"))
    setv(b, "Roughness", 0.75)
    return m


def step_scene():
    setup_scene(target_z=0.55, ortho=7.4)


def step_body():
    """Алюминиевое основание с нишей под рельеф."""
    c = coll("BODY")
    M = materials()
    base = prism("base", rrect(BW + 0.12, BW + 0.12, BR + 0.06), 0.0, Z0 + 0.02, c)
    give(base, M["graphite"])
    bevel(base, 0.03)
    body = prism("body", rrect(BW, BW, BR), Z0, TOP, c)
    give(body, M["alu"])
    clear_booleans(body)
    cc = coll("CUTTERS")
    tray = prism("cut_tray", rrect(TW, TW, 0.12), TF, TOP + 0.1, cc)
    cut(body, tray, "cut_tray")
    bevel(body, 0.035)
    print("body ok")


def terrace(h):
    """Террасы от уровня воды: русла под стеклом, всё выше реки — ступенями по STEP_M.

    Первая ступень начинается чуть выше воды, поэтому низкий левый берег не тонет.
    Между ступенями — короткий крутой подъём.
    """
    s = (h - WATER_M) / STEP_M
    f = s - np.floor(s)
    rise = np.clip((f - 0.68) / 0.32, 0, 1)  # подъём пошире: на узком сетка даёт «лесенку»
    rise = rise * rise * (3 - 2 * rise)
    land = WATER_M + 1.5 + (np.floor(s) + rise) * STEP_M
    bed = WATER_M - 1.0
    return np.where(h < WATER_M, bed, land)


def height_to_z(hm, lo, hi):
    return TF + 0.06 + (hm - lo) / (hi - lo) * LIFT


def step_terrain():
    """Сетка рельефа с боковыми стенками и дном — цельная «фрезерованная» плита."""
    c = coll("TERRAIN")
    M = materials()
    h = load_heights().astype(np.float64)
    lo, hi = float(h.min()), float(h.max())
    t = terrace(h)
    n = h.shape[0]
    xs = np.linspace(-RS / 2, RS / 2, n)
    ys = np.linspace(RS / 2, -RS / 2, n)  # строка 0 — север, это +Y
    zz = height_to_z(t, lo, hi)
    verts = [(xs[j], ys[i], zz[i, j]) for i in range(n) for j in range(n)]
    faces = [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1)
             for i in range(n - 1) for j in range(n - 1)]
    # контур по краю (по часовой, если смотреть сверху на сетку со строкой 0 на севере)
    ring = ([j for j in range(n)] + [i * n + n - 1 for i in range(1, n)]
            + [(n - 1) * n + j for j in range(n - 2, -1, -1)] + [i * n for i in range(n - 2, 0, -1)])
    b0 = len(verts)
    for k in ring:
        x, y, _ = verts[k]
        verts.append((x, y, TF + 0.001))
    m = len(ring)
    for a in range(m):
        b = (a + 1) % m
        faces.append((ring[a], b0 + a, b0 + b, ring[b]))
    faces.append(tuple(range(b0 + m - 1, b0 - 1, -1)))
    me = bpy.data.meshes.new("terrain")
    me.from_pydata(verts, [], faces)
    me.validate()
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)  # стенки и дно смотрят наружу
    bm.to_mesh(me)
    bm.free()
    me.update()
    ob = link(bpy.data.objects.new("terrain", me), c)
    for p in me.polygons:
        p.use_smooth = True
    give(ob, plaster())  # матовый, как гипсовый макет: ступени читаются тенью
    info = {"lo": lo, "hi": hi, "center_z": float(zz[n // 2, n // 2])}
    ob["relief"] = json.dumps(info)
    print("terrain ok", {k: round(v, 3) for k, v in info.items()})


def water_material():
    m, nt, b = mat("WATER_LIME")
    setv(b, "Base Color", srgb("#DDF77E"))
    setv(b, "Transmission Weight", 1.0)
    setv(b, "Roughness", 0.08)
    setv(b, "IOR", 1.33)
    setv(b, "Coat Weight", 0.5)
    setv(b, "Emission Color", srgb(LIME))
    setv(b, "Emission Strength", 0.35)
    return m


def step_water():
    """Лаймовое стекло на уровне рек: видно только там, где земля ниже воды."""
    c = coll("WATER")
    h = load_heights()
    zw = height_to_z(WATER_M, float(h.min()), float(h.max()))
    w = box("water", RS - 0.004, RS - 0.004, 0.03, 0, 0, zw - 0.015, c)
    give(w, water_material())
    print("water ok", round(zw, 3))


def step_marker():
    """Булавка на Стрелке с терракотовым флажком VLG×OKA."""
    c = coll("MARKER")
    M = materials()
    h = load_heights()
    zc = height_to_z(float(terrace(np.array([h[h.shape[0] // 2, h.shape[1] // 2]]))[0]),
                     float(h.min()), float(h.max()))
    top = zc + 0.75
    pin = cyl("pin", 0.022, zc - 0.05, top, 0, 0, c, verts=32)
    give(pin, M["graphite"])
    head = cyl("pin_head", 0.05, top - 0.02, top + 0.03, 0, 0, c, verts=48)
    give(head, M["terra"])
    bevel(head, 0.015)
    flag = box("flag", 0.02, 0.62, 0.22, 0.0, 0.33, top - 0.15, c)
    give(flag, M["terra"])
    bevel(flag, 0.006, 3)
    foot = cyl("pin_foot", 0.07, zc - 0.005, zc + 0.02, 0, 0, c, verts=48)
    give(foot, M["graphite"])
    bevel(foot, 0.008, 3)
    print("marker ok", round(zc, 3))


def step_details():
    """Винты и шильдик."""
    c = coll("DETAILS")
    M = materials()
    for j, (x, y) in enumerate(((-2.0, -2.0), (2.0, -2.0), (-2.0, 2.0), (2.0, 2.0))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    # стрелка на север: рельеф повёрнут, поэтому север — к переднему краю (−Y)
    tip = -2.06 if TURN else 2.06
    back = -1.90 if TURN else 1.90
    pts = [(-1.55, tip), (-1.47, back), (-1.63, back)]
    if not TURN:
        pts = pts[::-1]
    tri = prism("north_arrow", pts, TOP - 0.002, TOP + 0.004, c)
    give(tri, M["terra"])
    tag = box("tag", 0.7, 0.02, 0.2, 1.4, -BW / 2 - 0.004, (Z0 + TOP) / 2, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("details ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    h = load_heights()
    zc = height_to_z(float(terrace(np.array([h[h.shape[0] // 2, h.shape[1] // 2]]))[0]),
                     float(h.min()), float(h.max()))
    top = zc + 0.75
    text_obj("t_flag", "VLG×OKA", MONO, 0.1, 0.012, 0.08, top - 0.19, (math.radians(90), 0, math.radians(90)),
             c, M["marble"])
    text_obj("t_north", "N", MONO, 0.1, -1.42, -2.0, TOP + 0.0005, 0, c, M["print"])
    fz = (Z0 + TOP) / 2 - 0.1
    text_obj("t_52", "52", MONT, 0.3, -1.95, -BW / 2 - 0.006, fz, (math.radians(90), 0, 0), c, M["print"])
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.1, -1.4, -BW / 2 - 0.006, fz + 0.02, (math.radians(90), 0, 0),
             c, M["print"])
    text_obj("t_tag", "ZONE", MONO, 0.09, 1.2, -BW / 2 - 0.016, (Z0 + TOP) / 2 - 0.03, (math.radians(90), 0, 0),
             c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_tray",), skip=("body", "base", "shadow"))


STEPS = [step_scene, step_body, step_terrain, step_water, step_marker, step_details, step_text,
         step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
