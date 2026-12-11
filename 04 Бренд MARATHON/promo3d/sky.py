"""Сцены S5–S6: герой на остановке поднимает голову — снизу, из «муравейника», видно круг великанов (команда),
которые стоят вокруг города-макета и смотрят вниз сквозь горизонтальное стекло-панель.

Запуск (локация + сцены, сохраняет out/sky.blend; все рендеры — через kit.gpu_slot):
    blender-launcher.exe -b --python sky.py -- --frames 365,400,440,485       # пробные кадры в out/check/sky2
    blender-launcher.exe -b --python sky.py -- --draft --sheet                # черновик 365–485 и раскадровка

Планы (склейки на долях такта, team.CUT_SIDE / team.CUT_BELOW):
 1) 365–425: снизу на лицо героя → камера запрокидывается в зенит и поднимается: над стеклом круг великанов,
    головы сходятся к центру, тела расходятся к краям; ближний и самый крупный — пользователь (снизу кадра);
 2) 426–440: сбоку-сверху — стекло лежит над городом, вокруг стоят великаны;
 3) 441–485: снова снизу (объектив 13 мм + «рыбий глаз» Lens Distortion в композиторе): ладонь «стоп» на
    стекле, кнопка девочки с косами и волна по стеклу (464), наезд вверх под кулак (478–485). Тряски нет.
Город — сама локация, обрезанная круглой плитой-макетом; великаны, кисть, стекло — team.py.
"""
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # noqa: E402
import timing as T  # noqa: E402
import location  # noqa: E402
import people  # noqa: E402
import actors  # noqa: E402
import team  # noqa: E402

P = actors.P
CHECK = kit.OUT / "check" / "sky2"
DRAFT = kit.OUT / "draft"

A, A_END = T.frames("S5")          # 365–425
B, B_END = T.frames("S6")          # 426–485
ENTER = T.frame(T.ENTER)           # 486

# ───────────────────────── расстановка ─────────────────────────
HERO_SPOT = Vector(location.ANCHORS["hero_spot"])
HERO_YAW = math.radians(70)        # лицом вдоль набережной на восток, откуда идут автобусы, чуть к дороге
FACE_Z = 1.63

HEAD_UP = (A + 2, A + 21)          # герой поднимает голову

# город-макет: скруглённый прямоугольник (оси локации), углы R
CITY_RAD = 540.0                   # город-макет — круг у team.CENTER, обрезан с севера по CITY_NORTH
CITY_NORTH = 64.0
SLAB_Z = -26.0                     # низ плиты
WATER_Y = -5.0                     # от этой линии к северу — вода

# толпа у остановки: вариант CROWD, x, y, поворот (0 — лицом к дороге), движение, сдвиг фазы
CROWD_SPOTS = [
    (1, -4.25, -1.05, 60, "idle", 40),
    (5, -4.95, -1.85, 75, "texting_standing", 120),
    (10, -5.75, -0.95, 35, "old_man_idle", 60),
    (7, -4.55, -0.15, 20, "idle", 150),
    (13, -6.9, -1.6, 80, "look_around", 20),
    (3, -1.75, 0.05, 10, "old_man_idle", 130),
    (8, -1.25, -0.85, -15, "texting_standing", 300),
    (11, 0.1, -0.55, 25, "idle", 90),
    (15, 1.3, -1.0, 40, "look_around", 70),
    (4, 2.4, -0.4, -10, "idle", 10),
    (16, -7.9, -0.7, 50, "texting_standing", 220),
    (6, -9.3, -1.3, 70, "idle", 170),
    (12, 3.6, -1.2, 30, "texting_standing", 260),
]


