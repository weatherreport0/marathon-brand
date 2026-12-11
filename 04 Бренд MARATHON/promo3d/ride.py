"""S9 «Свободный автобус» и S10 «Финал»: ПАЗ с несколькими свободными местами, герой садится у окна,
автобус уходит вдоль набережной к Стрелке (стадион и собор вдали).

    import ride
    cams = ride.build()                # сцена S9–S10 целиком
    ride.render_draft(cams)            # черновик кадров 728–904

Запуск отдельно:
    blender-launcher.exe -b --python ride.py -- [--test=728,750,...] [--nosave] [--norender] [--frames=a-b]

Монтаж (склейки на долях такта из timing.py):
    A  728–757  от бордюра: автобус подходит, двери открываются. Камера стартует ровно там, где
                приземлился наезд S8 (cam_a(0)), — стык без скачка.
    B  758–803  из-под потолка над кабиной водителя назад и вниз: в салоне люди и несколько пустых мест;
                герой входит в дверь, проходит по проходу и садится.
    C  804–833  в салоне: герой у окна улыбается, рюкзак на коленях; за запотевшим стеклом размытые огни.
    D  834–904  с дороги вслед (S10 — продолжение того же плана): автобус уходит на запад вдоль Волги,
                вдали стадион и собор на Стрелке; камера плавно поднимается, нижняя треть спокойная.

Герой — один актёр от ожидания на остановке до места у окна: он привязан к автобусу, его путь
посчитан покадрово (снаружи — в мировых координатах, внутри — в координатах салона).
Время сжато склейками: к C и к D автобус уже проехал вперёд (скачок не виден — склейка).
"""
import math
import random
import sys
import time
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # noqa: E402
import timing as T  # noqa: E402
import location  # noqa: E402
import bus  # noqa: E402
import flows  # noqa: E402

F0, _F9 = T.frames("S9")
F10, F1 = T.frames("S10")
F8 = T.frames("S8")[0]
BEATS = [f for f in (T.frame(t) for t in T.beats_in(T.RESUME, T.END)) if f >= F0]
_b9 = [b for b in BEATS if F0 <= b < F10]
CUT_B, CUT_C, CUT_D = _b9[2], _b9[5], _b9[7]      # 758, 804, 834 — доли такта
LOG = kit.OUT / "check" / "ride_log.txt"

KN = location.KERB_N
RZ = location.ROAD_Z
APPROACH_V = 8.0                                   # м/с: скорость автобуса на подходе (и в конце S8)
X_STOP = location.ANCHORS["bus_door"][0] + sum(bus.DOOR_X["front"]) / 2    # корень: дверь напротив героя
Y_STOP = location.ANCHORS["bus_side_y"] - bus.HW
LANE_Y = location.ANCHORS["bus_lane_y"]
T_STOP = F0 + 20                                   # автобус встал
BRAKE = APPROACH_V * (T_STOP - F0) / T.FPS / 2     # тормозной путь на плане A
DOOR_OPEN, DOOR_CLOSE = T_STOP - 4, 783
DEPART = 791                                       # автобус трогается
JUMP_C, JUMP_D = 7.0, 46.0                         # на склейках C и D автобус уже отъехал на столько метров

IDLE0 = F8 - 60                                    # начало ожидания (общее для S8 и S9 — стык без скачка позы)
KEY0 = F8 - 4                                      # с какого кадра ставятся ключи пути героя
HERO_SPOT = Vector((-3.2, KN + 0.55, 0.0))         # герой ждёт у бордюра напротив двери
WALK0, CLIMB0, CLIMB_N = 743, 752, 16              # к двери, подъём в салон
AISLE0, AISLE_N = CLIMB0 + CLIMB_N, 22             # по проходу к месту
SIT0, SIT_N = 790, 13                              # разворот и посадка
SWAP = CUT_C                                       # рюкзак со спины — на колени (на склейке)
SEAT_DX = 0.10                                     # сидящих сдвигаем вперёд: спина не уходит в спинку
# место героя: левый борт, ряд −0,71, у окна (с плана B его видно; соседнее у прохода свободно)
# (на 16 см ближе к проходу: иначе локоть уходит в борт; соседнее место свободно)
HERO_SEAT = Vector((bus.SEAT_ROWS_L[3] + SEAT_DX, bus.SEAT_Y_L[1] - 0.16, bus.Z_FLOOR))
PA = Vector((-3.12, KN - 0.05, 0.0))               # мир: край бордюра перед свободной половиной двери
PB_L = Vector((0.845, -0.405, bus.Z_FLOOR))        # салон: на полу за колодцем двери
PC_L = Vector((HERO_SEAT.x - 0.02, -0.12, bus.Z_FLOOR))   # салон: в проходе у своего ряда


