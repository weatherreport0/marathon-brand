"""Устройство «Λ-490»: алюминиевый корпус со стеклянной Λ в стиле MΛRΛTHON.

Сцена строится по шагам, чтобы её можно было собирать вживую через bridge.py:
    scene → body → recess → glass → details → text → light → render

Без окна, всё сразу:
    blender -b --python device.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl, give,  # noqa: E402
                 materials, octagon, offset_poly, prism, render, ring, setup_scene,
                 studio_light, text_obj)

# ---------------------------------------------------------------- размеры
W = 4.0            # сторона корпуса
CH = 0.42          # срез двух углов (как у плашек Marathon)
Z0, Z1 = 0.12, 0.62  # низ и верх корпуса (под ним тёмная подставка 0..Z0)
TOP = Z1


def outline(w=W, ch=CH):
    """Квадрат со срезанными углами: задний левый и передний правый."""
    h = w / 2
    return [(-h, -h), (h - ch, -h), (h, -h + ch), (h, h), (-h + ch, h), (-h, h - ch)]


def step_scene():
    setup_scene(target_z=0.35, ortho=7.2)


def step_body():
    """Корпус из алюминия на тёмной подставке."""
    c = coll("BODY")
    M = materials()
    base = prism("base", offset_poly(outline(), -0.06), 0.0, Z0 + 0.02, c)
    give(base, M["graphite"])
    bevel(base, 0.03)
    body = prism("body", outline(), Z0, Z1, c)
    give(body, M["alu"])
    bevel(body, 0.045)
    print("body ok")


def step_recess():
    """Канавка по краю верха и ступенчатое гнездо под стекло."""
    body = bpy.data.objects["body"]
    clear_booleans(body)
    c = coll("CUTTERS")
    groove = ring("cut_groove", offset_poly(outline(), 0.17), offset_poly(outline(), 0.205),
                  TOP - 0.035, TOP + 0.1, c)
    lip = prism("cut_lip", octagon(2.95, 0.55, -0.12, 0.12), TOP - 0.07, TOP + 0.1, c)
    pit = prism("cut_pit", octagon(2.62, 0.42, -0.12, 0.12), TOP - 0.30, TOP + 0.1, c)
    # прорези вентиляции на передней грани (смотрит в камеру слева)
    slot = box("cut_vent", 0.045, 0.2, 0.2, 0.15, -W / 2, (Z0 + Z1) / 2, c)
    arr = slot.modifiers.new("Array", "ARRAY")
    arr.count = 14
    arr.relative_offset_displace = (2.3, 0, 0)
    for k in (groove, lip, pit, slot):
        cut(body, k, "cut_" + k.name)
    bevel(body, 0.03)  # фаска после вырезов — края мягкие
    # дно гнезда — тёмная вставка
    cf = coll("TRAY")
    M = materials()
    floor = prism("tray_floor", octagon(2.6, 0.41, -0.12, 0.12), TOP - 0.30, TOP - 0.27, cf)
    give(floor, M["graphite"])
    print("recess ok")


LAMBDA_PIECES = [
    # Λ из monogram.svg (0..100), разрезанная на три части как на референсе
    [(38, 0), (62, 0), (76.44, 38), (55.16, 38), (50, 24), (44.84, 38), (23.56, 38)],
    [(22.42, 41), (43.74, 41), (22, 100), (0, 100)],
    [(56.26, 41), (77.58, 41), (100, 100), (78, 100)],
]


def lambda_pts(piece, s=0.021, cx=-0.12, cy=0.12):
    # svg y вниз → мир +Y; обход против часовой
    pts = [((x - 50) * s + cx, (52 - y) * s + cy) for x, y in piece]
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
               for i in range(len(pts)))
    return pts if area > 0 else list(reversed(pts))


def step_glass():
    """Три стеклянных блока Λ и лаймовая подсветка под ними."""
    c = coll("GLASS")
    M = materials()
    z0 = TOP - 0.27
    for i, piece in enumerate(LAMBDA_PIECES):
        g = prism(f"glass_{i}", lambda_pts(piece), z0 + 0.01, TOP + 0.16, c)
        give(g, M["glass"])
        bevel(g, 0.035, angle=30)
        glow = prism(f"glow_{i}", offset_poly(lambda_pts(piece), 0.05), z0, z0 + 0.008, c)
        give(glow, M["light"])
    print("glass ok")


def step_details():
    """Ручка, кнопки, винты, светодиод и шильдик."""
    c = coll("DETAILS")
    M = materials()
    h = W / 2
    # терракотовая ручка с насечкой
    k = cyl("knob", 0.19, TOP, TOP + 0.2, 1.48, 1.0, c, verts=128)
    give(k, M["terra"])
    bevel(k, 0.02)
    ridge = box("knob_ridge", 0.03, 0.014, 0.17, 0, 0, 0, c)
    give(ridge, M["terra"])
    bevel(ridge, 0.005, 3)
    for i in range(36):
        r2 = ridge if i == 0 else ridge.copy()
        if i:
            c.objects.link(r2)
        a = 2 * math.pi * i / 36
        r2.location = (1.48 + 0.19 * math.cos(a), 1.0 + 0.19 * math.sin(a), TOP + 0.1)
        r2.rotation_euler = (0, 0, a)
    mark = box("knob_mark", 0.11, 0.022, 0.006, 1.48 + 0.06, 1.0, TOP + 0.2, c)
    give(mark, M["marble"])
    ring_base = cyl("knob_ring", 0.23, TOP - 0.01, TOP + 0.012, 1.48, 1.0, c, verts=128)
    give(ring_base, M["graphite"])
    bevel(ring_base, 0.006, 3)
    # две тёмные кнопки
    for j, y in enumerate((-0.55, -0.95)):
        b = cyl(f"btn_{j}", 0.085, TOP - 0.005, TOP + 0.06, -1.62, y, c)
        give(b, M["rubber"])
        bevel(b, 0.02)
    # винты по углам верха
    # на срезанных углах винты стоят на диагонали между канавкой и вырезом
    for j, (x, y) in enumerate(((-1.6, -1.6), (1.62, 1.62), (-1.48, 1.485), (1.3625, -1.3625))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    # светодиод на срезанном переднем углу
    mid = Vector((h - CH / 2, -h + CH / 2))
    led = box("led", CH * 0.62, 0.02, 0.035, 0, 0, 0, c)
    led.location = (mid.x + 0.01, mid.y - 0.01, Z0 + 0.12)
    led.rotation_euler = (0, 0, math.radians(45))
    give(led, M["light"])
    # терракотовый шильдик на передней грани слева
    tag = box("tag", 0.62, 0.02, 0.2, -1.25, -h - 0.004, (Z0 + Z1) / 2, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("details ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    h = W / 2
    z = TOP + 0.0005
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.24, -1.2, -1.66, z, 0, c, M["print"])
    text_obj("t_sub", "Λ-490", MONO, 0.1, 0.62, -1.66, z, 0, c, M["print"])
    text_obj("t_side", "NODE 4011 · EDGE 286", MONO, 0.1, 1.74, -1.0, z, math.radians(90), c, M["print"])
    text_obj("t_tag", "[MAPPED]", MONO, 0.085, -1.5, -h - 0.016, (Z0 + Z1) / 2 - 0.035,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_lip",), skip=("body", "base", "tray_floor", "shadow"))


STEPS = [step_scene, step_body, step_recess, step_glass, step_details, step_text, step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
