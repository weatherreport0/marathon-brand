"""Счётчик «KM»: алюминиевый блок с ЖК-экраном, клавишами «+» и «−» и колёсиком сбоку.

На экране прогресс проекта из «Словаря надписей»: KM 00.0 / 42.195 и PACE --:-- /KM.
Картинку экрана сначала собрать обычным Python: python screen_lcd.py
Шаги: scene → body → cuts → lcd → keys → wheel → details → text → light → check

Без окна, всё сразу:
    blender -b --python counter.py -- out.png [сэмплы] [размер]
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import (MONO, MONT, box, bevel, check_clearance, clear_booleans, coll, cut,  # noqa: E402
                 cyl, give, lcd_material, materials, prism, quad, render, rrect, setup_scene,
                 studio_light, text_obj)

LCD_IMG = HERE / "tex" / "lcd_km.png"

BW, BD, BR = 4.2, 3.4, 0.2        # корпус: ширина (X), глубина (Y), радиус углов
Z0, TOP = 0.12, 0.92              # низ корпуса и его верх
LY = 0.82                         # центр экрана по Y
LX = -0.13                        # экран сдвинут влево: справа нужна стенка у прорези колёсика
LW = 3.3                          # ширина ниши экрана
KY = -0.78                        # центр клавиш по Y
KW, KD = 1.7, 1.3                 # клавиша
WY, WZ, WR = 0.55, 0.52, 0.30     # колёсико: положение и радиус
WX = BW / 2 - 0.1                 # центр колёсика чуть внутри корпуса
WT = 0.16                         # толщина колёсика
SLOT_X0 = WX - WR - 0.04          # прорезь начинается глубже колёсика: ему есть где крутиться
SLOT_W = WT + 0.06                # по 0,03 зазора с каждой стороны


def step_scene():
    setup_scene(target_z=0.45, ortho=7.4)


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
    """Ниши экрана и клавиш, прорезь колёсика, вентиляция."""
    body = bpy.data.objects["body"]
    clear_booleans(body)
    c = coll("CUTTERS")
    lcd = prism("cut_lcd", rrect(LW, 1.3, 0.1, LX, LY), TOP - 0.1, TOP + 0.1, c)
    keys = prism("cut_keys", rrect(3.64, 1.5, 0.16, 0, KY), TOP - 0.2, TOP + 0.1, c)
    # прорезь от глубины колёсика до наружной грани и выше верха: колесо видно сверху щелью
    sx1 = BW / 2 + 0.2
    slot = box("cut_wheel", sx1 - SLOT_X0, SLOT_W, 0.85, (SLOT_X0 + sx1) / 2, WY, WZ + 0.06, c)
    vent = box("cut_vent", 0.045, 0.4, 0.2, 0.55, -BD / 2, (Z0 + TOP) / 2 - 0.04, c)
    arr = vent.modifiers.new("Array", "ARRAY")
    arr.count = 12
    arr.relative_offset_displace = (2.4, 0, 0)
    for k in (lcd, keys, slot, vent):
        cut(body, k, "cut_" + k.name)
    bevel(body, 0.03)
    # тёмные вставки на дне ниш
    ci = coll("INSERTS")
    M = materials()
    f1 = prism("lcd_tray", rrect(LW - 0.02, 1.28, 0.09, LX, LY), TOP - 0.1, TOP - 0.075, ci)
    give(f1, M["graphite"])
    f2 = prism("keys_tray", rrect(3.62, 1.48, 0.15, 0, KY), TOP - 0.2, TOP - 0.18, ci)
    give(f2, M["graphite"])
    print("cuts ok")


def step_lcd():
    """ЖК-экран под прозрачным стеклом."""
    c = coll("LCD")
    M = materials()
    sw = LW - 0.16
    scr = quad("lcd", sw, sw / 2.96, LX, LY, TOP - 0.074, c)
    give(scr, lcd_material(LCD_IMG) if LCD_IMG.exists() else M["marble"])
    if not LCD_IMG.exists():
        print("нет картинки экрана — сначала python screen_lcd.py")
    gl = prism("lcd_glass", rrect(LW - 0.06, 1.24, 0.08, LX, LY), TOP - 0.035, TOP - 0.012, c)
    give(gl, M["clear_glass"])
    bevel(gl, 0.006, 3)
    print("lcd ok")


def step_keys():
    """Клавиши «+» (лаймовая) и «−» (графитовая) с утопленными знаками."""
    c = coll("KEYS")
    cc = coll("KEY_CUTTERS")
    M = materials()
    z0, z1 = TOP - 0.18, TOP + 0.1
    for name, x, mat_, marks in (("key_plus", -0.88, "lime_plastic", ("h", "v")),
                                 ("key_minus", 0.88, "graphite", ("h",))):
        k = prism(name, rrect(KW, KD, 0.14, x, KY), z0, z1, c)
        give(k, M[mat_])
        for m in marks:
            sx, sy = (0.56, 0.09) if m == "h" else (0.09, 0.56)
            cutter = box(f"cut_{name}_{m}", sx, sy, 0.1, x, KY, z1, cc)
            cut(k, cutter, cutter.name)
        bevel(k, 0.05, angle=40)
    print("keys ok")


def step_wheel():
    """Терракотовое колёсико в прорези на правой грани."""
    c = coll("WHEEL")
    M = materials()
    w = cyl("wheel", WR, -WT / 2, WT / 2, 0, 0, c, verts=128)
    w.rotation_euler = (math.radians(90), 0, 0)
    w.location = (WX, WY, WZ)
    give(w, M["terra"])
    bevel(w, 0.02)
    hub = cyl("wheel_hub", 0.1, -WT / 2 - 0.01, WT / 2 + 0.01, 0, 0, c, verts=64)
    hub.rotation_euler = (math.radians(90), 0, 0)
    hub.location = (WX, WY, WZ)
    give(hub, M["graphite"])
    # ось сквозь колёсико упирается в обе стенки прорези — видно, на чём оно вращается
    axle = cyl("wheel_axle", 0.035, -SLOT_W / 2 - 0.05, SLOT_W / 2 + 0.05, 0, 0, c, verts=32)
    axle.rotation_euler = (math.radians(90), 0, 0)
    axle.location = (WX, WY, WZ)
    give(axle, M["alu_bead"])
    ridge = box("wheel_ridge", 0.035, WT - 0.01, 0.03, 0, 0, 0, c)
    give(ridge, M["terra"])
    bevel(ridge, 0.006, 3)
    n = 44
    for i in range(n):
        r2 = ridge if i == 0 else ridge.copy()
        if i:
            c.objects.link(r2)
        a = 2 * math.pi * i / n
        r2.location = (WX + WR * math.cos(a), WY, WZ + WR * math.sin(a))
        r2.rotation_euler = (0, -a, 0)
    print("wheel ok")


def step_details():
    """Винты, светодиод, шильдик."""
    c = coll("DETAILS")
    M = materials()
    for j, (x, y) in enumerate(((-1.95, -1.52), (1.95, -1.52), (-1.95, 1.52), (1.95, 1.52))):
        s = cyl(f"screw_{j}", 0.055, TOP - 0.01, TOP + 0.012, x, y, c, verts=48)
        give(s, M["graphite"])
        bevel(s, 0.008, 3)
        hx = cyl(f"screw_hex_{j}", 0.022, TOP + 0.011, TOP + 0.0135, x, y, c, verts=6)
        give(hx, M["rubber"])
    led = box("led", 0.42, 0.03, 0.012, 1.42, (LY - 0.65 + KY + 0.75) / 2, TOP + 0.002, c)
    give(led, M["light"])
    tag = box("tag", 0.95, 0.02, 0.2, -1.4, -BD / 2 - 0.004, (Z0 + TOP) / 2 - 0.04, c)
    give(tag, M["terra"])
    bevel(tag, 0.006, 3)
    print("details ok")


def step_text():
    """Надписи из «Словаря надписей»."""
    c = coll("TEXT")
    M = materials()
    mid = (LY - 0.65 + KY + 0.75) / 2  # полоска между нишами
    text_obj("t_brand", "MΛRΛTHON", MONT, 0.11, -1.78, mid - 0.04, TOP + 0.0005, 0, c, M["print"])
    text_obj("t_tag", "SYS SCAN [YES]..", MONO, 0.075, -1.83, -BD / 2 - 0.016, (Z0 + TOP) / 2 - 0.07,
             (math.radians(90), 0, 0), c, M["print"])
    print("text ok")


def step_light():
    studio_light()


def step_check():
    return check_clearance(TOP, cutters=("cut_lcd", "cut_keys", "cut_wheel"),
                           skip=("body", "base", "shadow", "lcd", "lcd_tray", "keys_tray"))


STEPS = [step_scene, step_body, step_cuts, step_lcd, step_keys, step_wheel, step_details,
         step_text, step_light, step_check]

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for st in STEPS:
        st()
    if argv:
        render(argv[0], int(argv[1]) if len(argv) > 1 else None, int(argv[2]) if len(argv) > 2 else None)