def log(*a):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(" ".join(str(x) for x in a) + "\n")


def _ease(t):
    return flows._ease(t)


# ════════════════════════════ автобус ════════════════════════════

def bus_x(f):
    """Положение корня автобуса вдоль набережной на кадре f (он едет на −X)."""
    if f < F0:
        return X_STOP + BRAKE + APPROACH_V * (F0 - f) / T.FPS
    if f < T_STOP:
        k = 1 - (f - F0) / (T_STOP - F0)
        return X_STOP + BRAKE * k * k
    if f < DEPART:
        return X_STOP
    if f < CUT_C:
        t = (f - DEPART) / T.FPS
        return X_STOP - 0.7 * t * t
    if f < CUT_D:
        t = (f - CUT_C) / T.FPS
        return X_STOP - JUMP_C - 4.0 * t - 0.75 * t * t
    t = (f - CUT_D) / T.FPS
    return X_STOP - JUMP_D - 9.0 * t - 0.5 * t * t


def bus_y(f):
    if f < T_STOP:
        k = _ease((T_STOP - f) / 46.0)
        return Y_STOP + (LANE_Y - Y_STOP) * k
    if f < DEPART:
        return Y_STOP
    if f >= CUT_D:
        return LANE_Y
    return Y_STOP + (LANE_Y - Y_STOP) * _ease((f - DEPART) / 40.0)


def bus_path(f):
    """Путь автобуса после отправления (метры вдоль следа) — для световых следов."""
    return -1000.0 if f < CUT_D else X_STOP - bus_x(f)


def animate_bus(root, f0, f1):
    root.rotation_euler = (0.0, 0.0, math.pi)
    for f in range(f0, f1 + 1):
        root.location = (bus_x(f), bus_y(f), RZ)
        root.keyframe_insert("location", frame=f)


def to_bus(f, p, yaw):
    """Мировые положение и курс → координаты салона автобуса на кадре f (автобус повёрнут на 180°)."""
    bx, by = bus_x(f), bus_y(f)
    return Vector((-(p.x - bx), -(p.y - by), p.z - RZ)), yaw - math.pi


# ════════════════════════════ люди ════════════════════════════

def _objs_of(arm):
    return [o for o in bpy.data.objects if o is arm or o.parent is arm or o.find_armature() is arm]


def waiting_people(c):
    """Двое в павильоне спокойно ждут (тот же старт движения в S8 и S9)."""
    import actors
    import people
    out = {}
    for i, (v, pos, rz) in enumerate(((people.CROWD[6], (1.5, -0.75, 0.0), 0.25),
                                      (people.CROWD[2], (2.55, -1.15, 0.0), -0.35))):
        a, m = actors.make_actor(v, f"ждёт {i + 1}", c, вещи=False)
        a.location = pos
        a.rotation_euler = (0, 0, rz)
        actors.play(a, "idle", IDLE0 - 17 * i)
        out[f"wait{i}"] = (a, m)
    return out


def _bag_faces(mesh):
    idx = {i for i, m in enumerate(mesh.data.materials) if m and m.name.startswith("ранец")}
    return [p for p in mesh.data.polygons if p.material_index in idx]


