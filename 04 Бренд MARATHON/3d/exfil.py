"""«EXFIL»: чекпоинт — рамка с матовым квадратом и шевроном «>», ручка сбоку.

EXFILTRATED из «Словаря надписей» = этап сдан, чекпоинт пройден. Проект ещё в пути,
поэтому статус честный: EXFIL [PENDING..]. Шеврон указывает на выход и подсвечен лаймом
снизу. Ручка на передней грани сидит на валу, вокруг — шкала рисок.

Шаги: scene → body → blocks → dial → details → text → light → check
Без окна, всё сразу:
    blender -b --python exfil.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl,  # noqa: E402
                 give, materials, offset_poly, prism, render, rrect, setup_scene, studio_light,
                 text_obj)

BW, BR = 4.2, 0.25                # корпус: сторона, радиус углов
Z0, TOP = 0.12, 0.78              # низ корпуса и верх рамки
RIM = 0.35                        # ширина рамки
FLOOR = TOP - 0.28                # дно ниши
FY = -BW / 2                      # передняя грань
DIAL = (1.3, 0.4, 0.2)            # ручка: X, Z, радиус (шкала над ней не выходит за верх)

# Шеврон — уголок с плечами вдоль рёбер корпуса: в изометрии он читается как «>».
# Острие смотрит по диагонали (+X, +Y); квадрат стоит внутри уголка, как на референсе.
CHEVRON = [(0.6, -0.75), (0.6, 0.6), (-0.75, 0.6), (-0.75, 0.2), (0.2, 0.2), (0.2, -0.75)]
CHEV_AT = (0.2, 0.15)
K = 1.35                                              # масштаб значка в нише
SQUARE = (CHEV_AT[0] - 0.3 * K, CHEV_AT[1] - 0.3 * K, 0.62 * K)   # квадрат: центр X, Y, сторона


def chevron(dx=0.0, dy=0.0, k=K):
    return [(x * k + CHEV_AT[0] + dx, y * k + CHEV_AT[1] + dy) for x, y in CHEVRON]  # против часовой


def step_scene():
    setup_scene(target_z=0.55, ortho=7.3)


def step_body():
    """Корпус с рамкой и нишей, разъёмы на передней грани."""
    c = coll("BODY")
    M = materials()
    base = prism("base", rrect(BW + 0.12, BW + 0.12, BR + 0.06), 0.0, Z0 + 0.02, c)
    give(base, M["graphite"])
    bevel(base, 0.03)
    body = prism("body", rrect(BW, BW, BR), Z0, TOP, c)
    give(body, M["alu"])
    clear_booleans(body)
    cc = coll("CUTTERS")
    inner = BW - 2 * RIM
    pit = prism("cut_pit", rrect(inner, inner, 0.14), FLOOR, TOP + 0.1, cc)
    cut(body, pit, "cut_pit")
    for i, x in enumerate((-1.45, -1.0)):
        p = box(f"cut_port_{i}", 0.28, 0.3, 0.07, x, FY, 0.4, cc)
        cut(body, p, p.name)
    bevel(body, 0.035)
    fl = prism("pit_floor", rrect(inner - 0.02, inner - 0.02, 0.13), FLOOR, FLOOR + 0.02, c)
    give(fl, M["graphite"])
    print("body ok")


def step_blocks():
    """Квадрат и шеврон из матового стекла на графитовых подложках; под шевроном — лайм."""
    c = coll("BLOCKS")
    M = materials()
    z0 = FLOOR + 0.02
    sx, sy, s = SQUARE
    p1 = prism("square_plate", rrect(s + 0.16, s + 0.16, 0.08, sx, sy), z0, z0 + 0.08, c)
    give(p1, M["graphite"])
    bevel(p1, 0.02)
    b1 = prism("square_block", rrect(s, s, 0.06, sx, sy), z0 + 0.08, z0 + 0.55, c)
    give(b1, M["frost"])
    bevel(b1, 0.05, angle=30)
    p2 = prism("chevron_plate", offset_poly(chevron(), -0.08), z0, z0 + 0.08, c)
    give(p2, M["graphite"])
    bevel(p2, 0.02, angle=30)
    glow = prism("chevron_glow", offset_poly(chevron(), 0.06), z0 + 0.08, z0 + 0.086, c)
    give(glow, M["light"])
    b2 = prism("chevron_block", chevron(), z0 + 0.086, z0 + 0.6, c)
    give(b2, M["frost"])
    bevel(b2, 0.05, angle=30)
    # графитовый уголок на заднем левом углу рамки
    h = BW / 2
    for name, (x0, x1, y0, y1) in (("corner_a", (-h + 0.1, -0.8, h - RIM + 0.06, h - 0.08)),
                                   ("corner_b", (-h + 0.08, -h + RIM - 0.06, 0.8, h - 0.1))):
        k = box(name, x1 - x0, y1 - y0, 0.12, (x0 + x1) / 2, (y0 + y1) / 2, TOP + 0.06, c)
        give(k, M["graphite"])
        bevel(k, 0.025)
    print("blocks ok")


def step_dial():
    """Ручка на передней грани: шайба-основание, рифлёная ручка, метка, шкала дугой сверху."""
    c = coll("DIAL")
    M = materials()
    x, z, r = DIAL

    def on_front(ob):
        # цилиндр строится вдоль Z; поворот на 90° по X кладёт его осью на −Y (наружу из передней грани)
        ob.rotation_euler = (math.radians(90), 0, 0)
        ob.location = (x, 0, z)
        return ob
    collar = on_front(cyl("dial_collar", r + 0.05, -FY - 0.01, -FY + 0.02, 0, 0, c, verts=128))
    give(collar, M["graphite"])
    bevel(collar, 0.008, 3)
    knob = on_front(cyl("dial", r, -FY + 0.02, -FY + 0.22, 0, 0, c, verts=128))
    give(knob, M["terra"])
    bevel(knob, 0.03)
    ridge = box("dial_ridge", 0.025, 0.18, 0.014, 0, 0, 0, c)
    give(ridge, M["terra"])
    bevel(ridge, 0.004, 3)
    for i in range(36):
        r2 = ridge if i == 0 else ridge.copy()
        if i:
            c.objects.link(r2)
        a = 2 * math.pi * i / 36
        r2.location = (x + r * math.cos(a), FY - 0.12, z + r * math.sin(a))
        r2.rotation_euler = (0, -a, 0)
    mark = box("dial_mark", 0.02, 0.006, 0.11, x, FY - 0.223, z + r * 0.5, c)
    give(mark, M["marble"])
    for i in range(11):  # шкала дугой над ручкой, 150°
        a = math.radians(165 - i * 15)
        L = 0.08 if i % 5 == 0 else 0.045
        rr = r + 0.09 + L / 2
        t = box(f"tick_{i}", 0.014, 0.004, L, 0, 0, 0, c)
        t.location = (x + rr * math.cos(a), FY - 0.002, z + rr * math.sin(a))
        t.rotation_euler = (0, -(a - math.pi / 2), 0)
        give(t, M["print"])
    print("dial ok")


def step_details():
    """Винты, светодиоды, шильдик на правой грани."""
    c = coll("DETAILS")
    M = materials()
    e = BW / 2 - RIM / 2
    for j, (x, y) in enumerate(((-e, -e), (e, -e), (e, e))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    for i in range(3):
        d = cyl(f"led_{i}", 0.035, -0.012, 0.012, 0, 0, c, verts=32)
        d.rotation_euler = (math.radians(90), 0, 0)
        d.location = (0.45 + i * 0.16, FY - 0.006, 0.62)
        give(d, M["light"])
    tag = box("tag", 0.02, 0.9, 0.2, BW / 2 + 0.004, -0.6, (Z0 + TOP) / 2, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("details ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    z = TOP + 0.0005
    text_obj("t_exfil", "EXFIL", MONT, 0.16, -0.75, FY + 0.12, z, 0, c, M["print"])
    text_obj("t_pending", "[PENDING..]", MONO, 0.075, 0.25, FY + 0.13, z, 0, c, M["print"])
    text_obj("t_tag", "CONTRACT", MONO, 0.08, BW / 2 + 0.016, -0.98, (Z0 + TOP) / 2 - 0.03,
             (math.radians(90), 0, math.radians(90)), c, M["print"])
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.09, -1.75, FY - 0.006, 0.6, (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_pit",), skip=("body", "base", "shadow", "pit_floor"))


STEPS = [step_scene, step_body, step_blocks, step_dial, step_details, step_text, step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
