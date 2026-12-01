"""«Курьер»: телетайп с лентой между двумя валиками, на ленте — весть в Афины.

MSG→ATHENS [UNSENT] из «Словаря надписей»: весть Фидиппида = наш запрос в министерство.
Картинку бумаги сначала собрать обычным Python: python screen_paper.py
Шаги: scene → body → cuts → rollers → paper → controls → text → light → check

Без окна, всё сразу:
    blender -b --python courier.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut,  # noqa: E402
                 cyl, give, materials, paper_material, prism, quad, render, rrect,
                 setup_scene, studio_light, text_obj)

PAPER_IMG = HERE / "tex" / "paper_msg.png"

BW, BD, BR = 4.2, 4.0, 0.22       # корпус: ширина (X), глубина (Y), радиус углов
Z0, TOP = 0.12, 0.9               # низ корпуса и его верх
# ниша механизма
MX, MY, MW, MD = 0.25, 0.25, 3.0, 2.6
FLOOR = TOP - 0.5
# валики: ось вдоль X
R = 0.28                          # радиус валика
LR = 2.7                          # длина валика (по 0,15 зазора до стенок ниши)
RZ = TOP - 0.06                   # высота оси
RY = (MY - 0.78, MY + 0.78)       # передний и задний валик
PW = 2.3                          # ширина ленты
PT = 0.006                        # толщина бумаги
KX, KY = -1.5, -1.4               # ручка


def step_scene():
    setup_scene(target_z=0.55, ortho=7.6)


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
    """Ниша механизма, гнездо световой полосы, щель для квитка, вентиляция."""
    body = bpy.data.objects["body"]
    clear_booleans(body)
    c = coll("CUTTERS")
    mech = prism("cut_mech", rrect(MW, MD, 0.12, MX, MY), FLOOR, TOP + 0.1, c)
    bar = prism("cut_bar", rrect(2.3, 0.26, 0.13, 0.35, -1.45), TOP - 0.08, TOP + 0.1, c)
    slot = box("cut_slot", 1.0, 0.5, 0.08, 0.5, -BD / 2, 0.45, c)
    vent = box("cut_vent", 0.4, 0.045, 0.2, BW / 2, -1.3, (Z0 + TOP) / 2, c)
    arr = vent.modifiers.new("Array", "ARRAY")
    arr.count = 16
    arr.relative_offset_displace = (0, 2.4, 0)
    for k in (mech, bar, slot, vent):
        cut(body, k, "cut_" + k.name)
    bevel(body, 0.03)
    ci = coll("INSERTS")
    M = materials()
    f = prism("mech_tray", rrect(MW - 0.02, MD - 0.02, 0.11, MX, MY), FLOOR, FLOOR + 0.02, ci)
    give(f, M["graphite"])
    print("cuts ok")


def _along_x(obj, y, z):
    obj.rotation_euler = (0, math.radians(90), 0)
    obj.location = (MX, y, z)
    return obj


def step_rollers():
    """Два валика на осях: оси уходят в стенки ниши, по торцам — алюминиевые шайбы."""
    c = coll("ROLLERS")
    M = materials()
    wall0, wall1 = MX - MW / 2, MX + MW / 2
    for i, y in enumerate(RY):
        core = _along_x(cyl(f"roller_{i}", R, -LR / 2, LR / 2, 0, 0, c, verts=128), y, RZ)
        give(core, M["graphite"])
        bevel(core, 0.015)
        # ось насквозь, концы утоплены в стенки ниши на 0,07
        ax = cyl(f"axle_{i}", 0.05, wall0 - 0.07 - MX, wall1 + 0.07 - MX, 0, 0, c, verts=32)
        _along_x(ax, y, RZ)
        give(ax, M["alu_bead"])
        for side, sx in (("l", -1), ("r", 1)):
            cap = cyl(f"cap_{i}{side}", R + 0.01, -0.02, 0.02, 0, 0, c, verts=128)
            _along_x(cap, y, RZ)
            cap.location.x = MX + sx * (LR / 2 - 0.02)
            give(cap, M["alu_bead"])
            bevel(cap, 0.008, 3)
    print("rollers ok")


def step_paper():
    """Лента: намотана на валики и натянута между ними, сверху — печать."""
    c = coll("PAPER")
    M = materials()
    for i, y in enumerate(RY):
        wrap = _along_x(cyl(f"wrap_{i}", R + PT, -PW / 2, PW / 2, 0, 0, c, verts=128), y, RZ)
        give(wrap, M["paper"])
    span = RY[1] - RY[0]
    sheet = quad("paper_sheet", PW, span, MX, MY, RZ + R + PT, c)
    give(sheet, paper_material(PAPER_IMG) if PAPER_IMG.exists() else M["paper"])
    if not PAPER_IMG.exists():
        print("нет картинки бумаги — сначала python screen_paper.py")
    # квиток из щели спереди, чуть провисает
    t = box("ticket", 0.9, 0.55, 0.008, 0, 0, 0, c)
    t.location = (0.5, -BD / 2 - 0.12, 0.44)
    t.rotation_euler = (math.radians(5), 0, 0)
    give(t, M["paper"])
    txt = text_obj("t_ticket", "[UNSENT]", MONO, 0.085, -0.3, -0.2, 0.0045, 0, c, M["terra"], extrude=0.001)
    txt.parent = t
    print("paper ok")


def step_controls():
    """Ручка, световая полоса, кнопки, винты, шильдик."""
    c = coll("CONTROLS")
    M = materials()
    k = cyl("knob", 0.26, TOP, TOP + 0.2, KX, KY, c, verts=128)
    give(k, M["terra"])
    bevel(k, 0.025)
    ridge = box("knob_ridge", 0.03, 0.016, 0.17, 0, 0, 0, c)
    give(ridge, M["terra"])
    bevel(ridge, 0.005, 3)
    for i in range(40):
        r2 = ridge if i == 0 else ridge.copy()
        if i:
            c.objects.link(r2)
        a = 2 * math.pi * i / 40
        r2.location = (KX + 0.26 * math.cos(a), KY + 0.26 * math.sin(a), TOP + 0.1)
        r2.rotation_euler = (0, 0, a)
    mark = box("knob_mark", 0.14, 0.024, 0.006, KX + 0.08, KY, TOP + 0.2, c)
    give(mark, M["marble"])
    ring_ = cyl("knob_ring", 0.31, TOP - 0.01, TOP + 0.012, KX, KY, c, verts=128)
    give(ring_, M["graphite"])
    bevel(ring_, 0.006, 3)
    # световая полоса: стекло, внутри горит только начало — забег ещё не начат
    bar = prism("bar_glass", rrect(2.24, 0.2, 0.1, 0.35, -1.45), TOP - 0.075, TOP + 0.03, c)
    give(bar, M["frost"])
    bevel(bar, 0.03, angle=30)
    glow = prism("bar_glow", rrect(0.3, 0.1, 0.05, 0.35 - 1.12 + 0.22, -1.45), TOP - 0.079, TOP - 0.074, c)
    give(glow, M["light"])
    for j, y in enumerate((0.35, 0.8)):
        b = cyl(f"btn_{j}", 0.085, TOP - 0.005, TOP + 0.06, -1.68, y, c)
        give(b, M["rubber"])
        bevel(b, 0.02)
    led = cyl("led", 0.045, TOP - 0.005, TOP + 0.01, -1.68, 1.25, c, verts=32)
    give(led, M["light"])
    for j, (x, y) in enumerate(((-1.9, -1.8), (1.9, -1.8), (-1.9, 1.8), (1.9, 1.8))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    tag = box("tag", 0.78, 0.02, 0.2, -1.45, -BD / 2 - 0.004, (Z0 + TOP) / 2 + 0.05, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("controls ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.12, -0.78, -1.86, TOP + 0.0005, 0, c, M["print"])
    text_obj("t_tag", "COURIER", MONO, 0.085, -1.73, -BD / 2 - 0.016, (Z0 + TOP) / 2 + 0.02,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_mech", "cut_bar"),
                           skip=("body", "base", "shadow", "mech_tray"))


STEPS = [step_scene, step_body, step_cuts, step_rollers, step_paper, step_controls,
         step_text, step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