def lap_bag(mesh, root, c):
    """Рюкзак героя на коленях: копия его же рюкзака (из позы покоя), стоит на бёдрах у живота.
    На спине рюкзак с кадра SWAP прячется маской — без пересечения со спинкой сиденья."""
    faces = _bag_faces(mesh)
    if not faces:
        return None
    vids = sorted({v for p in faces for v in p.vertices})
    remap = {v: i for i, v in enumerate(vids)}
    rot = Matrix.Rotation(-math.pi / 2, 3, "Z")             # лямками к животу (к −X салона)
    co = [rot @ mesh.data.vertices[v].co for v in vids]
    lo = Vector((min(p.x for p in co), min(p.y for p in co), min(p.z for p in co)))
    hi = Vector((max(p.x for p in co), max(p.y for p in co), max(p.z for p in co)))
    centre = (lo + hi) / 2
    me = bpy.data.meshes.new("рюкзак на коленях")
    me.from_pydata([tuple(p - centre) for p in co], [], [[remap[v] for v in p.vertices] for p in faces])
    mats = [mesh.data.materials[p.material_index] for p in faces[:1]]
    for m in mats:
        me.materials.append(m)
    o = bpy.data.objects.new("рюкзак на коленях", me)
    c.objects.link(o)
    o.parent = root
    h = hi.z - lo.z
    # бёдра сидящего героя на высоте ~1,27; живот — у x таза + 0,14
    o.location = (HERO_SEAT.x - 0.21 + 0.14 + (hi.x - lo.x) / 2 + 0.01, HERO_SEAT.y, 1.27 + h / 2)
    o.rotation_euler = (0.0, math.radians(-8.0), 0.0)        # чуть привалился к животу
    flows.key_hidden(o, [(KEY0, True), (SWAP, False)])
    # маска на герое: всё, кроме рюкзака
    vg = mesh.vertex_groups.new(name="без ранца")
    bag = set(vids)
    vg.add([v.index for v in mesh.data.vertices if v.index not in bag], 1.0, "REPLACE")
    mk = mesh.modifiers.new("Без рюкзака", "MASK")
    mk.vertex_group = "без ранца"
    for f, on in ((KEY0, False), (SWAP - 1, False), (SWAP, True)):
        mk.show_render = mk.show_viewport = on
        mk.keyframe_insert("show_render", frame=f)
        mk.keyframe_insert("show_viewport", frame=f)
    return o


def hero(root, c):
    """Герой: ждёт у бордюра, идёт к двери, поднимается, проходит по салону и садится у окна.
    Привязан к автобусу; путь покадрово. Возвращает (скелет, меш)."""
    import actors
    import people
    arm, mesh = actors.make_actor(people.HERO, "герой", c, вещи=False)
    arm.parent = root
    arm.matrix_parent_inverse = Matrix.Identity(4)
    people.set_expression(mesh, 0, KEY0)
    people.set_expression(mesh, 2, DOOR_OPEN)               # подошёл автобус со свободными местами
    act = actors.action_for(arm, "stairs_up")
    length = act.frame_range[1] - act.frame_range[0]
    speed = length / CLIMB_N
    actors.play(arm, "idle", IDLE0)
    actors.play(arm, "walking", WALK0, blend=5, end=CLIMB0 + 4)
    actors.play(arm, "stairs_up", CLIMB0, speed=speed, loop=False, blend=4)
    actors.play(arm, "walking", AISLE0, speed=1.2, blend=4, end=SIT0 + 8)
    actors.play(arm, "sitting", SIT0, blend=12)
    pb_w = Vector((X_STOP - PB_L.x, Y_STOP - PB_L.y, RZ + PB_L.z))
    off_end = actors.hips_offset(arm, "stairs_up", 1 + CLIMB_N * speed)
    yaw_w = -math.pi / 2                                    # лицом к дороге (−Y мира)
    for f in range(KEY0, F1 + 3):
        if f < CLIMB0:
            t = _ease((f - WALK0) / (CLIMB0 - WALK0))
            p_l, yaw_l = to_bus(f, HERO_SPOT.lerp(PA, t), yaw_w)
        elif f <= AISLE0:
            t = (f - CLIMB0) / CLIMB_N
            off = actors.hips_offset(arm, "stairs_up", 1 + (f - CLIMB0) * speed)
            p = PA.lerp(pb_w, t)
            p.z = PA.z + (pb_w.z - PA.z) * _ease(t * 1.15)
            p_l, yaw_l = to_bus(f, p - off, yaw_w)
        elif f < SIT0:
            t = (f - AISLE0) / AISLE_N
            p_l = PB_L.lerp(PC_L, min(1.0, t))
            w = min(1.0, (f - AISLE0) / 5.0)
            off_l = Vector((-off_end.x, -off_end.y, off_end.z))   # смещение таза в осях салона (поворот 180°)
            p_l = p_l - off_l * (1 - w)
            yaw_l = math.pi / 2 + (math.pi / 2) * _ease((f - AISLE0) / 6.0)
        else:
            t = _ease((f - SIT0) / SIT_N)
            p_l = PC_L.lerp(HERO_SEAT, t)
            yaw_l = math.pi - math.pi * t                   # поворот направо, через лицом к окну
        arm.location = p_l
        arm.rotation_euler = (0.0, 0.0, yaw_l + math.pi / 2)
        arm.keyframe_insert("location", frame=f)
        arm.keyframe_insert("rotation_euler", frame=f)
    lap_bag(mesh, root, c)
    log(f"герой: stairs_up {length:.0f} кадров ×{speed:.2f}, смещение таза в конце {tuple(round(v, 2) for v in off_end)}")
    return arm, mesh


