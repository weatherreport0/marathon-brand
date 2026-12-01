"""«UPLINK»: рация связи с командой — телескопическая антенна на шарнире.

UPLINK [OK] из «Словаря надписей»: связь с командой есть, чат работает.
Антенна откинута назад и вращается на пальце между двумя щёками; мачта —
три колена с муфтами. Ползунок канала ходит по прорези на ножке.

Шаги: scene → body → cuts → antenna → controls → text → light → check
Без окна, всё сразу:
    blender -b --python uplink.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl,  # noqa: E402
                 give, link, materials, prism, render, rrect, setup_scene, sphere,
                 studio_light, text_obj)

BW, BD, BR = 4.0, 3.0, 0.3        # корпус: ширина (X), глубина (Y), радиус углов
Z0, TOP = 0.12, 1.0               # низ корпуса и его верх
SPK = (-0.95, -0.05, 0.75)        # динамик: центр и радиус
HX, HY = 1.35, 0.85               # шарнир антенны
PIVOT_Z = TOP + 0.26
TILT = math.radians(-24)          # антенна откинута назад (к +Y)
BARS = (0.32, -0.9)               # шкала сигнала: левый край и Y
SLOT = (-0.7, -1.12, 1.7)         # прорезь ползунка: центр X, Y и длина
SLIDER_X = -1.05                  # где стоит бегунок


def step_scene():
    setup_scene(target_z=1.25, ortho=7.7)


def step_body():
    """Корпус из алюминия на тёмной подставке."""
    c = coll("BODY")
    M = materials()
    base = prism("base", rrect(BW + 0.12, BD + 0.12, BR + 0.06), 0.0, Z0 + 0.02, c)
    give(base, M["graphite"])
    bevel(base, 0.03)
    body = prism("body", rrect(BW, BD, BR), Z0, TOP, c)
    give(body, M["alu"])
    bevel(body, 0.05)
    print("body ok")


def step_cuts():
    """Ниша динамика, гнездо шкалы, прорезь ползунка, вентиляция."""
    body = bpy.data.objects["body"]
    clear_booleans(body)
    c = coll("CUTTERS")
    x, y, r = SPK
    spk = cyl("cut_speaker", r, TOP - 0.06, TOP + 0.1, x, y, c, verts=128)
    bars = prism("cut_bars", rrect(1.2, 0.34, 0.08, BARS[0] + 0.55, BARS[1]), TOP - 0.05, TOP + 0.1, c)
    sx, sy, sl = SLOT
    slot = prism("cut_slot", rrect(sl, 0.1, 0.05, sx, sy), TOP - 0.25, TOP + 0.1, c)
    vent = box("cut_vent", 0.4, 0.045, 0.22, BW / 2, -1.05, (Z0 + TOP) / 2, c)
    arr = vent.modifiers.new("Array", "ARRAY")
    arr.count = 14
    arr.relative_offset_displace = (0, 2.4, 0)
    for k in (spk, bars, slot, vent):
        cut(body, k, "cut_" + k.name)
    bevel(body, 0.03)
    ci = coll("INSERTS")
    M = materials()
    g = cyl("grille", r - 0.02, TOP - 0.06, TOP - 0.035, x, y, ci, verts=128)
    give(g, M["grille"])
    dome = cyl("speaker_cap", 0.16, TOP - 0.035, TOP - 0.005, x, y, ci, verts=96)
    give(dome, M["alu_bead"])
    bevel(dome, 0.025)
    rim = cyl("speaker_rim", r + 0.06, TOP - 0.004, TOP + 0.008, x, y, ci, verts=128)
    give(rim, M["alu_bead"])
    hole = cyl("cut_rim_hole", r, TOP - 0.1, TOP + 0.1, x, y, coll("RIM_CUTTER"), verts=128)
    cut(rim, hole, "cut_rim_hole")
    bevel(rim, 0.004, 3)
    print("cuts ok")


def step_antenna():
    """Шарнир (две щёки и палец) и телескопическая мачта из трёх колен."""
    c = coll("ANTENNA")
    M = materials()
    for side in (-1, 1):
        ch = box(f"cheek_{side}", 0.08, 0.36, 0.42, HX + side * 0.13, HY, TOP + 0.2, c)
        give(ch, M["graphite"])
        bevel(ch, 0.025)
    plate = prism("hinge_plate", rrect(0.5, 0.56, 0.08, HX, HY), TOP - 0.01, TOP + 0.03, c)
    give(plate, M["graphite"])
    bevel(plate, 0.01, 3)
    pin = cyl("hinge_pin", 0.045, -0.24, 0.24, 0, 0, c, verts=48)
    pin.rotation_euler = (0, math.radians(90), 0)
    pin.location = (HX, HY, PIVOT_Z)
    give(pin, M["alu_bead"])
    # всё, что вращается, — дети опоры в точке пальца
    piv = link(bpy.data.objects.new("mast_pivot", None), c)
    piv.location = (HX, HY, PIVOT_Z)
    piv.rotation_euler = (TILT, 0, 0)
    parts = []
    foot = box("mast_foot", 0.16, 0.2, 0.32, 0, 0, 0.06, c)
    give(foot, M["graphite"])
    bevel(foot, 0.03)
    parts.append(foot)
    segs = [(0.07, 0.18, 1.0), (0.055, 0.93, 1.66), (0.04, 1.59, 2.2)]
    for i, (r, z0, z1) in enumerate(segs):
        s = cyl(f"mast_{i}", r, z0, z1, 0, 0, c, verts=64)
        give(s, M["alu"])
        bevel(s, 0.008, 3)
        parts.append(s)
        if i < len(segs) - 1:
            f = cyl(f"ferrule_{i}", r + 0.018, z1 - 0.07, z1, 0, 0, c, verts=64)
            give(f, M["graphite"])
            bevel(f, 0.006, 3)
            parts.append(f)
    tip = sphere("mast_tip", 0.09, 0, 0, segs[-1][2] + 0.06, c)
    give(tip, M["terra"])
    parts.append(tip)
    for p in parts:
        p.parent = piv
    print("antenna ok")


def step_controls():
    """Шкала сигнала, ползунок канала, винты, шильдик."""
    c = coll("CONTROLS")
    M = materials()
    # шкала: пять столбиков растущей высоты, горят четыре
    x0, y = BARS
    for i in range(5):
        h = 0.06 + i * 0.07
        b = prism(f"bar_{i}", rrect(0.14, 0.24, 0.04, x0 + 0.15 + i * 0.22, y), TOP - 0.05, TOP + h, c)
        give(b, M["glass"] if i < 4 else M["frost"])
        bevel(b, 0.02, angle=30)
    for i in range(4):  # подсветка только под горящими столбиками
        g = prism(f"bar_glow_{i}", rrect(0.07, 0.14, 0.03, x0 + 0.15 + i * 0.22, y), TOP - 0.05, TOP - 0.046, c)
        give(g, M["light"])
    # ползунок: бегунок сверху, ножка уходит в прорезь
    sx, sy, sl = SLOT
    stem = box("slider_stem", 0.05, 0.07, 0.3, SLIDER_X, sy, TOP - 0.08, c)
    give(stem, M["graphite"])
    knob = box("slider_knob", 0.26, 0.34, 0.12, SLIDER_X, sy, TOP + 0.08, c)
    give(knob, M["terra"])
    bevel(knob, 0.035)
    grip = box("slider_grip", 0.2, 0.02, 0.004, SLIDER_X, sy, TOP + 0.141, c)
    give(grip, M["marble"])
    # риски канала вдоль прорези
    for i in range(9):
        L = 0.1 if i % 2 == 0 else 0.06
        t = box(f"tick_{i}", 0.014, L, 0.003, sx - sl / 2 + 0.1 + i * (sl - 0.2) / 8, sy - 0.12 - L / 2,
                TOP + 0.0015, c)
        give(t, M["print"])
    for j, (x, yy) in enumerate(((-1.8, -1.3), (1.8, -1.3), (-1.8, 1.3), (1.8, 1.3))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, yy, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, yy, c, verts=6)
        give(hx, M["rubber"])
    tag = box("tag", 0.62, 0.02, 0.2, 1.2, -BD / 2 - 0.004, (Z0 + TOP) / 2 + 0.05, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("controls ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    z = TOP + 0.0005
    text_obj("t_uplink", "UPLINK [OK]", MONO, 0.1, BARS[0] + 0.05, BARS[1] - 0.4, z, 0, c, M["print"])
    text_obj("t_ch", "CH", MONO, 0.08, SLOT[0] - SLOT[2] / 2 - 0.2, SLOT[1] - 0.03, z, 0, c, M["print"])
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.15, -1.5, 1.12, z, 0, c, M["print"])
    text_obj("t_tag", "CREW", MONO, 0.085, 1.0, -BD / 2 - 0.016, (Z0 + TOP) / 2 + 0.02,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_speaker", "cut_bars", "cut_slot"),
                           skip=("body", "base", "shadow", "grille"))


STEPS = [step_scene, step_body, step_cuts, step_antenna, step_controls, step_text,
         step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