def _ss(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def _span(f, a, b):
    return (f - a) / float(b - a)


# ───────────────────────── герой и толпа у остановки ─────────────────────────

def _face():
    return HERO_SPOT + Vector((0, 0, FACE_Z))


def _hero_dir():
    return Vector((math.sin(HERO_YAW), -math.cos(HERO_YAW), 0.0))


def look_up(arm, f0, f1, angles, name="взгляд вверх"):
    """Поворот головы вверх поверх любых действий (NLA COMBINE). angles — {кость: градусы вверх}."""
    return team.pose_layer(arm, [(f0, {b: 0.0 for b in angles}), (f1, {b: -d for b, d in angles.items()})], name)


def build_hero(c, hero=None):
    """Герой у остановки: конец жеста досады (голова опущена), затем поднимает голову в небо."""
    if hero is None:
        arm, mesh = actors.make_actor(people.HERO, "Герой", c)
        arm.location = HERO_SPOT
        arm.rotation_euler = (0, 0, HERO_YAW)
        actors.play(arm, "disappointed", A - 64, loop=False)
        actors.play(arm, "idle", A + 34, blend=14)
    else:
        arm, mesh = hero
    look_up(arm, HEAD_UP[0], HEAD_UP[1], {"Spine2": 7, "Neck": 18, "Head": 30})
    ld = bpy.data.lights.new("Лицо героя отсвет", "AREA")
    ld.shape, ld.size, ld.energy, ld.color = "DISK", 0.7, 9.0, (1.0, 0.86, 0.72)
    ld.use_shadow = False
    o = bpy.data.objects.new(ld.name, ld)
    c.objects.link(o)
    o.location = HERO_SPOT + _hero_dir() * 0.9 + Vector((0.25, 0.3, 0.75))
    o.rotation_euler = (_face() - o.location).to_track_quat("-Z", "Y").to_euler()
    people.set_expression(mesh, 1, frame=A - 1)
    people.set_expression(mesh, 0, frame=A + 16)
    return arm, mesh


def build_crowd(c):
    out = []
    for i, (v, x, y, yaw, act, phase) in enumerate(CROWD_SPOTS):
        arm, mesh = actors.make_actor(people.CROWD[v], f"Толпа S5 {i + 1:02d}", c)
        arm.location = (x, y, 0.0)
        arm.rotation_euler = (0, 0, math.radians(yaw))
        actors.play(arm, act, A - phase, loop=True, end=ENTER + 4)
        out.append(arm)
    look_up(out[0], A + 22, A + 40, {"Neck": 10, "Head": 16}, "взгляд вверх 2")
    return out


def bus_x(f):
    """Переполненный ПАЗ медленно отходит от остановки на запад (корень автобуса)."""
    return -16.0 - 3.0 * (f - A) / 24.0


def build_bus(log=print):
    import bus
    root = bus.build("ПАЗ S5", crowded=True, route="45")
    A_ = location.ANCHORS
    y, z = A_["bus_side_y"] - bus.HW, A_["road_z"]
    for f in range(A - 2, ENTER + 3):
        root.location = (bus_x(f), y, z)
        root.rotation_euler = (0, 0, math.pi)
        root.keyframe_insert("location", frame=f)
    bus.lights(root, on=True, stop=False)
    log(f"ПАЗ: x {bus_x(A):.1f} → {bus_x(B_END):.1f}")
    return root


# ───────────────────────── материалы ─────────────────────────

def _mat(name, color, rough=0.5, metal=0.0, emit=None, strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    return m


# ───────────────────────── город-макет ─────────────────────────

def _circle(r, n=128):
    c = team.CENTER
    return [(c.x + r * math.cos(2 * math.pi * i / n), c.y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _in_city(s, pad=8.0):
    return (Vector((s.x, s.y)) - team.CENTER.xy).length < CITY_RAD - pad and s.y < -31.0


def _rrect(x0, x1, y0, y1, r, n=10):
    """Контур скруглённого прямоугольника против часовой."""
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _clip_y(poly, y, keep_below):
    """Отсечение многоугольника полуплоскостью y<Y (keep_below) или y≥Y."""
    out = []
    ins = (lambda p: p[1] < y) if keep_below else (lambda p: p[1] >= y)
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        if ins(p):
            out.append(p)
        if ins(p) != ins(q):
            t = (y - p[1]) / (q[1] - p[1])
            out.append((p[0] + t * (q[0] - p[0]), y))
    return out


def build_city_panel(c, log=print):
    """Плита-макет под локацией: скрывает бесконечные плоскости локации, даёт край макета и улицы-огни."""
    hidden = []
    names = ["Волга", "Дальний берег", "Асфальт города"] + [o.name for o in bpy.data.objects if o.name.startswith("Теплоход")]
    for name in names:
        o = bpy.data.objects.get(name)
        if o:
            o.hide_render = True
            o.hide_viewport = True
            hidden.append(o)
    water_m = bpy.data.objects["Волга"].active_material if bpy.data.objects.get("Волга") else _mat("вода", (0.01, 0.015, 0.03))
    asph = bpy.data.objects.get("Асфальт города")
    asph_m = asph.active_material if asph else _mat("асфальт", (0.05, 0.05, 0.055), rough=0.7)
    poly = _clip_y(_circle(CITY_RAD), CITY_NORTH, True)
    land = _clip_y(poly, WATER_Y, True)
    water = _clip_y(poly, WATER_Y, False)
    side_m = _mat("Макет борт", (0.02, 0.025, 0.035), rough=0.25, metal=0.4)
    m = location.Mesh()
    m.prism(land, SLAB_Z, -0.24)
    o_land = m.obj("Макет суша", asph_m, c)
    m = location.Mesh()
    m.prism(water, SLAB_Z, location.WATER_Z - 0.03)
    o_water = m.obj("Макет вода", water_m, c)
    # борт: внешняя стенка чуть шире и ниже — тёмное стекло с тонкими светящимися кромками
    m = location.Mesh()
    k = 1.0
    out = _clip_y(_circle(CITY_RAD + k), CITY_NORTH + k, True)
    m.prism(out, SLAB_Z - 1.5, SLAB_Z + 0.5, top=True, bottom=True)
    o_side = m.obj("Макет низ", side_m, c)
    edge_m = _mat("Макет кромка", (0.9, 0.95, 1.0), emit=(0.85, 0.92, 1.0), strength=5.0)
    m = location.Mesh()
    for (ax, ay), (bx, by) in zip(out, out[1:] + out[:1]):
        top = -0.2 if (ay + by) / 2 < WATER_Y else location.WATER_Z + 0.05
        m.tube((ax, ay, top), (bx, by, top), 0.5, 0.5, n=5, caps=False)
        m.tube((ax, ay, SLAB_Z - 1.0), (bx, by, SLAB_Z - 1.0), 0.35, 0.35, n=5, caps=False)
    o_edge = m.obj("Макет кромка", edge_m, c)
    # стенки плиты от кромки вниз
    m = location.Mesh()
    for (ax, ay), (bx, by) in zip(out, out[1:] + out[:1]):
        top = -0.2 if (ay + by) / 2 < WATER_Y else location.WATER_Z + 0.05
        m.quad((ax, ay, SLAB_Z), (bx, by, SLAB_Z), (bx, by, top), (ax, ay, top))
    wall_m = _mat("Макет стенка", (0.03, 0.04, 0.06), rough=0.15, metal=0.2, emit=(0.25, 0.4, 0.8), strength=0.08)
    o_wall = m.obj("Макет стенка", wall_m, c)
    # улицы-огни: оси улиц из OSM южнее набережной
    site = location.SITE
    m = location.Mesh()
    rnd = random.Random(3)
    for r in site["roads"]:
        if r["kind"] == "pedestrian":
            continue
        w = {"secondary": 2.2, "residential": 1.3, "unclassified": 1.3, "service": 0.7}.get(r["kind"], 1.0)
        pts = [Vector((p[0], p[1], 0.35)) for p in r["pts"]]
        for p, q in zip(pts, pts[1:]):
            inside = all(_in_city(s) for s in (p, q))
            if not inside or (p - q).length < 0.5:
                continue
            d = (q - p).normalized()
            s = Vector((-d.y, d.x, 0)) * w / 2
            m.quad(tuple(p - s), tuple(q - s), tuple(q + s), tuple(p + s))
    street_m = _mat("Макет улицы", (1.0, 0.7, 0.4), emit=(1.0, 0.66, 0.34), strength=2.2)
    o_st = m.obj("Макет улицы", street_m, c)
    # фонари-точки вдоль улиц (редкие тёплые пятна)
    m = location.Mesh()
    for r in site["roads"]:
        pts = [Vector((p[0], p[1], 0.5)) for p in r["pts"]]
        acc = 0.0
        for p, q in zip(pts, pts[1:]):
            L = (q - p).length
            while acc < L:
                s = p + (q - p) * (acc / L)
                if _in_city(s) and rnd.random() < 0.8:
                    m.box(s.x - 1.2, s.x + 1.2, s.y - 1.2, s.y + 1.2, 0.4, 0.9)
                acc += 26.0
            acc -= L
    lamp_m = _mat("Макет фонари", (1.0, 0.8, 0.55), emit=(1.0, 0.72, 0.42), strength=9.0)
    o_lp = m.obj("Макет фонари", lamp_m, c)
    for o in (o_land, o_water, o_side, o_edge, o_wall, o_st, o_lp):
        o.visible_shadow = False
    log(f"макет: скрыто {[o.name for o in hidden]}")
    return o_land


MAP_C = (-4200.0, -1900.0)        # середина карты (оси локации): Стрелка, Волга, Ока, центр, наша набережная
MAP_R = 9500.0                     # радиус карты на местности, м


def city_map_image(log=print, n=2048):
    """Карта всего Нижнего Новгорода картинкой: Волга и Ока (маска воды по рельефу), отмывка рельефа,
    свечение застройки, улицы (roads.json) и маршруты автобусов (route_ways.json), наша остановка."""
    img = bpy.data.images.get("Карта города")
    if img:
        return img
    import flows
    import time
    t0 = time.time()
    C = flows.city_data()
    px = 2 * MAP_R / n
    xs = MAP_C[0] - MAP_R + (np.arange(n) + 0.5) * px
    ys = MAP_C[1] - MAP_R + (np.arange(n) + 0.5) * px
    X, Y = np.meshgrid(xs, ys)
    water = C["water_at"](X, Y)
    Z = flows.terrain_z(X, Y)
    gy, gx = np.gradient(Z, px)
    shade = np.clip(0.85 - gx * 2.2 + gy * 1.6, 0.45, 1.35)
    ci = np.clip(((X - flows.TX0) / C["PX"]).astype(int), 0, flows.MW - 1)
    ri = np.clip(((Y - flows.TY0) / C["PX"]).astype(int), 0, C["MH"] - 1)
    U = C["urban"][ri, ci]
    rgb = np.zeros((n, n, 3), dtype=np.float32)
    land = np.array((0.035, 0.045, 0.075), dtype=np.float32)
    rgb[:] = land * shade[..., None]
    rgb += np.array((0.30, 0.17, 0.07), dtype=np.float32) * U[..., None] * 0.6
    rgb[water] = (0.008, 0.03, 0.075)

    def draw(polys, col, w, step=0.6):
        col = np.array(col, dtype=np.float32)
        for P in polys:
            P = np.asarray(P, dtype=np.float64)
            if len(P) < 2:
                continue
            d = P[1:] - P[:-1]
            L = np.hypot(d[:, 0], d[:, 1])
            for i in np.nonzero(L > 0)[0]:
                k = max(2, int(L[i] / (px * step)))
                t = np.linspace(0, 1, k)
                q = P[i] + d[i] * t[:, None]
                c_ = ((q[:, 0] - (MAP_C[0] - MAP_R)) / px).astype(int)
                r_ = ((q[:, 1] - (MAP_C[1] - MAP_R)) / px).astype(int)
                for dx in range(-(w // 2), w - w // 2):
                    for dy in range(-(w // 2), w - w // 2):
                        cc, rr = c_ + dx, r_ + dy
                        ok = (cc >= 0) & (cc < n) & (rr >= 0) & (rr < n)
                        rgb[rr[ok], cc[ok]] = np.maximum(rgb[rr[ok], cc[ok]], col)
    draw(C["roads"], (0.55, 0.36, 0.18), 1)
    draw([r[0] for r in C["routes"]], (1.0, 0.55, 0.16), 2)
    # наша остановка — белая точка с кольцом
    sc_, sr = int((0 - (MAP_C[0] - MAP_R)) / px), int((0 - (MAP_C[1] - MAP_R)) / px)
    yy, xx = np.mgrid[-14:15, -14:15]
    rr_ = np.hypot(xx, yy)
    for dy_, dx_ in zip(*np.nonzero((rr_ < 5) | ((rr_ > 10) & (rr_ < 13)))):
        r_, c_ = sr + dy_ - 14, sc_ + dx_ - 14
        if 0 <= r_ < n and 0 <= c_ < n:
            rgb[r_, c_] = (1.0, 1.0, 1.0)
    # круглая рамка карты
    rr2 = np.hypot(X - MAP_C[0], Y - MAP_C[1]) / MAP_R
    rgb[(rr2 > 0.985) & (rr2 < 1.0)] = (0.8, 0.9, 1.0)
    rgba = np.concatenate([rgb, np.ones((n, n, 1), dtype=np.float32)], -1)
    img = bpy.data.images.new("Карта города", n, n, alpha=False, float_buffer=True)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    log(f"карта города: {n}×{n}, пиксель {px:.1f} м, улиц {len(C['roads'])}, маршрутов {len(C['routes'])}, "
        f"{time.time() - t0:.1f} с")
    return img


MAP_PLATE = []


def city_map_plate(c, img, log=print):
    """Круглая плита-карта города под консолью (видна с плана сбоку): включается вместо локации."""
    Cc = team.CENTER
    n = 128
    v = [(Cc.x, Cc.y, 0.5)] + [(Cc.x + CITY_RAD * math.cos(2 * math.pi * i / n),
                                Cc.y + CITY_RAD * math.sin(2 * math.pi * i / n), 0.5) for i in range(n)]
    f = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)]
    me = bpy.data.meshes.new("Карта города плита")
    me.from_pydata(v, [], f)
    uv = me.uv_layers.new(name="UV")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (0.5 + (co.x - Cc.x) / (2 * CITY_RAD), 0.5 + (co.y - Cc.y) / (2 * CITY_RAD))
    me.update()
    o = bpy.data.objects.new("Карта города плита", me)
    c.objects.link(o)
    mat = bpy.data.materials.new("Карта города")
    mat.use_nodes = True
    nt = mat.node_tree
    for nd in list(nt.nodes):
        if nd.bl_idname != "ShaderNodeOutputMaterial":
            nt.nodes.remove(nd)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Strength"].default_value = 2.4
    nt.links.new(t.outputs["Color"], e.inputs["Color"])
    nt.links.new(e.outputs[0], kit.first(nt, "ShaderNodeOutputMaterial").inputs["Surface"])
    me.materials.append(mat)
    o.visible_shadow = False
    # борт плиты
    m = location.Mesh()
    m.prism([(Cc.x + (CITY_RAD + 2) * math.cos(2 * math.pi * i / n), Cc.y + (CITY_RAD + 2) * math.sin(2 * math.pi * i / n))
             for i in range(n)], -24.0, 0.3, top=False, bottom=True)
    side = m.obj("Карта города борт", _mat("Карта борт", (0.03, 0.04, 0.06), rough=0.2, metal=0.5,
                                            emit=(0.4, 0.6, 1.0), strength=0.15), c)
    side.visible_shadow = False
    MAP_PLATE[:] = [o, side]
    return o


def hide_ground_scene(root, log=print):
    """С плана сбоку (CUT_SIDE) под консолью — карта всего города: локация, макет, люди и ПАЗ у остановки
    выключаются ключами видимости, карта включается."""
    keep = set(MAP_PLATE)
    colls = [bpy.data.collections.get(n) for n in ("Локация", "Макет", "Люди S5", "ПАЗ S5")]
    objs = set()
    for c in colls:
        if c:
            objs |= set(c.all_objects)
    objs -= keep
    n = 0
    for o in objs:
        if o.hide_render:
            continue
        for f, h in ((A - 2, False), (team.CUT_SIDE, True)):
            o.hide_render = h
            o.keyframe_insert("hide_render", frame=f)
        n += 1
    for o in keep:
        for f, h in ((A - 2, True), (team.CUT_SIDE, False)):
            o.hide_render = h
            o.keyframe_insert("hide_render", frame=f)
    log(f"с кадра {team.CUT_SIDE}: скрыто объектов локации {n}, включена карта города")


def build_traffic(c, n=26):
    """Машины по набережной: пары фар и стоп-огней, едут в обе стороны (видны сверху точками)."""
    rnd = random.Random(8)
    A_ = location.ANCHORS
    kerb_n = A_["kerb_line"][0][1]
    lw = location.LANE_W
    fps = bpy.context.scene.render.fps
    head = _mat("Фары машин", (1, 1, 1), emit=(1.0, 0.92, 0.8), strength=30.0)
    tail = _mat("Стопы машин", (1, 0, 0), emit=(1.0, 0.08, 0.04), strength=22.0)
    body = _mat("Кузова машин", (0.08, 0.085, 0.1), rough=0.3, metal=0.5)
    out = []
    for i in range(n):
        lane = rnd.randrange(1, 6)
        y = kerb_n - lw * (lane + 0.5)
        sgn = -1.0 if lane < 3 else 1.0            # ближние полосы едут на запад
        v = rnd.uniform(9.0, 15.0) * sgn
        x0 = rnd.uniform(-420, 420)
        m = location.Mesh()
        L, W = rnd.uniform(4.2, 4.9), 1.8
        m.box(-L / 2, L / 2, -W / 2, W / 2, 0.15, 1.45)
        o = m.obj(f"Машина {i}", body, c)
        for xs, mat in ((L / 2 * sgn, head), (-L / 2 * sgn, tail)):
            mm = location.Mesh()
            for ys in (-0.65, 0.65):
                mm.box(xs - 0.06, xs + 0.06, ys - 0.18, ys + 0.18, 0.55, 0.75)
            l = mm.obj(f"Машина {i} огни", mat, c)
            l.parent = o
        o.location = (x0, y, location.ROAD_Z)
        dx = o.driver_add("location", 0).driver
        dx.type = "SCRIPTED"
        dx.expression = f"(({x0:.1f} + frame * {v / fps:.4f} + 430) % 860) - 430"
        out.append(o)
    return out


# ───────────────────────── облака: пол и пелена ─────────────────────────

class _NT:
    def __init__(self, mat):
        self.nt = mat.node_tree
        for n in list(self.nt.nodes):
            if n.bl_idname != "ShaderNodeOutputMaterial":
                self.nt.nodes.remove(n)
        self.out = kit.first(self.nt, "ShaderNodeOutputMaterial")
        self.N, self.L = self.nt.nodes.new, self.nt.links.new

    def m(self, op, a, b=None, clamp=False):
        n = self.N("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for sock, val in zip(n.inputs, (a, b)):
            if val is None:
                continue
            if isinstance(val, (int, float)):
                sock.default_value = val
            else:
                self.L(val, sock)
        return n.outputs[0]

    def ramp(self, x, a0, a1, b0=0.0, b1=1.0):
        n = self.N("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        self.L(x, n.inputs["Value"])
        for k, val in zip(("From Min", "From Max", "To Min", "To Max"), (a0, a1, b0, b1)):
            n.inputs[k].default_value = val
        return n.outputs["Result"]

    def noise(self, vec, scale, detail, rough=0.55):
        n = self.N("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, detail
        n.inputs["Roughness"].default_value = rough
        self.L(vec, n.inputs["Vector"])
        return n.outputs[0]

    def value(self, name, v):
        n = self.N("ShaderNodeValue")
        n.name = n.label = name
        n.outputs[0].default_value = v
        return n.outputs[0]


def _volume_box(name, c, x0, x1, y0, y1, z0, z1):
    m = location.Mesh()
    m.box(x0, x1, y0, y1, z0, z1)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    o = m.obj(name, mat, c)
    o.display_type = "WIRE"
    o.visible_shadow = False
    return o, mat


FLOOR_Z = (-200.0, -70.0)


def build_cloud_floor(c, z_top=None):
    """Облачный пол вокруг макета: в нём стоят великаны (ноги скрыты). Над самим городом облаков нет."""
    global FLOOR_Z
    if z_top is not None:
        FLOOR_Z = (z_top - 260.0, z_top)
    o, mat = _volume_box("Облачный пол", c, -3600, 3600, -3600, 3600, FLOOR_Z[0], FLOOR_Z[1])
    n = _NT(mat)
    geo = n.N("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    sep = n.N("ShaderNodeSeparateXYZ")
    n.L(pos, sep.inputs[0])
    puff = n.ramp(n.noise(pos, 0.0045, 6.0, 0.6), 0.36, 0.7)
    top = n.ramp(sep.outputs["Z"], FLOOR_Z[1] - 60 + 0.0, FLOOR_Z[1], 1.0, 0.0)
    top = n.m("MULTIPLY", top, n.ramp(n.m("ADD", sep.outputs["Z"], n.m("MULTIPLY", puff, 40.0)), FLOOR_Z[1] - 70, FLOOR_Z[1] - 20, 1.0, 0.0))
    dc = n.N("ShaderNodeVectorMath")
    dc.operation = "DISTANCE"
    n.L(pos, dc.inputs[0])
    dc.inputs[1].default_value = (team.CENTER.x, team.CENTER.y, 0.0)
    hole = n.ramp(n.m("ADD", dc.outputs["Value"], n.m("MULTIPLY", puff, 60.0)), CITY_RAD + 20.0, CITY_RAD + 110.0)
    dens = n.m("MULTIPLY", n.m("MULTIPLY", n.m("MULTIPLY", n.m("ADD", 0.15, puff), top), hole), n.value("плотность", 0.010))
    sc = n.N("ShaderNodeVolumeScatter")
    sc.inputs["Color"].default_value = (0.62, 0.7, 0.92, 1.0)
    sc.inputs["Anisotropy"].default_value = 0.2
    n.L(dens, sc.inputs["Density"])
    dist = n.N("ShaderNodeVectorMath")
    dist.operation = "DISTANCE"
    n.L(pos, dist.inputs[0])
    dist.inputs[1].default_value = (team.CENTER.x, team.CENTER.y, FLOOR_Z[1])
    near = n.ramp(dist.outputs["Value"], 500.0, 1800.0, 1.0, 0.0)
    col = n.N("ShaderNodeMix")
    col.data_type = "RGBA"
    n.L(near, col.inputs[0])
    col.inputs[6].default_value = (0.03, 0.05, 0.14, 1.0)
    col.inputs[7].default_value = (0.9, 0.48, 0.22, 1.0)
    em = n.N("ShaderNodeEmission")
    n.L(col.outputs[2], em.inputs["Color"])
    n.L(n.m("MULTIPLY", dens, n.m("ADD", 0.15, n.m("MULTIPLY", near, 0.35))), em.inputs["Strength"])
    add = n.N("ShaderNodeAddShader")
    n.L(sc.outputs[0], add.inputs[0])
    n.L(em.outputs[0], add.inputs[1])
    n.L(add.outputs[0], n.out.inputs["Volume"])
    return o


VEIL_Z = (-100.0, 2200.0)


def build_veil(c):
    """Пелена кольцом по краям кадра: объём на всю сцену, плотность × кольцо в координатах камеры.
    Значения «тан x/y» (тангенсы половин углов кадра) ключуются вместе с объективом камеры."""
    o, mat = _volume_box("Пелена", c, -3600, 3600, -3600, 3600, VEIL_Z[0], VEIL_Z[1])
    n = _NT(mat)
    geo = n.N("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    sep = n.N("ShaderNodeSeparateXYZ")
    n.L(pos, sep.inputs[0])
    tc = n.N("ShaderNodeTexCoord")
    cam = n.N("ShaderNodeSeparateXYZ")
    n.L(tc.outputs["Camera"], cam.inputs[0])
    depth = n.m("MAXIMUM", n.m("ABSOLUTE", cam.outputs["Z"]), 0.05)
    u = n.m("DIVIDE", n.m("DIVIDE", cam.outputs["X"], depth), n.value("тан x", 1.0))
    v = n.m("DIVIDE", n.m("DIVIDE", cam.outputs["Y"], depth), n.value("тан y", 0.56))
    rho = n.m("SQRT", n.m("ADD", n.m("MULTIPLY", u, u), n.m("MULTIPLY", v, v)))
    uv = n.N("ShaderNodeCombineXYZ")
    n.L(u, uv.inputs[0])
    n.L(v, uv.inputs[1])
    mix = n.N("ShaderNodeVectorMath")
    mix.operation = "MULTIPLY_ADD"
    n.L(pos, mix.inputs[0])
    mix.inputs[1].default_value = (0.0012, 0.0012, 0.0012)
    n.L(uv.outputs[0], mix.inputs[2])
    rho = n.m("ADD", rho, n.m("MULTIPLY", n.m("SUBTRACT", n.noise(mix.outputs[0], 1.9, 3.0), 0.5), 0.9))
    hole = n.value("окно", 0.62)
    ring = n.N("ShaderNodeMapRange")
    ring.interpolation_type = "SMOOTHSTEP"
    n.L(rho, ring.inputs["Value"])
    n.L(hole, ring.inputs["From Min"])
    n.L(n.m("ADD", hole, 0.32), ring.inputs["From Max"])
    ring = ring.outputs["Result"]
    # ближе 6 м к камере пелены нет (иначе у лица героя в начале S5 туман)
    near = n.ramp(depth, 6.0, 30.0)
    puff = n.m("ADD", 0.15, n.m("MULTIPLY", n.ramp(n.noise(pos, 0.006, 5.0), 0.38, 0.68), 0.85))
    alt = n.ramp(sep.outputs["Z"], VEIL_Z[0], VEIL_Z[0] + 40.0)
    amount = n.value("плотность", 0.0)
    low = n.ramp(v, -1.25, 0.1, 0.35, 1.0)        # у нижней кромки (город) пелена жиже
    d = n.m("MULTIPLY", n.m("MULTIPLY", n.m("MULTIPLY", ring, low), near), n.m("MULTIPLY", alt, puff))
    dens = n.m("MULTIPLY", d, amount)
    sc = n.N("ShaderNodeVolumeScatter")
    sc.inputs["Color"].default_value = (0.78, 0.85, 1.0, 1.0)
    sc.inputs["Anisotropy"].default_value = 0.3
    n.L(dens, sc.inputs["Density"])
    warm = n.N("ShaderNodeMix")
    warm.data_type = "RGBA"
    warm.inputs[6].default_value = (1.0, 0.5, 0.24, 1.0)
    warm.inputs[7].default_value = (0.06, 0.09, 0.24, 1.0)
    n.L(n.ramp(sep.outputs["Z"], -40.0, 320.0), warm.inputs[0])
    em = n.N("ShaderNodeEmission")
    n.L(warm.outputs[2], em.inputs["Color"])
    n.L(n.m("MULTIPLY", dens, 0.6), em.inputs["Strength"])
    add = n.N("ShaderNodeAddShader")
    n.L(sc.outputs[0], add.inputs[0])
    n.L(em.outputs[0], add.inputs[1])
    n.L(add.outputs[0], n.out.inputs["Volume"])
    return o, mat


def build_snow(c, count=9000):
    """Снег вдоль взлёта камеры (снегопад локации кончается на 48 м)."""
    rnd = random.Random(21)
    m = location.Mesh()
    path = [cam_state(f)[0] for f in range(A + 15, B)]
    n = 0
    tries = 0
    while n < count and tries < count * 20:
        tries += 1
        q = path[rnd.randrange(len(path))]
        p = q + Vector((rnd.gauss(0, 9), rnd.gauss(0, 9), rnd.uniform(1.5, 45)))
        if min((p - x).length for x in path) < 3.5:
            continue
        if p.z < 3.0:
            continue
        n += 1
        s = rnd.uniform(0.018, 0.04)
        a, b = rnd.uniform(0, math.pi), rnd.uniform(0, math.pi)
        u = Vector((math.cos(a), math.sin(a), 0)) * s
        v = Vector((-math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), math.sin(b))) * s
        n0 = len(m.v)
        m.v += [tuple(p + u * math.cos(i * math.pi / 3) + v * math.sin(i * math.pi / 3)) for i in range(6)]
        m.f.append(tuple(range(n0, n0 + 6)))
    mat = _mat("Снежинки неба", (1, 1, 1), rough=0.9, emit=(0.8, 0.87, 1.0), strength=0.6)
    o = m.obj("Снег неба", mat, c)
    o.visible_shadow = False
    fps = bpy.context.scene.render.fps
    d = o.driver_add("location", 2).driver
    d.type = "SCRIPTED"
    d.expression = f"-(frame - {A}) * {1.3 / fps:.5f}"
    return o


# ───────────────────────── свет великанов ─────────────────────────

def _light(c, name, kind, loc, target, energy, color, size=10.0, spot=None):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, color
    ld.use_shadow = False
    ld.volume_factor = 0.0
    if kind == "AREA":
        ld.shape, ld.size = "DISK", size
    elif kind in ("SPOT", "POINT"):
        ld.shadow_soft_size = size
    if kind == "SPOT":
        ld.spot_size = math.radians(spot or 40.0)
        ld.spot_blend = 0.8
    o = bpy.data.objects.new(name, ld)
    c.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def build_giant_lights(c, giants, glass, parts):
    """Снизу (от города и стекла) на лица, смотрящие вниз; контур сзади-сверху; отдельный свет на ладонь."""
    out = []
    C = team.CENTER
    zg = glass["z"]
    for name, arm, mesh, info in giants["all"]:
        head = team.bone_world(arm, "Head", B + 20)
        chest = team.bone_world(arm, "Spine2", B + 20)
        H = info["H"]
        k = (H / 1000.0) ** 2
        rad = (chest.xy - C.xy).normalized().to_3d()
        # тёплый отсвет города снизу из центра
        src = C + rad * (0.25 * (chest.xy - C.xy).length) + Vector((0, 0, 30.0))
        out.append(_light(c, f"Город на {name}", "SPOT", src, chest.lerp(head, 0.5), 4.0e7 * k, (1.0, 0.6, 0.32),
                          size=120.0, spot=34))
        # холодный от стекла (чуть ниже него, ближе к лицу)
        src = head - rad * (0.30 * H) + Vector((0, 0, -(head.z - zg) - 20.0))
        out.append(_light(c, f"Стекло на {name}", "SPOT", src, head, 0.8e7 * k, (0.8, 0.9, 1.0), size=60.0, spot=40))
        # контур: из-за спины сверху
        src = head + rad * (0.9 * H) + Vector((0, 0, 0.7 * H))
        out.append(_light(c, f"Контур {name}", "SPOT", src, chest, 3.0e7 * k, (0.62, 0.74, 1.0), size=80.0, spot=30))
    hand = parts["palm"].matrix_world.translation
    out.append(_light(c, "Город на ладонь", "SPOT", Vector((hand.x, hand.y, 40.0)) + (C - hand).normalized() * 80,
                      hand, 1.4e8, (1.0, 0.88, 0.74), size=60.0, spot=11))
    # мягкая заливка снизу от свечения консоли: ладонь и кулак светлые, как лицо
    # прожектор едет вместе с кистью: из-под ладони (сторона −z осей ладони) светит на неё
    lo = _light(c, "Консоль на кисть", "SPOT", (0, 0, 0), (0, 0, 1), 0.8e7, (0.92, 0.95, 1.0), size=30.0, spot=50)
    lo.parent = parts["palm"]
    lo.matrix_parent_inverse = Matrix.Identity(4)
    lo.location = (0.0, 0.06, -0.22)
    lo.rotation_euler = (math.pi, 0.0, 0.0)              # светит вдоль +z ладони, т. е. на ладонь снизу
    out.append(lo)
    return out


def build_sky_dome(c):
    """Небо над кругом: светлый центр, лучи от него, облака; к краям — тёмно-синее вечернее."""
    m = location.Mesh()
    S, z = 9000.0, 3400.0
    C = team.CENTER
    m.quad((C.x - S, C.y - S, z), (C.x + S, C.y - S, z), (C.x + S, C.y + S, z), (C.x - S, C.y + S, z))
    mat = bpy.data.materials.new("Небо купол")
    mat.use_nodes = True
    n = _NT(mat)
    geo = n.N("ShaderNodeNewGeometry")
    sep = n.N("ShaderNodeSeparateXYZ")
    n.L(geo.outputs["Position"], sep.inputs[0])
    dx = n.m("SUBTRACT", sep.outputs["X"], C.x)
    dy = n.m("SUBTRACT", sep.outputs["Y"], C.y)
    r = n.m("DIVIDE", n.m("SQRT", n.m("ADD", n.m("MULTIPLY", dx, dx), n.m("MULTIPLY", dy, dy))), 3400.0)   # тангенс от зенита
    ang = n.m("ARCTAN2", dy, dx)
    # лучи: шум по углу, вытянутый вдоль радиуса
    rays_v = n.N("ShaderNodeCombineXYZ")
    n.L(n.m("MULTIPLY", ang, 9.0), rays_v.inputs[0])
    n.L(n.m("MULTIPLY", r, 0.35), rays_v.inputs[1])
    rays = n.ramp(n.noise(rays_v.outputs[0], 1.0, 3.0, 0.5), 0.45, 0.75)
    clouds = n.ramp(n.noise(geo.outputs["Position"], 0.00045, 6.0, 0.62), 0.42, 0.72)
    glow = n.ramp(r, 0.05, 1.4, 1.0, 0.0)
    col = n.N("ShaderNodeMix")
    col.data_type = "RGBA"
    n.L(glow, col.inputs[0])
    col.inputs[6].default_value = (0.02, 0.035, 0.09, 1.0)
    col.inputs[7].default_value = (0.55, 0.62, 0.82, 1.0)
    col2 = n.N("ShaderNodeMix")
    col2.data_type = "RGBA"
    n.L(n.m("MULTIPLY", clouds, n.m("ADD", 0.35, n.m("MULTIPLY", glow, 0.5))), col2.inputs[0])
    n.L(col.outputs[2], col2.inputs[6])
    col2.inputs[7].default_value = (0.78, 0.74, 0.8, 1.0)
    em = n.N("ShaderNodeEmission")
    n.L(col2.outputs[2], em.inputs["Color"])
    strength = n.m("ADD", n.m("MULTIPLY", glow, n.m("ADD", 0.7, n.m("MULTIPLY", rays, 0.7))), 0.25)
    n.L(n.m("MULTIPLY", strength, n.value("яркость", 0.32)), em.inputs["Strength"])
    n.L(em.outputs[0], n.out.inputs["Surface"])
    o = m.obj("Небо купол", mat, c)
    o.visible_shadow = False
    return o


def setup_compositor(log=print):
    """Лёгкий «рыбий глаз» (Lens Distortion) и мягкое свечение ярких клавиш."""
    sc = bpy.context.scene
    try:
        ng = bpy.data.node_groups.new("Небо пост", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers")
        ld = ng.nodes.new("CompositorNodeLensdist")
        gl = ng.nodes.new("CompositorNodeGlare")
        out = ng.nodes.new("NodeGroupOutput")
        for node, vals in ((ld, (("Distortion", DISTORT), ("Dispersion", 0.012), ("Fit", True), ("Jitter", False))),
                           (gl, (("Type", "Bloom"), ("Threshold", 1.4), ("Strength", 0.45), ("Size", 0.5),
                                 ("Quality", "Medium")))):
            names = {x.name: x for x in node.inputs}
            for key, val in vals:
                if key in names:
                    try:
                        names[key].default_value = val
                    except Exception as e:  # noqa: BLE001
                        log(f"композитор: {key}: {e}")
        if hasattr(ld, "use_fit"):
            ld.use_fit = True
        if hasattr(gl, "glare_type"):
            gl.glare_type = "BLOOM"
        ng.links.new(rl.outputs[0], ld.inputs[0])
        ng.links.new(ld.outputs[0], gl.inputs[0])
        ng.links.new(gl.outputs[0], out.inputs[0])
        sc.compositing_node_group = ng
        sc.render.use_compositing = True
        log(f"композитор: дисторсия {DISTORT}, входы {[x.name for x in ld.inputs]}")
    except Exception as e:  # noqa: BLE001
        log(f"композитор не собран: {e}")


DISTORT = float(__import__("os").environ.get("SKY_DISTORT", "0.25"))
CAM_Z = float(__import__("os").environ.get("SKY_CAMZ", "90"))     # высота камеры «из муравейника» в начале S6


# ───────────────────────── камера ─────────────────────────
SHOTS = []             # заполняется в build(): (первый кадр, последний, [(кадр, место, направление, объектив)])


def _start_pose(f):
    d = _hero_dir()
    side = Vector((-d.y, d.x, 0))
    start = HERO_SPOT + d * 1.02 + side * -0.10 + Vector((0, 0, 0.66))
    start -= d * 0.14 * _ss(_span(f, A - 10, A + 22))
    return start


def _to(src, dst):
    return (Vector(dst) - Vector(src)).normalized()


def set_cam_keys(giants, glass, fist=None):
    """Три плана: (1) лицо героя → камера запрокидывается вверх, круг великанов над стеклом, медленный подъём
    и поворот; (2) короткий план сбоку-сверху: стекло лежит над городом; (3) снова снизу из «муравейника»,
    медленный наезд вверх: ладонь героя на стекле, кнопка девочки, кулак. Ключ: (кадр, место, взгляд, объектив, верх кадра)."""
    C = team.CENTER
    zg = glass["z"]
    face = _face() + Vector((0, 0, 0.02))
    s0 = _start_pose(A - 2)
    s1 = _start_pose(A + 14)
    fwd = _to(s1, face)
    Z = Vector((0, 0, 1))
    hor = Vector((fwd.x, fwd.y, 0)).normalized()
    upl = Vector((0.0, -0.20, 1.0)).normalized()          # вверх и чуть от героя: ноги ниже кадра, корпус и лицо — снизу к центру
    base = Vector((-2.5, -3.05, 1.5))

    def north(deg):                                   # «верх кадра»: на юг — герой (север) растёт снизу кадра
        a = math.radians(-90 + deg)
        return Vector((math.cos(a), math.sin(a), 0))
    shot1 = [
        (A - 2, s0, _to(s0, face), 16.0, Z),
        (A + 14, s1, fwd, 16.0, Z),
        (A + 22, Vector((s1.x - 0.2, base.y + 0.1, 1.0)), (fwd + Z * 2.2).normalized(), 14.0, (Z + hor * 1.2).normalized()),
        (A + 30, base, upl, 12.5, hor.lerp(north(0), 0.3).normalized()),
        (A + 44, base + Vector((0.0, 0.0, 40.0)), upl, 12.5, north(-6)),
        (B - 1, base + Vector((0.0, -6.0, 230.0)), upl, 13.0, north(-14)),
    ]
    ang = math.radians(-70.0)                             # сверху-сбоку над головами: круг, консоль, под ней карта
    d = Vector((math.cos(ang), math.sin(ang), 0))
    d1 = Vector((math.cos(ang + 0.14), math.sin(ang + 0.14), 0))
    c0 = C + d * 1050 + Vector((0, 0, 2500.0))
    c1 = C + d1 * 900 + Vector((0, 0, 2250.0))
    look0 = C + Vector((0, 150.0, 300.0))
    look1 = C + Vector((0, 170.0, 380.0))
    shot2 = [
        (team.CUT_SIDE - 2, c0, _to(c0, look0), 26.0, Z),
        (team.CUT_BELOW + 1, c1, _to(c1, look1), 27.0, Z),
    ]
    btn = glass["button_pos"]
    b1 = base + Vector((0.0, -10.0, CAM_Z))
    shot3 = [
        (team.CUT_BELOW - 2, b1, upl, 13.0, north(-10)),
        (team.PRESS - 9, b1 + Vector((0.0, -6.0, 40.0)), upl, 13.0, north(2)),
    ]
    if fist is not None:                                  # наезд вверх: кнопка с волной, кулак в том же кадре
        mid = btn * 0.70 + fist * 0.30
        cam_e = Vector((mid.x - 20.0, mid.y + 60.0, btn.z - 300.0))
        look_e = _to(cam_e, mid)
        shot3 += [(ENTER - 1, cam_e, look_e, 14.0, north(8)),
                  (ENTER + 3, cam_e + look_e * 3.0, look_e, 14.0, north(8))]
    else:
        shot3 += [(ENTER + 3, b1 + Vector((0.0, -10.0, 62.0)), upl, 13.0, north(7))]
    SHOTS[:] = [(A - 2, team.CUT_SIDE - 1, shot1), (team.CUT_SIDE, team.CUT_BELOW - 1, shot2),
                (team.CUT_BELOW, ENTER + 3, shot3)]


def _herm(keys, f, idx):
    fs = [k[0] for k in keys]
    if f <= fs[0]:
        return keys[0][idx]
    if f >= fs[-1]:
        return keys[-1][idx]
    i = max(j for j in range(len(fs) - 1) if fs[j] <= f)
    t0, t1 = fs[i], fs[i + 1]
    p0, p1 = keys[i][idx], keys[i + 1][idx]

    def tang(j):
        """Касательная без перелёта (монотонная, по каждой координате): камера не ныряет между ключами."""
        if j == 0 or j == len(fs) - 1:
            return p0 * 0 if isinstance(p0, Vector) else 0.0
        a = (keys[j][idx] - keys[j - 1][idx]) / float(fs[j] - fs[j - 1])
        b = (keys[j + 1][idx] - keys[j][idx]) / float(fs[j + 1] - fs[j])

        def lim(x, y):
            if x * y <= 0:
                return 0.0
            m = (x + y) / 2
            return max(-3 * min(abs(x), abs(y)), min(3 * min(abs(x), abs(y)), m)) if m > 0 else                 -min(3 * min(abs(x), abs(y)), abs(m))
        if isinstance(a, Vector):
            return Vector([lim(a[k], b[k]) for k in range(len(a))])
        return lim(a, b)
    m0, m1 = tang(i), tang(i + 1)
    h = float(t1 - t0)
    t = (f - t0) / h
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    return p0 * h00 + m0 * (h10 * h) + p1 * h01 + m1 * (h11 * h)


def cam_state(f):
    """Место, направление взгляда, объектив на кадре f."""
    keys = next((k for f0, f1, k in SHOTS if f0 <= f <= f1), SHOTS[-1][2] if f > SHOTS[-1][1] else SHOTS[0][2])
    loc = _herm(keys, f, 1)
    if f <= A + 14:
        loc = _start_pose(f)
    look = _herm(keys, f, 2).normalized()
    lens = _herm(keys, f, 3)
    up = _herm(keys, f, 4)
    return loc, look, lens, up


def build_camera(c, veil_mat):
    cam = kit.camera("Кам S5-S6", (0, 0, 0), (0, 0, 1), lens=16.0, c=c)
    cam.data.clip_start = 0.04
    cam.data.clip_end = 8000.0
    cam.rotation_mode = "XYZ"
    tx = veil_mat.node_tree.nodes["тан x"].outputs[0]
    ty = veil_mat.node_tree.nodes["тан y"].outputs[0]
    prev = None
    for f in range(A - 2, ENTER + 3):
        loc, look, lens, up = cam_state(f)
        zc = -look
        yc = (up - zc * up.dot(zc))
        if yc.length < 1e-4:
            yc = Vector((0, 1, 0)) - zc * zc.y
        yc.normalize()
        xc = yc.cross(zc)
        q = Matrix((xc, yc, zc)).transposed().to_quaternion()
        e = q.to_euler("XYZ", prev) if prev else q.to_euler("XYZ")
        prev = e
        cam.location, cam.rotation_euler, cam.data.lens = loc, e, lens
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
        tx.default_value = 18.0 / lens
        ty.default_value = 10.125 / lens
        tx.keyframe_insert("default_value", frame=f)
        ty.keyframe_insert("default_value", frame=f)
    return cam


# ───────────────────────── сборка ─────────────────────────

def _key_value(sock, pairs):
    for f, v in pairs:
        sock.default_value = v
        sock.keyframe_insert("default_value", frame=f)


def build(hero=None, crowd=True, log=print):
    """S5 и S6 в текущей сцене (локация уже построена). Возвращает словарь с объектами."""
    sc = bpy.context.scene
    actors.load_actions()
    root = kit.coll("Небо S5-S6")
    c_people = kit.coll("Люди S5", parent=root)
    c_city = kit.coll("Макет", parent=root)
    c_team = kit.coll("Великаны", parent=root)
    c_panel = kit.coll("Панель", parent=root)
    c_veil = kit.coll("Пелена", parent=root)
    c_light = kit.coll("Свет великанов", parent=root)
    build_city_panel(c_city, log)
    build_traffic(c_city)
    bus_root = build_bus(log)
    hero = build_hero(c_people, hero)
    crowd_arms = build_crowd(c_people) if crowd else []
    log(f"герой и толпа: {len(crowd_arms)}")
    giants = team.build_giants(c_team, log=log)
    parts = team.build_hand(giants["hero"], c_team, log=log)
    team.animate_hand(parts)
    hero_arm = giants["hero"][0]
    team.raise_palm(hero_arm, log=log)
    # консоль — на высоте пояса героя; ладонь «стоп» и кулак заметно выше, в воздухе
    zg = team.HERO_FLOOR + team.CONSOLE_K * giants["all"][0][3]["H"]
    dg = None
    team.place_floors(giants, zg)
    btn = team.button_point(giants, zg)
    girl = giants["presser"][1]
    tip = team.press_button(girl, btn, log=log)
    girl.location.z += zg + 4.0 - tip.z                  # палец на стекле, не сквозь
    giants["presser"][3]["floor"] = girl.location.z
    btn = Vector((tip.x, tip.y, zg))
    log(f"кнопка под пальцем: {tuple(round(x) for x in btn)}, от центра стекла "
        f"{(btn.xy - team.GLASS_C.xy).length:.0f} м")
    map_img = city_map_image(log)
    glass = team.build_console(giants, zg, btn, c_panel, map_img, log=log)
    city_map_plate(c_city, map_img, log)
    team.build_city_wave(c_panel, Vector((team.CENTER.x, team.CENTER.y, 0.0)), r_max=CITY_RAD)
    sc.frame_set(team.RAISE[1] + 4)
    lights = build_giant_lights(c_light, giants, glass, parts)
    build_sky_dome(c_veil)
    log(f"великаны, кисть, стекло (z {zg:.0f}), свет: {len(lights)} пятен; ноги: "
        + ", ".join(f"{g[0]} {g[3]['floor']:.0f}" for g in giants["all"]))
    sc.frame_set(ENTER - 2)
    fist = parts["palm"].matrix_world @ Vector((0.0, 0.08, 0.0))
    set_cam_keys(giants, glass, fist)
    hide_ground_scene(root, log)
    floors = [g[3]["floor"] for g in giants["all"]]
    floor = build_cloud_floor(c_veil, max(floors) + 90.0)
    del dg
    veil, veil_mat = build_veil(c_veil)
    _key_value(veil_mat.node_tree.nodes["плотность"].outputs[0],
               ((A, 0.0), (A + 14, 0.0), (A + 30, 0.0007), (B + 10, 0.0004), (ENTER, 0.0004)))
    snow = build_snow(c_veil)
    cam = build_camera(root, veil_mat)
    # морозная дымка локации гаснет, когда камера поднимается (иначе над макетом белёсый короб)
    fog = bpy.data.materials.get("Дымка")
    if fog:
        vs = kit.first(fog.node_tree, "ShaderNodeVolumeScatter").inputs["Density"]
        d0 = vs.default_value
        _key_value(vs, ((A + 24, d0), (A + 46, d0 * 0.25)))
    sc.camera = cam
    mk = sc.timeline_markers.new("S5-S6", frame=A)
    mk.camera = cam
    sc.frame_set(A)
    setup_compositor(log)
    return {"camera": cam, "hero": hero, "crowd": crowd_arms, "giants": giants, "hand": parts, "panel": glass,
            "bus": bus_root, "veil": veil, "floor": floor, "snow": snow, "frames": (A, B_END)}


def render_settings():
    sc = bpy.context.scene
    sc.render.use_motion_blur = False
    for obj, name, val in ((sc.eevee, "taa_render_samples", 12), (sc.eevee, "volumetric_samples", 64),
                           (sc.eevee, "volumetric_start", 0.5), (sc.eevee, "volumetric_end", 3200.0),
                           (sc.eevee, "volumetric_sample_distribution", 0.95), (sc.eevee, "volumetric_tile_size", "4"),
                           (sc.eevee, "use_volumetric_shadows", False), (sc.eevee, "light_threshold", 0.02)):
        try:
            setattr(obj, name, val)
        except Exception as e:  # noqa: BLE001
            print(f"render_settings: {name}: {e}")


def sheet(frames, out, cols=4, folder=None):
    """Раскадровка: кадры черновика, уменьшенные вдвое, cols в ряд → JPEG."""
    folder = folder or DRAFT / "frames"
    tiles = []
    for f in frames:
        im = bpy.data.images.load(str(folder / f"{f:04d}.png"))
        w, h = im.size
        a = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(a)
        tiles.append(a.reshape(h, w, 4)[::2, ::2])
        bpy.data.images.remove(im)
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    gap = 4
    rows = []
    for i in range(0, len(tiles), cols):
        row = []
        for t in tiles[i:i + cols]:
            row += [t, np.zeros((t.shape[0], gap, 4), dtype=np.float32)]
        rows.append(np.concatenate(row[:-1], axis=1))
        rows.append(np.zeros((gap, rows[-1].shape[1], 4), dtype=np.float32))
    arr = np.concatenate(rows[:-1][::-1], axis=0)
    arr[..., 3] = 1.0
    im = bpy.data.images.new("_лист", arr.shape[1], arr.shape[0], alpha=False)
    im.pixels.foreach_set(arr.ravel())
    sc = bpy.context.scene
    old = (sc.render.image_settings.file_format, sc.view_settings.view_transform)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 88
    sc.view_settings.view_transform = "Standard"
    im.save_render(str(out), scene=sc)
    sc.render.image_settings.file_format, sc.view_settings.view_transform = old
    bpy.data.images.remove(im)
    return out


def main():
    import time
    import traceback
    CHECK.mkdir(parents=True, exist_ok=True)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    tag = next((a.split("=", 1)[1] for a in argv if a.startswith("--tag=")), "run")
    logf = CHECK / f"_{tag}.log"
    lines = []

    def log(*a):
        lines.append(" ".join(str(x) for x in a))
        logf.write_text("\n".join(lines), encoding="utf-8")
    try:
        t0 = time.time()
        kit.setup(preview=True)
        location.build(crowd=False)
        log(f"локация {time.time() - t0:.1f} с")
        build(log=log)
        render_settings()
        log(f"сборка {time.time() - t0:.1f} с; S5 {A}–{A_END}, S6 {B}–{B_END}, Enter {ENTER}, "
            f"рука {team.RAISE}, кулак {team.FIST}, кнопка {team.PRESS}")
        if "--nosave" not in argv:
            bpy.ops.wm.save_as_mainfile(filepath=str(kit.OUT / "sky.blend"))
        if "--frames" in argv:
            fr = [int(x) for x in argv[argv.index("--frames") + 1].split(",")]
            with kit.gpu_slot("sky пробные кадры"):
                for f in fr:
                    t1 = time.time()
                    kit.render_frame(CHECK / f"{f:04d}.png", f, preview="--full" not in argv)
                    log(f"кадр {f}: {time.time() - t1:.1f} с")
        if "--draft" in argv:
            i = argv.index("--draft")
            rng = [int(x) for x in argv[i + 1:i + 3] if x.lstrip("-").isdigit()]
            f0, f1 = (rng + [A, B_END])[:2] if len(rng) == 2 else (A, B_END)
            f0, f1 = max(A, f0), min(B_END, f1)
            with kit.gpu_slot("sky черновик S5-S6"):
                for f in range(f0, f1 + 1):
                    t1 = time.time()
                    kit.render_frame(DRAFT / "frames" / f"{f:04d}.png", f, preview=True)
                    log(f"черновик {f}: {time.time() - t1:.1f} с")
        if "--sheet" in argv:
            frames = list(range(A, B_END + 1, 12))
            if frames[-1] != B_END:
                frames.append(B_END)
            sheet(frames, DRAFT / "sheet_S5-S6.jpg")
            log(f"раскадровка: {frames}")
        log("OK")
    except Exception:  # noqa: BLE001
        log("ERROR\n" + traceback.format_exc())


if __name__ == "__main__":
    main()