# Сидящие пассажиры: занято 15 мест из 23, свободны 7 (видны с плана B) + место героя.
# Варианты без рюкзаков (рюкзак ушёл бы в спинку) и без розовых и красных шапок (чтобы не путать с героем).
def _passenger_list():
    import people
    L, R, B = bus.SEAT_ROWS_L, bus.SEAT_ROWS_R, bus.BENCH_Y
    yw, ya, yr = bus.SEAT_Y_L[1], bus.SEAT_Y_L[0], bus.SEAT_Y_R
    cr, dt = people.CROWD, people.DETAILED
    return [
        (dt[0], L[0], yw), (cr[3], L[1], yw), (cr[8], L[1], ya),
        (cr[1], L[4], yw), (cr[16], L[4], ya), (cr[17], L[5], ya), (cr[11], L[6], yw), (cr[6], L[6], ya),
        (cr[10], R[1], yr), (dt[2], R[3], yr), (cr[2], R[4], yr),
        (cr[1], bus.BENCH_X, B[0]), (cr[17], bus.BENCH_X, B[2]), (cr[10], bus.BENCH_X, B[3]), (cr[11], bus.BENCH_X, B[4]),
    ]
# свободны: левый 1,45 у прохода, весь левый ряд 0,01 (перед героем — с плана B его видно),
# левый −0,71 у прохода (рядом с героем), левый −2,15 у окна, правый 1,85 (перед дверью), правый −0,42,
# скамья −0,45.


def passengers(root, c):
    import actors
    rnd = random.Random(17)
    out = []
    for i, (v, x, y) in enumerate(_passenger_list()):
        a, m = actors.make_actor(v, f"пассажир {i + 1}", c, вещи=False)
        a.parent = root
        a.matrix_parent_inverse = Matrix.Identity(4)
        a.location = (x + SEAT_DX, y, bus.Z_FLOOR)
        a.rotation_euler = (0.0, 0.0, math.pi / 2 + math.radians(rnd.uniform(-7, 7)))
        actors.play(a, "sitting", IDLE0 - rnd.randrange(0, 28))
        out.append((a, m))
    fit_inside(root, out)
    return out


WALL_IN = bus.HW - bus.WALL - 0.03        # внутренняя грань борта с запасом 3 см


def _side_reach(root, mesh, frames):
    """Как далеко к борту (по |y| салона) заходит меш на этих кадрах."""
    sc = bpy.context.scene
    far = 0.0
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = mesh.evaluated_get(dg)
        me = ev.to_mesh()
        M = root.matrix_world.inverted() @ ev.matrix_world
        for v in me.vertices:
            p = M @ v.co
            if p.z > bus.Z_FLOOR + 0.05:
                far = max(far, abs(p.y))
        ev.to_mesh_clear()
    return far


