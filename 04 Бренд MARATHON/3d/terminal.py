"""Терминал «ZONE»: алюминиевый пульт с экраном, на экране — схема Нижнего Новгорода.

Картинку экрана сначала собрать обычным Python: python screen_map.py
Шаги: scene → body → cuts → screen → controls → text → light → render

Без окна, всё сразу:
    blender -b --python terminal.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut, cyl, give,  # noqa: E402
                 materials, offset_poly, prism, quad, render, ring, rrect,
                 screen_material, setup_scene, studio_light, text_obj)

SCREEN_IMG = HERE / "tex" / "screen_nn.png"

BW, BD, BR = 5.0, 3.7, 0.42      # корпус: ширина (X), глубина (Y), радиус углов
Z0, TOP = 0.12, 0.72             # низ корпуса и его верх
MW, MD, MR = 3.4, 2.05, 0.24      # модуль экрана
MX, MY = 0.3, 0.4                 # центр модуля
MTOP = TOP + 0.28
SW = 3.16                         # экран 1.82 : 1, как картинка
SH = SW / 1.82
FY = -1.22                        # линия органов управления у переднего края


def step_scene():
    setup_scene(target_z=0.5, ortho=8.0)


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
    """Ниша динамика, гнездо капсулы, прорези вентиляции и разъём."""
    body = bpy.data.objects["body"]
    clear_booleans(body)
    c = coll("CUTTERS")
    grille = prism("cut_grille", rrect(0.46, 1.8, 0.23, -2.02, 0.35), TOP - 0.05, TOP + 0.1, c)
    pocket = prism("cut_capsule", rrect(0.98, 0.4, 0.2, -0.5, FY), TOP - 0.07, TOP + 0.1, c)
    vent = box("cut_vent", 0.4, 0.05, 0.2, BW / 2, -1.25, (Z0 + TOP) / 2, c)
    arr = vent.modifiers.new("Array", "ARRAY")
    arr.count = 18
    arr.relative_offset_displace = (0, 2.4, 0)
    port = prism("cut_port", rrect(0.34, 0.11, 0.05, 1.35, 0), 0, 1, c)
    port.rotation_euler = (math.radians(90), 0, 0)
    port.location = (0, -BD / 2 + 0.3, 0.38 - 0)
    for k in (grille, pocket, vent, port):
        cut(body, k, "cut_" + k.name)
    bevel(body, 0.035)
    cs = coll("INSERTS")
    M = materials()
    g = prism("grille", rrect(0.44, 1.78, 0.22, -2.02, 0.35), TOP - 0.05, TOP - 0.025, cs)
    give(g, M["grille"])
    print("cuts ok")


def step_screen():
    """Графитовый модуль и светящийся экран со схемой города."""
    c = coll("SCREEN")
    M = materials()
    mod = prism("module", rrect(MW, MD, MR, MX, MY), TOP - 0.01, MTOP, c)
    give(mod, M["graphite"])
    bevel(mod, 0.04)
    # тонкий алюминиевый кант между корпусом и модулем
    lip = prism("module_lip", rrect(MW + 0.08, MD + 0.08, MR + 0.04, MX, MY), TOP - 0.01, TOP + 0.03, c)
    give(lip, M["alu_bead"])
    bevel(lip, 0.012, 4)
    scr = quad("screen", SW, SH, MX, MY, MTOP + 0.0015, c)
    if SCREEN_IMG.exists():
        give(scr, screen_material(SCREEN_IMG))
    else:
        print("нет картинки экрана — сначала python screen_map.py")
        give(scr, M["rubber"])
    # светодиод на передней грани модуля
    led = box("module_led", 0.55, 0.02, 0.035, MX - 1.1, MY - MD / 2 - 0.006, TOP + 0.16, c)
    give(led, M["light"])
    print("screen ok")


def step_controls():
    """Кнопка питания, качели, стеклянная капсула, винты, шильдик."""
    c = coll("CONTROLS")
    M = materials()
    # терракотовая кнопка питания со значком
    px, py = 1.8, FY
    pb = cyl("power", 0.27, TOP - 0.01, TOP + 0.11, px, py, c, verts=128)
    give(pb, M["terra"])
    bevel(pb, 0.045)
    pr = cyl("power_ring", 0.31, TOP - 0.02, TOP + 0.012, px, py, c, verts=128)
    give(pr, M["graphite"])
    bevel(pr, 0.008, 4)
    # значок питания: дуга с разрывом сверху и черта в разрыве
    n, gap = 72, math.radians(42)
    angs = [math.pi / 2 + gap + (2 * math.pi - 2 * gap) * i / n for i in range(n + 1)]
    arc = ([(px + 0.12 * math.cos(a), py + 0.12 * math.sin(a)) for a in angs]
           + [(px + 0.092 * math.cos(a), py + 0.092 * math.sin(a)) for a in reversed(angs)])
    icon = prism("power_icon", arc, TOP + 0.108, TOP + 0.1125, c)
    give(icon, M["marble"])
    bar = box("power_bar", 0.028, 0.13, 0.0045, px, py + 0.085, TOP + 0.1103, c)
    give(bar, M["marble"])
    # две качели
    for j, x in enumerate((0.3, 0.95)):
        rk = prism(f"rocker_{j}", rrect(0.5, 0.2, 0.1, x, FY), TOP - 0.01, TOP + 0.075, c)
        give(rk, M["rubber"])
        bevel(rk, 0.03, angle=40)
        tick = box(f"rocker_tick_{j}", 0.12, 0.018, 0.003, x, FY, TOP + 0.0765, c)
        give(tick, M["print_light"])
    # лаймовая стеклянная капсула с подсветкой внутри
    cap = prism("capsule", rrect(0.9, 0.32, 0.16, -0.5, FY), TOP - 0.06, TOP + 0.09, c)
    give(cap, M["glass"])
    bevel(cap, 0.05, angle=30)
    glow = prism("capsule_glow", rrect(0.7, 0.14, 0.07, -0.5, FY), TOP - 0.069, TOP - 0.063, c)
    give(glow, M["light"])
    # винты по углам, в стороне от деталей (проверяет step_check)
    for j, (x, y) in enumerate(((-2.24, -1.59), (2.24, -1.59), (-2.24, 1.59), (2.24, 1.59))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    # терракотовый шильдик на передней грани
    tag = box("tag", 0.78, 0.02, 0.2, -1.55, -BD / 2 - 0.004, (Z0 + TOP) / 2, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("controls ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    z = TOP + 0.0005
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.15, -2.05, FY - 0.24, z, 0, c, M["print"])
    text_obj("t_zone", "ZONE", MONO, 0.09, -2.25, FY + 0.33, z, 0, c, M["print"])
    text_obj("t_tag", "UPLINK [OK]", MONO, 0.075, -1.84, -BD / 2 - 0.016, (Z0 + TOP) / 2 - 0.03,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_grille", "cut_capsule"),
                           skip=("body", "base", "shadow", "screen"))


STEPS = [step_scene, step_body, step_cuts, step_screen, step_controls, step_text, step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
