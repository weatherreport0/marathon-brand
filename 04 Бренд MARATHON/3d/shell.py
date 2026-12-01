"""«SHELL»: док ролей команды — четыре картриджа в прорезях.

SHELL из «Словаря надписей» = роль в команде: COURIER (запросы в министерство),
CARTOGRAPHER (карты и графики), ENGINEER (модель и ИИ-агенты), ANALYST (данные и проверка).
Каждый картридж стоит в своей прорези с зазором; перед прорезью — кнопка выброса
и светодиод «загружен».

Шаги: scene → body → slots → cartridges → controls → text → light → check
Без окна, всё сразу:
    blender -b --python shell.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl,  # noqa: E402
                 give, materials, prism, render, rrect, setup_scene, studio_light, text_obj)

BW, BD, BR = 4.4, 3.0, 0.3        # корпус: ширина (X), глубина (Y), радиус углов
Z0, TOP = 0.12, 0.75              # низ корпуса и его верх
CT, CW = 0.2, 1.6                 # картридж: толщина (X) и ширина (Y)
DEPTH, RISE = 0.4, 1.05           # насколько картридж утоплен и насколько торчит
GAP = 0.03                        # зазор в прорези с каждой стороны
CY = 0.25                         # центр прорезей по Y
XS = [-1.6 + i * 0.62 for i in range(4)]
BTN_Y, LED_Y = -0.9, -1.18

# роль, материал корпуса картриджа
ROLES = [
    ("COURIER", "terra"),
    ("CARTOGRAPHER", "glass"),
    ("ENGINEER", "graphite"),
    ("ANALYST", "alu"),
]


def step_scene():
    setup_scene(target_z=0.95, ortho=7.9)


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


def step_slots():
    """Четыре прорези под картриджи и вентиляция."""
    body = bpy.data.objects["body"]
    clear_booleans(body)
    c = coll("CUTTERS")
    for i, x in enumerate(XS):
        s = prism(f"cut_slot_{i}", rrect(CT + 2 * GAP, CW + 2 * GAP, 0.04, x, CY), TOP - DEPTH - 0.02, TOP + 0.1, c)
        cut(body, s, s.name)
    vent = box("cut_vent", 0.4, 0.045, 0.2, BW / 2, -1.0, (Z0 + TOP) / 2, c)
    arr = vent.modifiers.new("Array", "ARRAY")
    arr.count = 14
    arr.relative_offset_displace = (0, 2.4, 0)
    cut(body, vent, "cut_vent")
    bevel(body, 0.03)
    print("slots ok")


def step_cartridges():
    """Картриджи ролей: корпус со скруглёнными рёбрами, наклейка, рифление сверху."""
    c = coll("CARTRIDGES")
    M = materials()
    z0, z1 = TOP - DEPTH, TOP + RISE
    for i, ((role, mat_), x) in enumerate(zip(ROLES, XS)):
        k = box(f"cart_{i}", CT, CW, z1 - z0, x, CY, (z0 + z1) / 2, c)
        give(k, M[mat_])
        bevel(k, 0.07, angle=40)
        # наклейка на грани, которая смотрит в камеру (+X), в верхней части
        lab = box(f"label_{i}", 0.004, CW - 0.3, 0.26, x + CT / 2 + 0.002, CY, z1 - 0.24, c)
        give(lab, M["marble"])
        # рифление под пальцы на верхнем торце
        for g in range(5):
            gy = CY - 0.24 + g * 0.12
            rib = box(f"rib_{i}{g}", CT - 0.06, 0.03, 0.012, x, gy, z1 + 0.004, c)
            give(rib, M["graphite"] if mat_ != "graphite" else M["alu_bead"])
            bevel(rib, 0.005, 3)
    print("cartridges ok")


def step_controls():
    """Кнопки выброса, светодиоды «загружен», винты, шильдик."""
    c = coll("CONTROLS")
    M = materials()
    for i, x in enumerate(XS):
        b = prism(f"eject_{i}", rrect(0.3, 0.16, 0.08, x, BTN_Y), TOP - 0.01, TOP + 0.06, c)
        give(b, M["rubber"])
        bevel(b, 0.025, angle=40)
        d = cyl(f"led_{i}", 0.04, TOP - 0.005, TOP + 0.01, x, LED_Y, c, verts=32)
        give(d, M["light"])
    for j, (x, y) in enumerate(((-2.0, -1.3), (2.0, -1.3), (-2.0, 1.3), (2.0, 1.3))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    tag = box("tag", 0.78, 0.02, 0.18, 1.35, -BD / 2 - 0.004, (Z0 + TOP) / 2 + 0.03, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("controls ok")


def step_text():
    """Роли на наклейках и надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    z1 = TOP + RISE
    for i, ((role, mat_), x) in enumerate(zip(ROLES, XS)):
        size = 0.1 if len(role) > 8 else 0.12
        text_obj(f"t_role_{i}", role, MONO, size, x + CT / 2 + 0.0045, CY - (CW - 0.3) / 2 + 0.06,
                 z1 - 0.28, (math.radians(90), 0, math.radians(90)), c, M["print"])
    z = TOP + 0.0005
    text_obj("t_shell", "SHELL", MONT, 0.34, 0.75, 0.35, z, 0, c, M["print"])
    text_obj("t_retained", "[RETAINED]", MONO, 0.1, 0.77, 0.12, z, 0, c, M["print"])
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.13, 0.75, -0.95, z, 0, c, M["print"])
    text_obj("t_tag", "CREW", MONO, 0.085, 1.15, -BD / 2 - 0.016, (Z0 + TOP) / 2, (math.radians(90), 0, 0),
             c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=tuple(f"cut_slot_{i}" for i in range(4)),
                           skip=("body", "base", "shadow"))


STEPS = [step_scene, step_body, step_slots, step_cartridges, step_controls, step_text,
         step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