def fit_inside(root, people_, frames=(740, 790, 830, 880)):
    """Пассажиры у окон не должны проходить сквозь борт: широких чуть сужаем (до 10 %),
    остаток сдвигаем к проходу. Проверка — по вершинам тел на нескольких кадрах."""
    sc = bpy.context.scene
    f0 = sc.frame_current
    for arm, mesh in people_:
        far = _side_reach(root, mesh, frames)
        if far <= WALL_IN:
            continue
        side = 1.0 if arm.location.y > 0 else -1.0
        arm.scale.x = 0.9                                   # ширина плеч (актёр смотрит вдоль своей −Y)
        far = _side_reach(root, mesh, frames)
        if far > WALL_IN:
            arm.location.y -= side * (far - WALL_IN)
        log(f"{arm.name}: сужен, сдвиг к проходу {max(0.0, far - WALL_IN) * 100:.0f} см")
    sc.frame_set(f0)


def populate(f_from=None):
    """Свободный ПАЗ с пассажирами, герой и двое ждущих. Одинаково в S8 и S9. Возвращает словарь."""
    import actors
    actors.load_actions()
    c = kit.coll("Люди S9")
    b = bus.build("ПАЗ свободный", crowded=False, route="45")
    animate_bus(b, KEY0, F1 + 2)
    bus.door_anim(b, DOOR_OPEN, DOOR_CLOSE, door="front", seconds=0.5)
    out = waiting_people(c)
    out["hero"] = hero(b, c)
    out["passengers"] = passengers(b, c)
    out["bus"] = b
    log(f"люди: пассажиров {len(out['passengers'])}")
    return out


# ════════════════════════════ свет: следы, огни набережной ════════════════════════════

TRAIL = 12.0        # длина светового следа, м


def trail_material(name, color, gain):
    m, nt, em = flows._additive(name)
    q = flows.N(nt)
    ck = flows._clock_node(nt)
    s, v = q.uv("uv")
    d = q.m("SUBTRACT", ck.outputs["хвост"], s)                       # расстояние позади автобуса
    k = q.m("SUBTRACT", 1.0, q.m("DIVIDE", d, TRAIL), clamp=True)
    I = q.m("MULTIPLY", q.m("POWER", k, 1.6), q.m("GREATER_THAN", d, 0.0))
    across = q.m("SUBTRACT", 1.0, q.m("ABSOLUTE", v), clamp=True)
    prof = q.m("ADD", q.m("MULTIPLY", q.m("POWER", across, 2.0), 0.5), q.m("GREATER_THAN", across, 0.7))
    em.inputs["Color"].default_value = (*color, 1.0)
    nt.links.new(q.m("MULTIPLY", q.m("MULTIPLY", I, prof), gain), em.inputs["Strength"])
    return m


def build_trails(root=None):
    """Световые следы за автобусом на плане D: ленты вдоль пути; видна только часть сразу за кормой."""
    c = kit.coll("Следы", parent=root)
    pts = [(bus_x(f), bus_y(f)) for f in range(CUT_D - 1, F1 + 40)]
    rear = -bus.X_REAR
    out = []
    for name, color, gain, lanes in (
            ("След красный", (1.0, 0.10, 0.03), 5.0, [(-0.95, 0.95, 0.09), (0.95, 0.95, 0.09)]),
            ("След оранжевый", flows.ORANGE, 1.5, [(-1.25, 0.06, 0.12), (1.25, 0.06, 0.12)])):
        S = flows._Strips()
        for off, z, hw in lanes:
            for i in range(len(pts) - 1):
                (ax, ay), (bx, by) = pts[i], pts[i + 1]
                sa, sb = X_STOP - ax + rear, X_STOP - bx + rear
                vertical = z > 0.5 and hw <= 0.12
                quad, uv = [], []
                for (x, y, s), sgn in (((ax, ay, sa), -1), ((bx, by, sb), -1), ((bx, by, sb), 1), ((ax, ay, sa), 1)):
                    quad.append((x, y + off, RZ + z + sgn * hw) if vertical else (x, y + off + sgn * hw, RZ + z))
                    uv.append((s, float(sgn)))
                S.quad(quad, uv, [(0.0, 0.0)] * 4, [(1.0, 1.0)] * 4)
        out.append(S.obj(name, trail_material(name, color, gain), c))
    return out


