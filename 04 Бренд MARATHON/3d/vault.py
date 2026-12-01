"""«VAULT»: общая папка с данными — стопка пластин-«папок» на штифтах.

VAULT из «Словаря надписей» = общая папка с данными. Каждый слой — источник данных
проекта, у слоя свой язычок с названием: SRTM (рельеф), OSM (карта), NASA (ночные огни),
MINTRANS (данные министерства — пока ждём, отсюда [PENDING..] на верхнем слое).
Штифты проходят сквозь отверстия в пластинах, между слоями — втулки.

Шаги: scene → base → plates → pins → details → text → light → check
Без окна, всё сразу:
    blender -b --python vault.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, coll, cut, cyl, give,  # noqa: E402
                 materials, prism, render, rrect, setup_scene, studio_light, text_obj)

BW, BR = 4.0, 0.3                 # основание: сторона и радиус углов
Z0, TOP = 0.12, 0.57              # низ основания и его верх
PS, PR = 3.2, 0.3                 # пластина: сторона и радиус углов
PT, GAP = 0.12, 0.3               # толщина пластины и зазор между пластинами
PIN = 1.3                         # штифты в точках (±PIN, ±PIN)
PIN_R, HOLE_R = 0.055, 0.075      # штифт и отверстие под него (зазор 0,02)
TAB_W, TAB_D = 0.66, 0.26         # язычок-разделитель

# снизу вверх: материал пластины, подпись язычка, положение язычка по X, светлая ли печать
LAYERS = [
    ("graphite", "SRTM", -1.08, True),
    ("frost", "OSM", -0.36, False),
    ("alu", "NASA", 0.36, False),
    ("glass", "MINTRANS", 1.08, False),
]


def plate_z(i):
    z0 = TOP + 0.22 + i * (PT + GAP)
    return z0, z0 + PT


def step_scene():
    setup_scene(target_z=1.0, ortho=7.9)


def step_base():
    """Алюминиевое основание на тёмной подставке."""
    c = coll("BASE")
    M = materials()
    plinth = prism("plinth", rrect(BW + 0.12, BW + 0.12, BR + 0.06), 0.0, Z0 + 0.02, c)
    give(plinth, M["graphite"])
    bevel(plinth, 0.03)
    base = prism("base", rrect(BW, BW, BR), Z0, TOP, c)
    give(base, M["alu"])
    bevel(base, 0.05)
    print("base ok")


def step_plates():
    """Четыре пластины с язычками; в каждой четыре отверстия под штифты."""
    c = coll("PLATES")
    cc = coll("HOLE_CUTTERS")
    M = materials()
    for i, (mat_, label, tx, light) in enumerate(LAYERS):
        z0, z1 = plate_z(i)
        p = prism(f"plate_{i}", rrect(PS, PS, PR), z0, z1, c)
        give(p, M[mat_])
        # язычок спереди (−Y), как у разделителя в папке
        tab = prism(f"tab_{i}", rrect(TAB_W, TAB_D + 0.2, 0.08, tx, -PS / 2 - TAB_D / 2 + 0.1), z0, z1, c)
        give(tab, M[mat_])
        bevel(tab, 0.02, angle=30)
        for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            h = cyl(f"cut_hole_{i}{k}", HOLE_R, z0 - 0.05, z1 + 0.05, sx * PIN, sy * PIN, cc, verts=48)
            cut(p, h, h.name)
        bevel(p, 0.025, angle=30)
    print("plates ok")


def step_pins():
    """Штифты сквозь все пластины, втулки между слоями, терракотовые колпачки."""
    c = coll("PINS")
    M = materials()
    top_z = plate_z(len(LAYERS) - 1)[1]
    for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        x, y = sx * PIN, sy * PIN
        pin = cyl(f"pin_{k}", PIN_R, TOP - 0.1, top_z + 0.06, x, y, c, verts=48)
        give(pin, M["alu_bead"])
        # втулки: от основания до первой пластины и между пластинами
        z = TOP
        for i in range(len(LAYERS)):
            z0, z1 = plate_z(i)
            sl = cyl(f"sleeve_{k}{i}", 0.12, z, z0, x, y, c, verts=64)
            give(sl, M["graphite"])
            bevel(sl, 0.01, 3)
            z = z1
        cap = cyl(f"cap_{k}", 0.12, top_z, top_z + 0.08, x, y, c, verts=64)
        give(cap, M["terra"])
        bevel(cap, 0.025)
    print("pins ok")


def step_details():
    """Винты, ряд светодиодов, шильдик."""
    c = coll("DETAILS")
    M = materials()
    for j, (x, y) in enumerate(((-1.8, -1.8), (1.8, -1.8), (-1.8, 1.8), (1.8, 1.8))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    # светодиоды на передней грани: по одному на слой, горят три из четырёх —
    # данных министерства ещё нет
    for i in range(len(LAYERS)):
        lit = LAYERS[i][1] != "MINTRANS"
        d = cyl(f"led_{i}", 0.045, -0.012, 0.012, 0, 0, c, verts=32)
        d.rotation_euler = (math.radians(90), 0, 0)
        d.location = (0.5 + i * 0.22, -BW / 2 - 0.006, (Z0 + TOP) / 2)
        give(d, M["light"] if lit else M["rubber"])
    tag = box("tag", 0.78, 0.02, 0.18, -1.3, -BW / 2 - 0.004, (Z0 + TOP) / 2, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("details ok")


def step_text():
    """Подписи слоёв и надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    for i, (mat_, label, tx, light) in enumerate(LAYERS):
        z1 = plate_z(i)[1]
        text_obj(f"t_tab_{i}", label, MONO, 0.085, tx - TAB_W / 2 + 0.08, -PS / 2 - TAB_D + 0.07,
                 z1 + 0.0005, 0, c, M["print_light" if light else "print"])
    top_z = plate_z(len(LAYERS) - 1)[1]
    text_obj("t_vault", "VAULT", MONT, 0.42, -1.0, -0.2, top_z + 0.0005, 0, c, M["print"])
    text_obj("t_pending", "[PENDING..]", MONO, 0.1, -1.0, -0.45, top_z + 0.0005, 0, c, M["print"])
    text_obj("t_tag", "MΛRΛTHON", MONT, 0.085, -1.62, -BW / 2 - 0.016, (Z0 + TOP) / 2 - 0.03,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, skip=("base", "plinth", "shadow"))


STEPS = [step_scene, step_base, step_plates, step_pins, step_details, step_text, step_light,
         step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