def build_garland(root=None):
    """Огни набережной для плана в салоне: тёплые шарики вдоль газона и редкие крупные огни дальше.
    В фокус не попадают (камера C фокусируется на лице) — за стеклом мягкие круги боке.
    Видны только на плане C."""
    c = kit.coll("Огни набережной", parent=root)
    rnd = random.Random(3)
    m = location.Mesh()

    def ball(p, r):
        n0 = len(m.v)
        rings, seg = 5, 10
        for i in range(rings + 1):
            a = math.pi * i / rings - math.pi / 2
            for j in range(seg):
                b = 2 * math.pi * j / seg
                m.v.append((p[0] + r * math.cos(a) * math.cos(b), p[1] + r * math.cos(a) * math.sin(b), p[2] + r * math.sin(a)))
        for i in range(rings):
            for j in range(seg):
                a0, a1 = n0 + i * seg + j, n0 + i * seg + (j + 1) % seg
                m.f.append((a0, a1, a1 + seg, a0 + seg))

    x = 6.0
    while x > -120.0:
        ball((x, location.block_s(x) + 0.3, 2.4), 0.08)
        x -= rnd.uniform(1.3, 2.1)
    for _ in range(110):
        x, y = rnd.uniform(-125, 5), rnd.uniform(12, 40)
        ball((x, y, location.ground_z(x, y) + rnd.uniform(2.0, 8.0)), rnd.uniform(0.10, 0.22))
    # южная сторона (за окнами левого борта): витрины и окна домов, фонари у тротуара
    for _ in range(140):
        x, y = rnd.uniform(-130, 10), rnd.uniform(location.KERB_S - 9.0, location.KERB_S - 2.0)
        ball((x, y, rnd.uniform(1.5, 9.0)), rnd.uniform(0.10, 0.24))
    o = m.obj("Гирлянда", location.flat("Гирлянда светится", (1, 0.7, 0.4), emit=(1.0, 0.6, 0.26), strength=30.0), c)
    o.visible_shadow = False
    flows.key_hidden(o, [(F0 - 2, True), (CUT_C, False), (CUT_D, True)])
    return o


def _bake_clock():
    t8 = flows.travel_s8(F0)

    def travel(f):
        return t8 + 1.1 * max(0, f - F0)

    def pulse(f):
        v = 0.0
        for b in BEATS:
            if f >= b:
                v = max(v, 0.6 * math.exp(-(f - b) / 4.5))
        return v

    def band(f):
        last = max([b for b in BEATS if b <= f], default=None)
        return -1000.0 if last is None else (f - last) * 16.0 - 20.0

    def bright(f):                                   # 0,2 как в конце S8, затем гаснет: нижняя треть финала тихая
        return 0.2 * (1 - _ease((f - CUT_B) / 20.0))

    a, b = F0 - 2, F1 + 2
    flows.bake("ход", travel, a, b)
    flows.bake("охват", lambda f: 6000.0, a, b)
    flows.bake("город", lambda f: 1.0e6, a, b)
    flows.bake("пульс", pulse, a, b)
    flows.bake("доля", band, a, b)
    flows.bake("яркость", bright, a, b)
    flows.bake("кольцо", lambda f: 0.0, a, b)
    flows.bake("сила", lambda f: 0.0, a, b)
    flows.bake("маяк", lambda f: 0.0, a, b)
    flows.bake("фон", lambda f: 0.0, a, b)
    flows.bake("хвост", bus_path, a, b)


# ════════════════════════════ камеры ════════════════════════════

def cam_a(t):
    """План A (от бордюра): (положение, цель, линза) при t = 0..1 на 728–757. S8 приземляется в cam_a(0)."""
    e = _ease(t)
    loc = (-9.9 + 0.9 * e, KN + 0.42 - 0.1 * e, 0.42 + 0.16 * e)
    look = (-2.0 - 1.2 * e, KN - 0.9 + 0.3 * e, 1.25 + 0.15 * e)
    return loc, look, 17.0 + 1.5 * e


def _local_cam(name, root, c, lens):
    cam = kit.camera(name, (0, 0, 0), (0, -1, 0), lens=lens, c=c)
    cam.parent = root
    cam.data.clip_start = 0.03
    return cam


def _key_local(cam, f, loc, look, lens):
    cam.location = loc
    d = Vector(look) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)
    cam.data.keyframe_insert("lens", frame=f)


CAB_LOC = Vector((2.26, -0.10, 2.47))              # под потолком над кабиной водителя
FAR_LOOK = Vector((-1350.0, 470.0, 0.0))            # 19° правее дороги: слева уходит автобус, правее центра собор и стадион


def cameras(root_bus, root=None):
    c = kit.coll("Камеры S9–S10", parent=root)
    A = kit.camera("S9-A бордюр", (0, 0, 1), (0, 0, 0), lens=17.0, c=c)
    B = _local_cam("S9-B над кабиной", root_bus, c, 14.0)
    C = _local_cam("S9-C у окна", root_bus, c, 35.0)
    D = kit.camera("S9-D к Стрелке", (0, 0, 1), (0, 0, 0), lens=35.0, c=c)
    A.data.clip_start, A.data.clip_end = 0.05, 6000.0
    D.data.clip_start, D.data.clip_end = 0.1, 9000.0
    # A. С тротуара у бордюра, почти от земли: автобус накатывает, фары в снегу. Без тряски.
    for f in range(F0 - 1, CUT_B + 1):
        loc, look, lens = cam_a((f - F0) / (CUT_B - F0))
        flows._key_cam(A, f, loc, look, lens)
    # B. Над кабиной водителя, назад и вниз: проход, люди, свободные места; медленно ведём героя.
    seat_head = Vector((HERO_SEAT.x - 0.21, HERO_SEAT.y - 0.05, 1.55))
    for f in range(CUT_B - 1, CUT_C + 1):
        t = _ease((f - CUT_B) / (CUT_C - CUT_B))
        k = _ease((f - 782) / 21.0)                       # когда герой у своего ряда — плавный наезд на него
        look = Vector((-2.0, -0.55, 0.72)).lerp(Vector((-2.2, -0.05, 0.72)), t).lerp(seat_head, 0.55 * k)
        _key_local(B, f, CAB_LOC + Vector((-0.06 * t, 0.0, 0.0)), look, 14.0 + 7.0 * k)
    # C. В салоне у окна: лицо героя, медленный наезд; фокус на лице — огни за стеклом размыты.
    head = Vector((HERO_SEAT.x - 0.21, HERO_SEAT.y - 0.01, 1.82))
    foc = bpy.data.objects.new("фокус на герое", None)
    c.objects.link(foc)
    foc.parent = root_bus
    foc.location = head
    C.data.dof.use_dof = True
    C.data.dof.focus_object = foc
    C.data.dof.aperture_fstop = 1.4
    C.data.dof.aperture_blades = 0
    for f in range(CUT_C - 1, CUT_D + 1):
        t = _ease((f - CUT_C) / (CUT_D - CUT_C))
        l0 = Vector((0.12, 0.30, 1.98))                  # над свободным рядом впереди героя
        loc = l0 + (head - l0) * (0.08 * t)
        _key_local(C, f, loc, head + Vector((0.0, 0.0, 0.02)), 30.0 + 2.0 * t)
    # D + S10. С дороги вслед: автобус уходит к Стрелке, камера плавно поднимается.
    for f in range(CUT_D - 1, F1 + 2):
        t = (f - CUT_D) / (F1 - CUT_D)
        e = _ease(t)
        loc = Vector((-21.0 - 5.0 * e, LANE_Y - 1.4 + 0.3 * e, 1.7 + 1.8 * e))
        look = Vector((FAR_LOOK.x, FAR_LOOK.y, 34.0 + 10.0 * e))      # горизонт чуть ниже середины кадра
        flows._key_cam(D, f, tuple(loc), tuple(look), 35.0 + 3.0 * e)
    return {"A": A, "B": B, "C": C, "D": D}


def cam_for(cams):
    def pick(f):
        if f < CUT_B:
            return cams["A"]
        if f < CUT_C:
            return cams["B"]
        if f < CUT_D:
            return cams["C"]
        return cams["D"]
    return pick


# ════════════════════════════ сборка ════════════════════════════

def build():
    sc = kit.setup(preview=True)
    sc.frame_start, sc.frame_end = F0, F1
    root = location.build(crowd=False)
    flows.hide_far_bank()
    try:
        sc.eevee.volumetric_end = 500.0
        sc.eevee.bokeh_max_size = 100.0
    except Exception as e:  # noqa: BLE001
        log(f"eevee: {e}")
    # дымка как в конце S8; на плане D реже — иначе Стрелку за 1,5 км не видно
    flows.fog_keys([(F0 - 2, 0.003), (CUT_D - 1, 0.003), (CUT_D, 0.0009), (F1 + 2, 0.0009)])
    sc.view_settings.exposure = 0.25                       # после запуска картинка светлее и теплее
    for e in getattr(location, "ERRORS", []):
        log("локация: " + e)
    flows.city(root)
    flows.build_flows(main_beam=False)
    _bake_clock()
    build_trails()
    build_garland()

    who = populate()
    b = who["bus"]
    c = bpy.data.collections["Люди S9"]
    # мягкий тёплый свет на лицо героя в плане C
    d = bpy.data.lights.new("Свет на героя", "POINT")
    d.color, d.shadow_soft_size = (1.0, 0.74, 0.5), 0.35
    key = bpy.data.objects.new("Свет на героя", d)
    c.objects.link(key)
    key.parent = b
    key.location = (0.25, -0.45, 2.2)
    for f, e in ((CUT_C - 1, 0.0), (CUT_C, 8.0), (CUT_D - 1, 8.0), (CUT_D, 0.0)):
        d.energy = e
        d.keyframe_insert("energy", frame=f)

    cams = cameras(b)
    flows.glow(strength=0.55, threshold=2.0)
    flows.markers([(F0, cams["A"]), (CUT_B, cams["B"]), (CUT_C, cams["C"]), (CUT_D, cams["D"])])
    sc.camera = cams["A"]
    return cams


def render_draft(cams, frames=None, folder=None):
    flows.LOG = LOG
    with kit.gpu_slot("Город S9-S10"):
        flows.render_range(F0, F1, cam_for(cams), frames=frames, folder=folder)


def main():
    import traceback
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("", encoding="utf-8")
    flows.LOG = LOG
    done = LOG.with_name("ride_done.txt")
    if done.exists():
        done.unlink()
    try:
        t0 = time.time()
        cams = build()
        log(f"сборка {time.time() - t0:.1f} с; склейки {F0}, {CUT_B}, {CUT_C}, {CUT_D}, S10 {F10}")
        if "--nosave" not in args:
            bpy.ops.wm.save_as_mainfile(filepath=str(kit.OUT / "ride.blend"))
        test = [a for a in args if a.startswith("--test=")]
        if test:
            render_draft(cams, frames=[int(x) for x in test[0].split("=")[1].split(",")],
                         folder=kit.OUT / "check" / "ride")
        elif "--norender" not in args:
            part = [a for a in args if a.startswith("--frames=")]
            if part:
                a0, a1 = (int(x) for x in part[0].split("=")[1].split("-"))
                render_draft(cams, frames=range(a0, a1 + 1))
            else:
                render_draft(cams)
            flows.sheet(F0, F1, flows.DRAFT / "sheet_S9-S10.jpg")
        log("OK")
    except Exception:  # noqa: BLE001
        log(traceback.format_exc())
    done.write_text("done", encoding="utf-8")


if __name__ == "__main__":
    main()
