"""Сцены S1a–S4 промо-ролика (кадры 0–364): дорожка к остановке, герой ждёт, переполненный ПАЗ,
попытка влезть, двери закрываются, автобус уходит без героя.

    import street
    st = street.build()            # локация + 2 автобуса + люди + камеры + маркеры; возвращает словарь
    street.render(0, 364)          # черновик 960×540 в out/draft/frames/####.png

Запуск через лаунчер Blender (лог — out/check/street/_log.txt, конец работы — файл _done):
    blender-launcher.exe -b --python street.py -- --build              собрать и сохранить out/street.blend
    blender-launcher.exe -b --python street.py -- --render 0 364       черновик из out/street.blend
    blender-launcher.exe -b --python street.py -- --test 30,90,150     пробные кадры в out/check/street/
    python street.py --sheet                                           раскадровка out/draft/sheet_S1-S4.jpg

Время сцен — только из timing.py. Каждый план — своя камера, переключение — маркерами (склейки на долях такта).
Оси мира: X вдоль набережной, Y к Волге, Z вверх; автобус едет на −X, двери смотрят на +Y.
Актёр при нулевом повороте смотрит в −Y (на дорогу); поворот +θ вокруг Z — взгляд (sin θ, −cos θ).

Планы:
  S1a   0–60   низкий пролёт по красной плитке вдоль набережной к остановке; герой идёт впереди с телефоном
  S1b  61–121  герой ждёт у бордюра: смотрит в телефон, поглядывает на дорогу, откуда придёт автобус
  S2a 122–181  от бордюра, сугроб на первом плане: подходит ПАЗ, колёса крутятся, слякоть
  A   182–212  снаружи из-за плеча героя: двери открываются — в проёме стена спин
  B   213–273  изнутри поверх плеч: герой встаёт на ступеньку, упирается в спины, его выдавливают, двери закрываются
  D   274–303  снаружи сквозь стекло двери: прижатые к стеклу люди, профиль героя, ПАЗ трогается
  S4  304–364  низко сзади: красные огни уходят, мимо проносится второй ПАЗ; общий план: герой расстроен
"""
import math
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import timing as T  # noqa: E402

try:
    import bpy
    from mathutils import Matrix, Quaternion, Vector
except ImportError:          # python street.py --sheet работает без Blender
    bpy = None

OUT = HERE / "out"
DRAFT = OUT / "draft" / "frames"
CHECK = OUT / "check" / "street"
BLEND = OUT / "street.blend"
SHEET = OUT / "draft" / "sheet_S1-S4.jpg"

CODES = ("S1a", "S1b", "S2a", "S2b", "S3", "S4")
F = {c: T.frames(c) for c in CODES}                       # (первый, последний) кадр сцены
F0, F1 = F["S1a"][0], F["S4"][1]
BEATS = [T.frame(T.bar(n) + k * T.PERIOD) for n in range(0, 7) for k in range(4)]


def beat_after(f):
    return min(b for b in BEATS if b >= f)


CUT_A = F["S2b"][0]                                       # снаружи: двери открываются
CUT_B = beat_after(F["S2b"][0] + 25)                      # изнутри поверх плеч (доля такта)
CUT_D = beat_after(F["S3"][0] + 25)                       # снаружи сквозь стекло двери
CUT_S4 = T.frame(T.bar(5) + 2 * T.PERIOD)                 # внутри S4: низко сзади → общий план

# ---------------------------------------------------------------- расписание (кадры)
BRAKE0, STOP = F["S2a"][0] + 10, F["S2a"][1] - 5          # ПАЗ тормозит и встаёт
V_BUS = 11.0 / T.FPS                                      # скорость подхода, м/кадр
DOOR_OPEN = CUT_A + 2                                     # двери открываются (18 кадров)
WALK0 = CUT_B - 8                                         # герой шагает к двери
STAIR0 = CUT_B - 1                                        # ставит ногу на ступеньку (stairs_up)
LAND = STAIR0 + 6                                         # нога встала на ступеньку
PUSH0 = STAIR0 + 4                                        # упирается в спины
JOLT = PUSH0 + 12                                         # самый сильный упор: толчок камеры
BACK0 = PUSH0 + 21                                        # выдавили: сходит со ступеньки
DOOR_CLOSE = BACK0 + 13                                   # двери закрываются перед лицом
PRESS0 = DOOR_CLOSE + 18                                  # толпа прижимается к закрытой двери
DEPART = CUT_D + 16                                       # ПАЗ трогается
ACC = 2.2 / T.FPS ** 2                                    # разгон, м/кадр²
V_BUS2 = 12.5 / T.FPS                                     # второй ПАЗ идёт без остановки
PASS2 = F["S4"][0] + 8                                    # кадр, когда второй ПАЗ равняется с камерой
WALK_SPEED = 1.4                                          # скорость проигрывания walk_texting
PHONE_OFF = F["S2a"][0] + 32                              # телефон убран в карман
SAD = F["S4"][0] + 14                                     # жест disappointed (кончается до конца S4)
OVER = -0.02                                              # борт стоящего ПАЗа в 2 см от грани бордюра, м
DOOR_C = None                                             # середина передней двери в осях автобуса
CAM_B = None                                              # камера B в осях автобуса (поверх плеч у двери)
HX_END = 10.0                                             # где герой в конце S1a (x)
HERO_DOOR_YAW = 0.0                                       # в дверь лезет прямо (руки — в проём, по IK)
HERO_YAW = 30.0                                           # пока ждёт, стоит вполоборота к дороге на восток


def A(n):
    """Кадр движения Mixamo по замеру (замер считал от 0, действие — от 1)."""
    return n + 1


def sm(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    return sm((f - a) / float(b - a))


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def keys_lerp(f, keys):
    """Плавная интерполяция по ключам [(кадр, значение-кортеж)]."""
    if f <= keys[0][0]:
        return keys[0][1]
    for (fa, va), (fb, vb) in zip(keys, keys[1:]):
        if f <= fb:
            return lerp(va, vb, sm((f - fa) / float(fb - fa)))
    return keys[-1][1]


def jolt(f, f0, amp, n=7):
    """Короткий затухающий толчок (только как реакция на событие)."""
    if not f0 <= f < f0 + n:
        return (0.0, 0.0, 0.0)
    t = (f - f0) / float(n)
    e = amp * (1 - t) ** 2
    return (e * math.sin(t * 19.0), 0.4 * e * math.sin(t * 23.0 + 1.0), e * math.cos(t * 17.0))


# ---------------------------------------------------------------- геометрия места (заполняется в build)
G = {}


def _geo():
    global DOOR_C, CAM_B
    import bus
    import location
    A_ = location.ANCHORS
    DOOR_C = sum(bus.DOOR_X["front"]) / 2
    CAM_B = (DOOR_C + 0.12, -0.26, 2.30)
    kerb = A_["kerb_line"][0][1]
    G.update(kerb=kerb, road_z=A_["road_z"], lane_w=location.LANE_W,
             bx=A_["bus_door"][0] + DOOR_C,                      # корень стоящего автобуса
             by=kerb + OVER - bus.HW, bz=A_["road_z"])
    G["dx"] = G["bx"] - DOOR_C                                    # середина передней двери, мир
    G["by2"] = A_["bus_lane_y"] - location.LANE_W                 # вторая полоса
    G["hero_spot"] = A_["hero_spot"]
    return G


def b2w(p, rootx=None):
    """Точка в осях автобуса → мир (автобус развёрнут на 180°: едет на −X)."""
    rx = G["bx"] if rootx is None else rootx
    return (rx - p[0], G["by"] - p[1], G["bz"] + p[2])


def w2b(p):
    return (G["bx"] - p[0], G["by"] - p[1], p[2] - G["bz"])


def bus_x(f):
    """Корень первого ПАЗа по кадрам: подход, торможение до STOP, стоянка, с DEPART уходит."""
    if f >= DEPART:
        return G["bx"] - 0.5 * ACC * (f - DEPART) ** 2
    if f >= STOP:
        return G["bx"]
    n = STOP - BRAKE0
    if f >= BRAKE0:
        k = (STOP - f) / n
        return G["bx"] + 0.5 * V_BUS * n * k * k
    return G["bx"] + 0.5 * V_BUS * n + V_BUS * (BRAKE0 - f)


def bus_pitch(f):
    """Клевок носом при торможении и отдача после остановки."""
    if BRAKE0 <= f < STOP:
        return 0.014 * math.sin(math.pi * min(1.0, (f - BRAKE0) / 8.0) / 2)
    if STOP <= f < STOP + 14:
        t = (f - STOP) / 14.0
        return 0.014 * math.cos(t * math.pi * 1.5) * (1 - t)
    if f >= DEPART:
        return -0.006 * ramp(f, DEPART, DEPART + 8)
    return 0.0


def bus2_x(f):
    return 8.5 + 3.05 - V_BUS2 * (f - PASS2)


# ---------------------------------------------------------------- земля под ногами
_BVH = {}


def ground_init():
    """BVH поверхностей локации (без снегопада и дымки) — для высоты земли под людьми и камерой."""
    import bmesh
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    loc = bpy.data.collections.get("Локация")
    objs = loc.all_objects if loc else bpy.data.objects
    for o in objs:
        if o.type != "MESH" or o.display_type == "WIRE":
            continue
        if any(s in o.name for s in ("Снегопад", "Снежинк", "Дымка", "Снег падающий")):
            continue
        if o.dimensions.z > 30 or o.matrix_world.translation.z > 6:
            continue
        me = o.evaluated_get(dg).to_mesh()
        me.transform(o.matrix_world)
        bm.from_mesh(me)
        o.evaluated_get(dg).to_mesh_clear()
    _BVH["t"] = BVHTree.FromBMesh(bm)
    bm.free()


def ground(x, y, top=1.0):
    """Высота опоры в точке: первое попадание луча сверху вниз (с высоты top над нулём)."""
    t = _BVH.get("t")
    if t is None:
        return 0.0
    hit = t.ray_cast(Vector((x, y, top)), Vector((0, 0, -1)), 12.0)
    return hit[0].z if hit[0] is not None else 0.0


# ---------------------------------------------------------------- NLA: куски действий и надстройки
LEGS = ("Hips", "UpLeg", "Leg", "Foot", "ToeBase", "Toe_End")


def upper_action(arm, name):
    """Копия действия только для верха тела (таз и ноги вычищены): ноги ведёт другое действие."""
    import actors
    key = f"{name}_верх@{arm.get('база', 'hero')}"
    if key in bpy.data.actions:
        return bpy.data.actions[key]
    a = actors.action_for(arm, name).copy()
    a.name = key
    fcs = actors._кривые(a)
    for fc in list(fcs):
        bone = fc.data_path.split('"')[1] if '"' in fc.data_path else ""
        if any(bone.endswith(s) for s in LEGS):
            fcs.remove(fc)
    return a


def play_cut(arm, action, start, a0, a1, speed=1.0, blend=6, reverse=False):
    """Кусок действия [a0, a1] с кадра start; после него поза замирает, пока её не перекроет следующее."""
    import actors
    act = action if not isinstance(action, str) else actors.action_for(arm, action)
    ad = arm.animation_data or arm.animation_data_create()
    first = len(ad.nla_tracks) == 0
    tr = ad.nla_tracks.new()
    tr.name = f"{len(ad.nla_tracks):02d} {act.name}"
    st = tr.strips.new(act.name, int(round(start)), act)
    if hasattr(st, "action_slot") and act.slots:
        st.action_slot = act.slots[0]
    st.blend_type = "REPLACE"
    st.use_auto_blend = False
    st.action_frame_start, st.action_frame_end = a0, a1
    st.scale = 1.0 / speed
    st.frame_start = start
    st.frame_end = start + (a1 - a0) / speed
    st.use_reverse = reverse
    st.extrapolation = "HOLD" if first else "HOLD_FORWARD"
    st.blend_in = 0 if first else min(float(blend), (a1 - a0) / speed)
    return st


def _local_axis(arm, bone, axis):
    """Ось в осях скелета → ось в осях покоя кости."""
    b = arm.data.bones[bone]
    return (b.matrix_local.to_3x3().inverted() @ Vector(axis)).normalized()


def look_layer(arm, keys, name="взгляд", neck=0.35):
    """Надстройка поверх движений (NLA COMBINE): поворот головы. keys = [(кадр, рыскание°, кивок°)].
    Рыскание + — голова к +X скелета (влево от лица, смотрящего в −Y); кивок + — голова вниз."""
    import actors
    P = actors.P
    bones = {P + "Head": 1.0 - neck, P + "Neck": neck}
    out = {}
    for bn, share in bones.items():
        yaw_ax = _local_axis(arm, bn, (0, 0, 1))
        nod_ax = _local_axis(arm, bn, (1, 0, 0))
        out[bn] = [(f, Quaternion(yaw_ax, math.radians(y * share)) @ Quaternion(nod_ax, math.radians(p * share)))
                   for f, y, p in keys]
    return add_layer(arm, name, out)


def add_layer(arm, name, bone_keys):
    """Действие с ключами вращения костей кладётся верхней NLA-дорожкой в режиме COMBINE
    (вращение умножается на то, что дали движения ниже)."""
    act = bpy.data.actions.new(f"{name}@{arm.name}")
    act.use_fake_user = True
    slot = act.slots.new(id_type="OBJECT", name=arm.name)
    layer = act.layers.new("слой")
    strip = layer.strips.new(type="KEYFRAME")
    cb = strip.channelbag(slot, ensure=True)
    f_lo, f_hi = 1e9, -1e9
    for bn, kl in bone_keys.items():
        path = f'pose.bones["{bn}"].rotation_quaternion'
        for i in range(4):
            fc = cb.fcurves.new(path, index=i)
            for f, q in kl:
                fc.keyframe_points.insert(f, q[i], options={"FAST"})
                f_lo, f_hi = min(f_lo, f), max(f_hi, f)
            fc.update()
    ad = arm.animation_data or arm.animation_data_create()
    tr = ad.nla_tracks.new()
    tr.name = f"{len(ad.nla_tracks):02d} {name}"
    st = tr.strips.new(name, int(f_lo), act)
    if hasattr(st, "action_slot"):
        st.action_slot = act.slots[0]
    st.blend_type = "COMBINE"
    st.extrapolation = "NOTHING"
    return st


def strip_influence(st, keys):
    st.use_animated_influence = True
    for f, v in keys:
        st.influence = v
        st.keyframe_insert("influence", frame=f)


# ---------------------------------------------------------------- ступни: корень по опорной ноге
def foot_lock(arm, frames, rot_fn):
    """Смещение корня по кадрам так, чтобы опорная (нижняя) ступня не скользила.
    Возвращает {кадр: (dx, dy)} от первого кадра и {кадр: (L, R)} — ступни относительно корня в мире."""
    import actors
    sc = bpy.context.scene
    P = actors.P
    rel = {}
    for f in frames:
        arm.location = (0.0, 0.0, 0.0)
        arm.rotation_euler = (0.0, 0.0, rot_fn(f))
        sc.frame_set(f)
        M = arm.matrix_world
        rel[f] = tuple((M @ arm.pose.bones[P + b].head).copy() for b in ("LeftFoot", "RightFoot"))
    disp = {frames[0]: (0.0, 0.0)}
    x = y = 0.0
    for fa, fb in zip(frames, frames[1:]):
        la, ra = rel[fa]
        i = 0 if la.z <= ra.z else 1                      # опорная — та, что ниже
        pa, pb = rel[fa][i], rel[fb][i]
        x += pa.x - pb.x
        y += pa.y - pb.y
        disp[fb] = (x, y)
    return disp, rel


# ---------------------------------------------------------------- герой
def hero_rot(f):
    if f <= F["S1a"][1]:
        return math.radians(-90.0)                       # идёт по плитке на запад
    r = ramp(f, WALK0 - 6, WALK0 + 6)
    return math.radians(HERO_YAW * (1.0 - r) + HERO_DOOR_YAW * r)


def build_hero(c, log):
    import actors
    import location
    import people
    arm, mesh = actors.make_actor(people.HERO, "Герой", c)
    # S1a: идёт по плитке, смотрит в телефон
    actors.play(arm, "walk_texting", -30, speed=WALK_SPEED, loop=True, end=F["S1b"][0] + 10)
    # S1b–S2a: ждёт у бордюра с телефоном (две руки у груди, экран к лицу)
    play_cut(arm, "texting_standing", F["S1b"][0], A(48), A(48) + (PHONE_OFF + 10 - F["S1b"][0]), blend=1)
    actors.play(arm, "idle", PHONE_OFF - 4, speed=1.0, loop=True, blend=10, end=F1 + 40)
    # A/B: шаг к двери, нога на ступеньку, упор в спины, выдавили, отступил
    play_cut(arm, "walking", WALK0, A(1), A(9), speed=1.0, blend=5)
    play_cut(arm, "stairs_up", STAIR0, A(0), A(9), speed=1.0, blend=5)
    push = play_cut(arm, upper_action(arm, "push"), PUSH0, A(40), A(80), speed=1.0, blend=6)
    strip_influence(push, [(PUSH0, 0.0), (PUSH0 + 6, 0.40), (JOLT - 2, 0.50), (JOLT + 3, 0.40), (BACK0 - 3, 0.46),
                           (BACK0 + 2, 0.0)])
    play_cut(arm, "stairs_up", BACK0, A(0), A(9), speed=1.5, blend=3, reverse=True)
    play_cut(arm, "walking", BACK0 + 6, A(2), A(8), speed=1.3, blend=3, reverse=True)
    actors.play(arm, "idle", BACK0 + 11, speed=1.0, loop=True, blend=6, end=F1 + 40)
    play_cut(arm, "walking", PRESS0 + 3, A(2), A(8), speed=1.1, blend=4, reverse=True)   # ещё шаг назад от борта
    actors.play(arm, "idle", PRESS0 + 9, speed=1.0, loop=True, blend=6, end=F1 + 40)
    # S4: смотрит вслед, расстроен (жест кончается до конца S4)
    sad = play_cut(arm, "disappointed", SAD, A(6), A(72), speed=1.5, blend=8)
    log(f"герой: disappointed {sad.frame_start:.0f}–{sad.frame_end:.0f} (S4 до {F1})")
    # голова: поглядывает на дорогу, слышит автобус, провожает его взглядом
    s1b = F["S1b"][0]
    look_layer(arm, [(F0 - 1, 0, 0), (s1b + 20, 0, 0), (s1b + 29, 62, -16), (s1b + 44, 66, -14), (s1b + 53, 0, 0),
                     (F["S2a"][0] + 10, 0, 0), (F["S2a"][0] + 18, 58, -14), (F["S2a"][0] + 38, 40, -6),
                     (STOP, -20, 4), (CUT_A + 8, -28, 6),
                     (WALK0 - 4, -28, 6), (WALK0 + 6, 0, 0),
                     (PUSH0 + 2, 0, 0), (PUSH0 + 8, 6, -24), (BACK0, 6, -20), (BACK0 + 8, 0, -6),
                     (DOOR_CLOSE + 10, 0, 0), (DEPART + 6, -18, 0),
                     (F["S4"][0] + 4, -42, -4), (SAD + 6, -30, 6), (SAD + 30, -10, 10), (F1 + 1, -10, 8)])
    # плечи подняты от холода, пока ждёт
    P = actors.P
    sh = {}
    for side, sgn in (("Left", 1), ("Right", -1)):
        bn = P + side + "Shoulder"
        b = arm.data.bones[bn]
        d = (b.tail_local - b.head_local).normalized()
        ax = d.cross(Vector((0, 0, 1))).normalized()
        q = Quaternion(_local_axis(arm, bn, ax), math.radians(9.0))
        sh[bn] = [(F0 - 1, q), (PHONE_OFF, q), (PHONE_OFF + 12, Quaternion()), (F1 + 1, Quaternion())]
    add_layer(arm, "зябко", sh)

    # корень: S1a — по плитке, с S1b — по опорной ноге от места ожидания
    fr_a = list(range(F0 - 1, F["S1a"][1] + 2))
    da, _ = foot_lock(arm, fr_a, hero_rot)
    fr_b = list(range(F["S1b"][0], F1 + 2))
    db, rel = foot_lock(arm, fr_b, hero_rot)
    k, dx = G["kerb"], G["dx"]
    # правая ступня встаёт на ступеньку в 9 см за кромкой бордюра (борт нависает на OVER)
    tgt = (dx - 0.04, k - 0.10)
    r = rel[LAND + 2][1]
    W = (tgt[0] - db[LAND + 2][0] - r.x, tgt[1] - db[LAND + 2][1] - r.y)
    l_land = rel[LAND + 2][0]
    log(f"герой ждёт в ({W[0]:.2f}, {W[1] - k:+.2f} от бордюра); на ступеньке: левая ступня "
        f"{W[1] + db[LAND + 2][1] + l_land.y - k:+.2f} от бордюра, правая {tgt[1] - k:+.2f}, z правой {r.z:.2f}")
    G["hero_wait"] = W
    path = {}
    x0 = HX_END - da[F["S1a"][1]][0]
    for f in fr_a:
        x = x0 + da[f][0]
        y = location.tile_s(x) + 1.35
        path[f] = (x, y, ground(x, y))
    for f in fr_b:
        x, y = W[0] + db[f][0], W[1] + db[f][1]
        path[f] = (x, y, ground(x, y))
    for f, p in path.items():
        arm.location = p
        arm.rotation_euler = (0.0, 0.0, hero_rot(f))
        arm.keyframe_insert("location", frame=f)
        arm.keyframe_insert("rotation_euler", frame=f)
    _constant_at(arm, F["S1a"][1])                    # склейка S1a → S1b: герой уже у остановки
    G["hero_path"] = path
    people.set_expression(mesh, 0, frame=F0)
    people.set_expression(mesh, 1, frame=BACK0 + 2)  # расстроен — с момента, как выдавили
    return arm, mesh


def _constant_at(obj, f):
    import actors
    try:
        for fc in actors._кривые(obj.animation_data.action):
            for kp in fc.keyframe_points:
                if abs(kp.co[0] - f) < 0.5:
                    kp.interpolation = "CONSTANT"
    except Exception:  # noqa: BLE001
        pass


def hero_at(f):
    p = G["hero_path"]
    return p[min(max(f, min(p)), max(p))]


# ---------------------------------------------------------------- телефон: экраном к лицу
def fix_phones(actors_list, f0, f1, log):
    """Телефон снимается с кости и каждый кадр ставится между кистями (или в правую ладонь),
    экраном к глазам. После f1 — убран (масштаб 0). Свет экрана на лицо — дочерний точечный."""
    import actors
    sc = bpy.context.scene
    P = actors.P
    jobs = []
    for arm in actors_list:
        for nm in arm.get("вещи", []):
            ph = bpy.data.objects.get(nm)
            if ph and nm.endswith("телефон"):
                mw = ph.matrix_world.copy()
                ph.parent = None
                ph.matrix_world = mw
                ph.rotation_mode = "QUATERNION"
                jobs.append((arm, ph))
    if not jobs:
        return
    keys = {ph: [] for _, ph in jobs}
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        for arm, ph in jobs:
            M = arm.matrix_world
            pb = arm.pose.bones

            def palm(side):
                h = M @ pb[P + side + "Hand"].head
                t = M @ pb[P + side + "HandMiddle1"].head if (P + side + "HandMiddle1") in pb else M @ pb[P + side + "Hand"].tail
                return h + (t - h) * 0.75, (t - h).normalized()
            rp, rd = palm("Right")
            lp, _ = palm("Left")
            pos = (rp + lp) / 2 if (rp - lp).length < 0.30 else rp
            hd = pb[P + "Head"]
            Mh = M @ hd.matrix
            up_h = (Mh.to_3x3() @ Vector((0, 1, 0))).normalized()
            fw_h = (Mh.to_3x3() @ Vector((0, 0, 1))).normalized()
            eye = Mh.translation + up_h * 0.09 + fw_h * 0.06
            n = (eye - pos).normalized()
            upv = Vector((0, 0, 1))
            if abs(n.dot(upv)) > 0.85:
                upv = fw_h
            up_s = (upv - n * n.dot(upv)).normalized()
            Yo = -n                                  # экран смотрит в −Y телефона
            Zo = up_s
            Xo = Yo.cross(Zo).normalized()
            R = Matrix((Xo, Yo, Zo)).transposed()
            keys[ph].append((f, pos.copy(), R.to_quaternion()))
    for ph, kl in keys.items():
        prev = None
        for f, pos, q in kl:
            if prev is not None and q.dot(prev) < 0:
                q.negate()
            prev = q
            ph.location = pos
            ph.rotation_quaternion = q
            ph.scale = (1, 1, 1)
            ph.keyframe_insert("location", frame=f)
            ph.keyframe_insert("rotation_quaternion", frame=f)
            ph.keyframe_insert("scale", frame=f)
        ph.scale = (0, 0, 0)
        ph.keyframe_insert("scale", frame=f1 + 1)
        _constant_scale(ph)
    log(f"телефоны: {len(jobs)} шт., экраном к глазам на кадрах {f0}–{f1}")
    return [ph for _, ph in jobs]


def _constant_scale(obj):
    import actors
    for fc in actors._кривые(obj.animation_data.action):
        if fc.data_path == "scale":
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def phone_light(ph, c, until):
    ld = bpy.data.lights.new("Свет телефона", "POINT")
    ld.energy, ld.color, ld.shadow_soft_size = 1.9, (0.72, 0.85, 1.0), 0.04
    ld.use_shadow = False
    lo = bpy.data.objects.new("Свет телефона", ld)
    c.objects.link(lo)
    lo.parent = ph
    lo.location = (0.0, -0.11, 0.07)
    ld.keyframe_insert("energy", frame=until)
    ld.energy = 0.0
    ld.keyframe_insert("energy", frame=until + 1)
    # экран светится сам (материал экрана общий у всех телефонов — только в этой сцене)
    for slot in ph.material_slots:
        m = slot.material
        if m and "экран" in m.name and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.bl_idname == "ShaderNodeBsdfPrincipled":
                    n.inputs["Emission Color"].default_value = (0.55, 0.75, 1.0, 1.0)
                    n.inputs["Emission Strength"].default_value = 2.2


# ---------------------------------------------------------------- толпа на остановке
CROWD_SPOTS = [   # (вариант CROWD, x от двери, y от бордюра, поворот°, действие, скорость)
    (0, 1.5, 2.05, 30, "idle", 1.0), (5, 2.6, 2.25, 15, "texting_standing", 1.1),
    (3, 4.1, 2.1, 40, "old_man_idle", 1.0), (10, 5.2, 2.25, 55, "idle", 0.85),
    (6, 0.7, 1.75, 20, "look_around", 0.8), (1, 3.5, 1.55, 50, "idle", 1.15),
    (16, 5.5, 1.15, 62, "texting_standing", 0.9), (12, -1.9, 2.3, -10, "idle", 0.9),
    (9, 3.0, 1.60, 25, "idle", 1.0), (7, -2.6, 1.45, 20, "idle", 1.0),
    (2, 6.8, 1.6, 65, "idle", 1.05), (17, 8.1, 2.0, 30, "old_man_idle", 1.2),
    (11, -2.2, 0.75, -20, "idle", 0.95),
]
CROWD_LOOK = (0, 4, 5, 8, 12)        # кто оборачивается на подходящий автобус


def _actor(variant, name, c, loc, rot_deg, action, speed=1.0, rnd=None, parent=None, props=True):
    import actors
    arm, mesh = actors.make_actor(variant, name, c, вещи=props)
    if parent is not None:
        arm.parent = parent
    arm.location = loc
    arm.rotation_euler = (0.0, 0.0, math.radians(rot_deg))
    phase = rnd.randint(0, 220) if rnd else 0
    actors.play(arm, action, -phase, speed=speed, loop=True, end=F1 + 40)
    return arm, mesh


def build_crowd(c, log):
    import people
    rnd = random.Random(11)
    out = []
    dx, k = G["dx"], G["kerb"]
    for i, (v, x, dy, rot, act, sp) in enumerate(CROWD_SPOTS):
        px, py = dx + x, k + dy
        arm, mesh = _actor(people.CROWD[v], f"Толпа {i + 1:02d}", c, (px, py, ground(px, py)),
                           rot + rnd.uniform(-8, 8), act, sp, rnd)
        if i in CROWD_LOOK:
            a = rnd.uniform(35, 55)
            f0 = F["S2a"][0] + rnd.randint(8, 22)
            look_layer(arm, [(F0 - 1, 0, 0), (f0, 0, 0), (f0 + 9, a, -6), (STOP - 4, a * 0.6, -4),
                             (STOP + 10, 0, 0), (F1 + 1, 0, 0)])
        out.append(arm)
    log(f"толпа на остановке: {len(out)}")
    return out


# ---------------------------------------------------------------- пассажиры
DOOR_P = None


def build_passengers(log):
    """Набитый салон: стоящие по crowd_pack, сидящие у окон и на заднем диване.
    Пассажиры строятся один раз в осях автобуса (коллекция-образец исключена из слоя)
    и вставляются в оба ПАЗа экземплярами коллекции."""
    import actors
    import bus
    import crowd_pack
    import kit
    import people
    global DOOR_P
    rnd = random.Random(21)
    src = kit.coll("Пассажиры (образец)")
    # у передней двери — заранее: подросток с рюкзаком на ступеньке спиной к двери, за ним двое на полу
    teen = [v for v in people.CROWD if v["тело"] == "подр"]
    xc = DOOR_C
    DOOR_P = [
        (teen[0], (xc - 0.11, -0.70, math.pi / 2 + 0.05), "idle"),
        (people.DETAILED[1], (xc - 0.33, -0.30, math.pi / 2 + 0.45), "idle"),
        (people.DETAILED[0], (xc + 0.40, -0.25, math.pi / 2 - 0.55), "idle"),
    ]
    cam_hole = (CAM_B[0], CAM_B[1], 0.10)
    fixed = [(p[1][0], p[1][1], p[1][2], "у двери") for p in DOOR_P]
    slots = crowd_pack.pack(seed=7, fixed=fixed, holes=[cam_hole], log=log)
    P0 = crowd_pack.Packer([cam_hole])
    for (x, y, phi, _t) in fixed:
        if not P0.free(x, y, phi):
            log(f"  (у двери ({x:.2f}, {y:.2f}): {crowd_pack.why(P0, x, y, phi)})")
    log(f"  наименьший зазор между телами {crowd_pack.check(slots) * 100:.1f} см")
    pool = [people.CROWD[i] for i in (4, 8, 11, 14, 15, 0, 1, 2, 6, 7, 10, 12, 16, 17, 3, 5, 9, 13)]
    out = []
    holders = 0
    for n, s in enumerate(slots):
        x, y, z = s["pos"]
        if n < len(DOOR_P):
            v, _, act = DOOR_P[n]
        else:
            v = pool[n % len(pool)]
            r = rnd.random()
            act = "idle" if r < 0.55 else ("old_man_idle" if r < 0.72 else ("look_around" if r < 0.86 or x > -0.5
                                                                             else "texting_standing"))
        arm, mesh = _actor(v, f"пасс {n + 1:02d}", src, (x, y, z), math.degrees(s["phi"]) + 90.0, act,
                           rnd.uniform(0.8, 1.15), rnd, props=False)
        out.append(arm)
        # держится за поручень над проходом (если дотягивается и не у камеры)
        if s["area"] == "проход" and abs(math.sin(s["phi"])) > 0.75 and math.hypot(x - cam_hole[0], y - cam_hole[1]) > 0.7:
            ry = bus.RAIL_Y_R if math.sin(s["phi"]) < 0 else bus.RAIL_Y_L
            xmax = bus.STANCH_DOOR[1] if ry == bus.RAIL_Y_R else bus.PART_X
            sh = arm.data.bones[actors.P + "RightArm"].head_local.z
            if abs(y - ry) < 0.42 and sh > 1.33 and x < xmax - 0.1 and rnd.random() < 0.75:
                rx = x + math.sin(s["phi"]) * 0.13
                hold(arm, src, (rx, ry, bus.RAIL_Z - 0.065))
                holders += 1
    # сидящие: одиночные у двери, у окон слева, задний диван (прямо, без разворота к окну)
    seats = [s for s in bus.SEATS if s["side"] == "R" or (s["side"] == "L" and s["window"]) or s["side"] == "B"]
    for j, s in enumerate(seats):
        x, y, _ = s["pos"]
        arm, _ = _actor(pool[(j * 5 + 3) % len(pool)], f"сид {j + 1:02d}", src, (x - 0.06, y, bus.Z_FLOOR),
                        math.degrees(s["rot_z"]) + 90.0, "sitting", rnd.uniform(0.6, 1.0), rnd, props=False)
        arm["сидит"] = True
        out.append(arm)
    # никто не выходит за обшивку: замер по кадрам, сдвиг внутрь или долой
    out = fit_inside(out, log)
    # прижались к закрытой двери: подросток со ступеньки — спиной (рюкзаком) к стеклу, вплотную, но не сквозь
    teen_arm = out[0]
    x0, y0, z0 = teen_arm.location
    reach = teen_arm.get("мин_y", y0 - 0.30)                    # самая наружная точка тела до прижатия
    d = max(0.0, reach - (-bus.HW + bus.LEAF_T + 0.015))
    teen_arm.keyframe_insert("location", frame=PRESS0)
    teen_arm.location = (x0, y0 - d, z0)
    teen_arm.keyframe_insert("location", frame=PRESS0 + 6)
    for a in out[1:3]:
        x1, y1, z1 = a.location
        a.keyframe_insert("location", frame=PRESS0 + 1)
        a.location = (x1, y1 - 0.10, z1)
        a.keyframe_insert("location", frame=PRESS0 + 7)
    out = fit_inside(out, log, final=True)
    log(f"пассажиры: стоят {len(slots)} (за поручень держатся {holders}), сидят {len(seats)}; осталось {len(out)}")
    return src, out


def _mesh_of(arm):
    return next((c for c in arm.children if c.type == "MESH"), None)


def _extent(objs, frames):
    """По кадрам: {актёр: [min y, max y, max z, min y перед прижатием]} в осях автобуса."""
    import numpy as np
    sc = bpy.context.scene
    res = {a: [9.0, -9.0, -9.0, 9.0] for a in objs}
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for a in objs:
            m = _mesh_of(a)
            e = m.evaluated_get(dg)
            me = e.to_mesh()
            v = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", v)
            e.to_mesh_clear()
            M = np.array(m.matrix_world)
            v = v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
            r = res[a]
            r[0], r[1], r[2] = min(r[0], v[:, 1].min()), max(r[1], v[:, 1].max()), max(r[2], v[:, 2].max())
            if PRESS0 - 30 <= f < PRESS0:
                r[3] = min(r[3], v[:, 1].min())
    return res


def fit_inside(out, log, final=False):
    """Пассажир не выходит за внутреннюю обшивку (борт, двери, стёкла) и потолок ни в одном кадре 0–364:
    тела проверяются по вершинам меша с анимацией (каждый 3-й кадр). Кто задевает — сдвигается внутрь
    (сидящий до 12 см, стоящий до 5 см), кто и так не помещается — убирается."""
    import bus
    W = bus.HW - bus.WALL - 0.008                         # внутренняя поверхность борта, с зазором
    top = bus.Z_CEIL - 0.03
    frames = list(range(F0, F1 + 1, 3)) + [F1]
    ext = _extent(out, frames)
    keep, moved, gone = [], [], []
    for i, a in enumerate(out):
        lo, hi, zt, pre = ext[a]
        a["мин_y"] = pre if pre < 9 else lo
        if zt > top:
            gone.append((a, f"{a.name} (потолок +{(zt - top) * 100:.0f} см)"))
            continue
        dy = 0.0
        if hi > W:
            dy -= hi - W + 0.01
        if lo < -W:
            dy += -W - lo + 0.01
        if hi > W and lo < -W:
            gone.append((a, f"{a.name} (оба борта)"))
            continue
        lim = 0.0 if final else (0.12 if a.get("сидит") or i == 0 else 0.05)
        if abs(dy) > 1e-4:
            if abs(dy) <= lim:
                x, y, z = a.location
                a.location = (x, y + dy, z)
                moved.append(f"{a.name} {dy * 100:+.0f} см")
            else:
                gone.append((a, f"{a.name} (за борт {abs(dy) * 100:.0f} см)"))
                continue
        keep.append(a)
    for a, _why in gone:
        for ch in list(a.children):
            bpy.data.objects.remove(ch, do_unlink=True)
        for pb in a.pose.bones:
            for con in pb.constraints:
                if con.type == "IK" and con.target:
                    bpy.data.objects.remove(con.target, do_unlink=True)
        bpy.data.objects.remove(a, do_unlink=True)
    tag = " (проверка)" if final else ""
    log(f"  обшивка{tag}: сдвинуты {moved or 'никто'}; убраны {[w for _, w in gone] or 'никто'}")
    if not final and moved:
        names = {m.rsplit(" ", 2)[0] for m in moved}
        ext2 = _extent([a for a in keep if a.name in names], frames)
        for a, (lo, hi, zt, _p) in ext2.items():
            if hi > W or lo < -W:
                log(f"  ВНИМАНИЕ: {a.name} после сдвига всё ещё у борта ({lo:.3f}..{hi:.3f})")
    return keep


def hero_hands(hero, teen, c):
    """Руки героя упираются в рюкзак подростка на ступеньке (IK предплечий на точки его спины):
    ладони ровно на спине и внутри дверного проёма, а не сквозь косяки и створку."""
    import actors
    x0, y0, _z0 = teen.location
    back = teen.get("мин_y", y0 - 0.27) - 0.015          # самая наружная точка спины/рюкзака, оси автобуса
    zl = 0.36 + 1.02                                       # высота рюкзака над ступенью
    for side, dxl in (("Right", 0.17), ("Left", 0.02)):
        e = bpy.data.objects.new(f"Герой ладонь {side}", None)
        e.empty_display_size = 0.05
        c.objects.link(e)
        dz = 0.04 if side == "Left" else 0.0
        out_p = b2w((x0 + dxl, -1.33, 1.28 + dz))               # перед проёмом, снаружи
        on_p = b2w((x0 + dxl, back, zl + dz))                  # на рюкзаке
        for f, p in ((WALK0, out_p), (WALK0 + 4, out_p), (PUSH0, on_p), (BACK0, on_p), (BACK0 + 6, out_p)):
            e.location = p
            e.keyframe_insert("location", frame=f)
        con = hero.pose.bones[actors.P + side + "ForeArm"].constraints.new("IK")
        con.target = e
        con.chain_count = 2
        con.use_stretch = False
        for f, v in ((WALK0, 0.0), (WALK0 + 4, 1.0), (BACK0 + 7, 1.0), (BACK0 + 11, 0.0)):
            con.influence = v
            con.keyframe_insert("influence", frame=f)


def hold(arm, c, target):
    """Правая рука на поручне: IK на предплечье к точке хвата (в осях автобуса)."""
    import actors
    e = bpy.data.objects.new(f"{arm.name} хват", None)
    e.empty_display_size = 0.05
    c.objects.link(e)
    e.location = target
    con = arm.pose.bones[actors.P + "RightForeArm"].constraints.new("IK")
    con.target = e
    con.chain_count = 2
    con.use_stretch = False
    return e


def instance_passengers(src, roots):
    """Экземпляры коллекции пассажиров в автобусах; сама коллекция исключается из слоя."""
    def find(lc):
        if lc.collection == src:
            return lc
        for ch in lc.children:
            r = find(ch)
            if r:
                return r
    lc = find(bpy.context.view_layer.layer_collection)
    if lc:
        lc.exclude = True
    out = []
    for root in roots:
        e = bpy.data.objects.new(f"{root.name} пассажиры", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = src
        root.users_collection[0].objects.link(e)
        e.parent = root
        out.append(e)
    return out


# ---------------------------------------------------------------- колёса
def split_wheels(root, fx, f_from, f_to):
    """Колёса — отдельно по осям, с гайками и вентиляционными окнами (видно вращение);
    вращение по пройденному пути: угол = путь / радиус."""
    import bmesh
    import bus
    src = next((o for o in root.children if o.name.endswith("Колёса")), None)
    if src is None:
        return []
    nut = bpy.data.materials.new("Гайки колёс")
    nut.use_nodes = True
    b = nut.node_tree.nodes.get("Principled BSDF") or next(n for n in nut.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.55, 0.55, 0.56, 1)
    b.inputs["Metallic"].default_value = 0.9
    b.inputs["Roughness"].default_value = 0.35
    hole = bpy.data.materials.new("Окна дисков")
    hole.use_nodes = True
    b = next(n for n in hole.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.01, 0.01, 0.01, 1)
    b.inputs["Roughness"].default_value = 0.8
    out = []
    for ax in (bus.AXLE_F, bus.AXLE_R):
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if abs(v.co.x - ax) > 0.8], context="VERTS")
        bmesh.ops.translate(bm, verts=bm.verts, vec=(-ax, 0, -bus.WHEEL_R))
        me = bpy.data.meshes.new(f"Колёса {ax:+.1f}")
        bm.to_mesh(me)
        bm.free()
        for m in src.data.materials:
            me.materials.append(m)
        ni, hi = len(me.materials), len(me.materials) + 1
        me.materials.append(nut)
        me.materials.append(hole)
        bm = bmesh.new()
        bm.from_mesh(me)
        for s in (-1, 1):
            yo = s * (bus.HW - 0.03)
            for i in range(5):
                a = i * 2 * math.pi / 5 + 0.3
                r = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.021, radius2=0.017, depth=0.03,
                                          matrix=Matrix.Translation((0.15 * math.cos(a), yo, 0.15 * math.sin(a)))
                                          @ Matrix.Rotation(math.pi / 2, 4, "X"))
                for f in {f for v in r["verts"] for f in v.link_faces}:
                    f.material_index = ni
            for i in range(6):
                a = i * 2 * math.pi / 6
                r = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.032, radius2=0.032, depth=0.012,
                                          matrix=Matrix.Translation((0.215 * math.cos(a), yo - s * 0.002, 0.215 * math.sin(a)))
                                          @ Matrix.Rotation(math.pi / 2, 4, "X"))
                for f in {f for v in r["verts"] for f in v.link_faces}:
                    f.material_index = hi
            # белая метка на шине: вращение читается и на скорости
            r = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, yo - s * 0.005, bus.WHEEL_R - 0.05))
                                      @ Matrix.Diagonal((0.05, 0.02, 0.06, 1.0)))
            for f in {f for v in r["verts"] for f in v.link_faces}:
                f.material_index = ni
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(f"{root.name}_Колёса_{'перед' if ax > 0 else 'зад'}", me)
        src.users_collection[0].objects.link(o)
        o.parent = root
        o.location = (ax, 0.0, bus.WHEEL_R)
        out.append(o)
    bpy.data.objects.remove(src, do_unlink=True)
    x_start = fx(f_from)
    for f in range(f_from, f_to + 1):
        ang = (x_start - fx(f)) / bus.WHEEL_R
        for o in out:
            o.rotation_euler = (0.0, ang, 0.0)
            o.keyframe_insert("rotation_euler", frame=f)
    for o in out:
        _linear(o)
    return out


# ---------------------------------------------------------------- пар и слякоть
def _blend(mat):
    try:
        mat.surface_render_method = "BLENDED"
    except Exception:  # noqa: BLE001
        mat.blend_method = "BLEND"


def _puff_mat(name="Пар", color=(0.80, 0.86, 1.0), strength=0.55):
    import kit
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.bl_idname != "ShaderNodeOutputMaterial":
            nt.nodes.remove(n)
    out = kit.first(nt, "ShaderNodeOutputMaterial")
    em = kit.node(nt, "ShaderNodeEmission", -200, 100)
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    tr = kit.node(nt, "ShaderNodeBsdfTransparent", -200, -100)
    lw = kit.node(nt, "ShaderNodeLayerWeight", -800, 0)
    lw.inputs["Blend"].default_value = 0.5
    inv = kit.node(nt, "ShaderNodeMath", -600, 0)
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    info = kit.node(nt, "ShaderNodeObjectInfo", -800, -200)
    sq = kit.node(nt, "ShaderNodeMath", -500, 100)
    sq.operation = "POWER"
    sq.inputs[1].default_value = 2.5
    nt.links.new(inv.outputs[0], sq.inputs[0])
    mul = kit.node(nt, "ShaderNodeMath", -400, 0)
    mul.operation = "MULTIPLY"
    nt.links.new(sq.outputs[0], mul.inputs[0])
    nt.links.new(info.outputs["Alpha"], mul.inputs[1])
    mix = kit.node(nt, "ShaderNodeMixShader", 0, 0)
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _blend(m)
    return m


def _ico(name, subdiv, radius):
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    bm.to_mesh(me)
    bm.free()
    return me


def _linear(obj):
    import actors
    try:
        for fc in actors._кривые(obj.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    except Exception:  # noqa: BLE001
        pass


def build_halos(root):
    """Ореолы фар в снежной дымке: светящиеся диски с мягким краем перед фарами."""
    import bmesh
    import bus
    import kit
    m = bpy.data.materials.new("Ореол фары")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.bl_idname != "ShaderNodeOutputMaterial":
            nt.nodes.remove(n)
    out = kit.first(nt, "ShaderNodeOutputMaterial")
    tc = kit.node(nt, "ShaderNodeTexCoord", -1000, 0)
    ln = kit.node(nt, "ShaderNodeVectorMath", -800, 0)
    ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    inv = kit.node(nt, "ShaderNodeMath", -600, 0)
    inv.operation = "SUBTRACT"
    inv.use_clamp = True
    inv.inputs[0].default_value = 1.0
    nt.links.new(ln.outputs["Value"], inv.inputs[1])
    pw = kit.node(nt, "ShaderNodeMath", -400, 0)
    pw.operation = "POWER"
    pw.inputs[1].default_value = 4.0
    nt.links.new(inv.outputs[0], pw.inputs[0])
    em = kit.node(nt, "ShaderNodeEmission", -200, 100)
    em.inputs["Color"].default_value = (1.0, 0.90, 0.72, 1.0)
    em.inputs["Strength"].default_value = 1.5
    tr = kit.node(nt, "ShaderNodeBsdfTransparent", -200, -100)
    mix = kit.node(nt, "ShaderNodeMixShader", 0, 0)
    nt.links.new(pw.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _blend(m)
    me = bpy.data.meshes.new("Ореол фары")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=24, radius=1.0)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    for s in (-1, 1):
        o = bpy.data.objects.new(f"Ореол фары {s}", me)
        root.users_collection[0].objects.link(o)
        o.parent = root
        o.location = (bus.X_FRONT + 0.22, s * 0.86, 0.90)
        o.rotation_euler = (0.0, math.radians(90), 0.0)
        o.scale = (0.75, 1.05, 1.0)
        o.visible_shadow = False


def build_breath(arm, c, frames):
    """Пар изо рта героя: на каждый выдох три полупрозрачных клуба, растут и тают."""
    import actors
    sc = bpy.context.scene
    me = _ico("Клуб пара", 2, 1.0)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(_puff_mat())
    pb = arm.pose.bones[actors.P + "Head"]
    rnd = random.Random(3)
    life = 24
    for n, f0 in enumerate(frames):
        for j in range(3):
            f = f0 + j * 2
            sc.frame_set(f)
            M = arm.matrix_world @ pb.matrix
            up = (M.to_3x3() @ Vector((0, 1, 0))).normalized()
            fw = (M.to_3x3() @ Vector((0, 0, 1))).normalized()
            p0 = M.translation + up * 0.06 + fw * 0.15
            vel = fw * rnd.uniform(0.22, 0.34) + Vector((rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05), 0.10))
            o = bpy.data.objects.new(f"Пар {n + 1}.{j + 1}", me)
            c.objects.link(o)
            o.visible_shadow = False
            for t, s, a in ((-1, 0.0, 0.0), (0, 0.02, 0.30), (5, 0.05, 0.24), (life, 0.13, 0.0)):
                k = max(0, t) / life
                o.location = p0 + vel * (1 - (1 - k) ** 2) * 1.2
                o.scale = (s * 1.2, s * 1.2, s)
                o.color = (1, 1, 1, a)
                for path in ("location", "scale", "color"):
                    o.keyframe_insert(path, frame=f + t)
            _linear(o)


def build_spray(c, name, root_x, root_y, frames, per_frame, seed, pool=70, size=1.0, up=1.0):
    """Слякоть из-под колёс: комки летят по баллистике вбок и вверх от пятен контакта колёс.
    Ключи запечены в объекты (без системы частиц): любой кадр рендерится без прогона симуляции."""
    import bus
    import location
    rnd = random.Random(seed)
    me = _ico("Комок слякоти", 1, 1.0)
    mat = location.flat("Слякоть", (0.42, 0.43, 0.45), rough=0.25, emit=(0.60, 0.62, 0.68), strength=0.18)
    me.materials.append(mat)
    objs, free = [], []
    for i in range(pool):
        o = bpy.data.objects.new(f"{name} {i + 1:03d}", me)
        c.objects.link(o)
        o.visible_shadow = False
        o.scale = (0, 0, 0)
        o.keyframe_insert("scale", frame=F0 - 1)
        objs.append(o)
        free.append(F0 - 1)
    g = 9.8 / T.FPS ** 2
    zr = G["road_z"]
    for f in range(*frames):
        v = root_x(f + 1) - root_x(f)                     # м/кадр, со знаком
        kv = min(1.0, abs(v) / V_BUS)
        n = per_frame * (0.0 if kv < 0.02 else max(0.4, kv))     # и на торможении колёса месят кашу
        n = int(n) + (1 if rnd.random() < n - int(n) else 0)
        for _ in range(n):
            i = next((k for k in range(pool) if free[k] < f - 1), None)
            if i is None:
                break
            ax = bus.AXLE_F if rnd.random() < 0.6 else bus.AXLE_R
            side = 1.0 if rnd.random() < 0.6 else -1.0     # чаще — к бордюру (+Y мира)
            p = Vector((root_x(f) - ax + rnd.uniform(-0.3, 0.3), root_y + side * (bus.HW + 0.04), zr + 0.03))
            k = max(0.45, abs(v) / V_BUS)
            vel = Vector((v * rnd.uniform(0.15, 0.55), side * rnd.uniform(0.6, 3.2) / T.FPS * k,
                          up * rnd.uniform(0.9, 3.4) / T.FPS * (0.4 + 0.6 * k)))
            life = max(3, int(2 * vel.z / g))
            s = rnd.uniform(0.010, 0.032) * size
            o = objs[i]
            o.scale = (0, 0, 0)
            o.keyframe_insert("scale", frame=f - 1)
            for t in range(0, life + 1):
                o.location = p + vel * t + Vector((0, 0, -0.5 * g * t * t))
                o.keyframe_insert("location", frame=f + t)
            o.location = p
            o.keyframe_insert("location", frame=f - 1)
            o.scale = (s * rnd.uniform(1.0, 2.2), s, s * rnd.uniform(0.6, 1.0))
            o.keyframe_insert("scale", frame=f)
            o.keyframe_insert("scale", frame=f + life - 1)
            o.scale = (0, 0, 0)
            o.keyframe_insert("scale", frame=f + life)
            free[i] = f + life
    for o in objs:
        _linear(o)
    return objs


def build_mist(c, name, root_x, root_y, frames, per_frame, seed, pool=40):
    """Водяная пыль из-под колёс: полупрозрачные клубы растут и тают позади колёс."""
    import bus
    rnd = random.Random(seed)
    me = _ico("Клуб водяной пыли", 2, 1.0)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(_puff_mat("Водяная пыль", (0.62, 0.66, 0.76), 0.42))
    objs, free = [], []
    for i in range(pool):
        o = bpy.data.objects.new(f"{name} {i + 1:03d}", me)
        c.objects.link(o)
        o.visible_shadow = False
        o.scale = (0, 0, 0)
        o.keyframe_insert("scale", frame=F0 - 1)
        objs.append(o)
        free.append(F0 - 1)
    zr = G["road_z"]
    for f in range(*frames):
        v = root_x(f + 1) - root_x(f)
        k = min(1.0, abs(v) / V_BUS)
        n = per_frame * k
        n = int(n) + (1 if rnd.random() < n - int(n) else 0)
        for _ in range(n):
            i = next((j for j in range(pool) if free[j] < f - 1), None)
            if i is None:
                break
            ax = bus.AXLE_F if rnd.random() < 0.5 else bus.AXLE_R
            side = 1.0 if rnd.random() < 0.6 else -1.0
            p0 = Vector((root_x(f) - ax + 0.2, root_y + side * (bus.HW + 0.05), zr + 0.12))
            vel = Vector((v * 0.35, side * rnd.uniform(0.04, 0.11) * k, rnd.uniform(0.012, 0.04)))
            life = rnd.randint(9, 15)
            s0 = rnd.uniform(0.10, 0.18)
            o = objs[i]
            for t, sc_, a in ((-1, 0.0, 0.0), (0, s0, 0.50 * k), (4, s0 * 2.4, 0.36 * k), (life, s0 * 4.6, 0.0)):
                tt = max(0, t)
                o.location = p0 + vel * tt
                o.scale = (sc_ * 1.5, sc_, sc_ * 0.8)
                o.color = (1, 1, 1, a)
                for path in ("location", "scale", "color"):
                    o.keyframe_insert(path, frame=f + t)
            free[i] = f + life
    for o in objs:
        _linear(o)
    return objs


# ---------------------------------------------------------------- камеры
def _shot(c, name, f0, f1, fn, lens, fstop=None):
    """Камера плана: ключи на каждый кадр из fn(f) → (положение, точка взгляда[, фокус]); маркер на f0."""
    import kit
    sc = bpy.context.scene
    loc, look = fn(f0)[:2]
    cam = kit.camera("Кам " + name, loc, look, lens=lens, c=c)
    cam.rotation_mode = "QUATERNION"
    cam.data.clip_start = 0.03
    if fstop:
        cam.data.dof.use_dof = True
        cam.data.dof.aperture_fstop = fstop
    prev = None
    for f in range(f0 - 1, f1 + 2):
        r = fn(f)
        loc, look = Vector(r[0]), Vector(r[1])
        q = (look - loc).to_track_quat("-Z", "Y")
        if prev is not None and q.dot(prev) < 0:
            q.negate()
        prev = q
        cam.location = loc
        cam.rotation_quaternion = q
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        if fstop:
            focus = Vector(r[2]) if len(r) > 2 else look
            cam.data.dof.focus_distance = (focus - loc).length
            cam.data.dof.keyframe_insert("focus_distance", frame=f)
    m = sc.timeline_markers.new(name, frame=f0)
    m.camera = cam
    cam["кадры"] = (f0, f1)
    return cam


def build_cameras(c):
    import location
    k, zr = G["kerb"], G["road_z"]
    dx = G["dx"]
    W = G["hero_wait"]
    cams = {}

    # S1a — низко над красной плиткой, пролёт вдоль набережной к остановке; герой идёт впереди
    a, b = F["S1a"]

    def s1a(f):
        t = sm((f - a) / float(b - a) * 0.92 + 0.08 * ((f - a) / float(b - a)) ** 2)
        hx = HX_END
        x = hx + 3.3 + 13.0 * (1 - t) ** 1.6
        y = location.tile_s(x) + 2.15 - 0.25 * t
        z = ground(x, y) + 0.42 + 0.66 * t
        look = (-6.0 + 2.0 * t, 0.3 + 0.4 * t, ground(-6.0, 0.3) + 1.45 - 0.1 * t)
        hero = hero_at(f)
        return ((x, y, z), look, (hero[0], hero[1], hero[2] + 1.3))
    cams["S1a"] = _shot(c, "S1a", a, b, s1a, 24.0, fstop=2.8)

    # S1b — герой ждёт у бордюра: спокойный наезд спереди-сбоку (со стороны, откуда придёт ПАЗ), за ним павильон
    a, b = F["S1b"]

    def s1b(f):
        t = sm((f - a) / float(b - a))
        z0 = ground(W[0], W[1])
        loc = (W[0] + 2.30 - 0.30 * t, k + 0.08, z0 + 1.12 + 0.04 * t)
        look = (W[0] - 0.05, W[1] + 0.02, z0 + 1.34 + 0.03 * t)
        return (loc, look, (W[0], W[1], z0 + 1.5))
    cams["S1b"] = _shot(c, "S1b", a, b, s1b, 35.0, fstop=2.2)

    # S2a — в углу у бордюра, почти с асфальта: снежная каша у поребрика на первом плане,
    # ПАЗ идёт на камеру по этой каше, фары сквозь снег, камера чуть ведёт его
    a, b = F["S2a"]

    def s2a(f):
        t = (f - a) / float(b - a)
        bf = bus_x(f) - 3.0                                         # передок ПАЗа (мир)
        loc = (-8.7 + 0.12 * sm(t), k - 0.30, zr + 0.20)
        look = (max(bf + 2.5, -2.5), k - 0.75, zr + 0.95 + 0.25 * sm(t))
        return (loc, look)
    cams["S2a"] = _shot(c, "S2a", a, b, s2a, 20.0)

    # A — снаружи из-за правого плеча героя: двери открываются, в проёме стена спин
    a, b = CUT_A, CUT_B - 1

    def sha(f):
        t = sm((f - a) / float(b - a))
        loc = (dx - 0.95 + 0.10 * t, k + 1.62 - 0.12 * t, 1.62)
        look = (dx + 0.02, k - 0.55, 1.30)
        return (loc, look, (dx, k - 0.6, 1.3))
    cams["A"] = _shot(c, "A снаружи", a, b, sha, 24.0, fstop=4.0)

    # B — изнутри поверх плеч стоящих у двери: герой лезет на ступеньку, упирается, его выдавливают,
    # двери закрываются перед ним. Толчок камеры — только в миг самого сильного упора.
    a, b = CUT_B, CUT_D - 1
    cam_l = CAM_B
    look_l = (DOOR_C + 0.04, -1.25, 1.84)

    def shb(f):
        t = sm((f - a) / float(b - a))
        loc = add(b2w((cam_l[0], cam_l[1] + 0.03 * t, cam_l[2])), jolt(f, JOLT, 0.022))
        look = add(b2w(look_l), jolt(f, JOLT, 0.03))
        return (loc, look)
    cams["B"] = _shot(c, "B изнутри", a, b, shb, 19.0)

    # D — снаружи из-за плеча героя сквозь стекло закрытой двери: прижатые люди; ПАЗ трогается
    a, b = CUT_D, F["S3"][1]

    def shd(f):
        t = sm((f - a) / float(b - a))
        hx, hy, hz = hero_at(f)
        loc = (hx - 0.48, hy + 0.66 - 0.05 * t, hz + 1.80)
        look = (dx + 0.10, k - 0.20, 1.42)
        return (loc, look, (dx + 0.08, k + 0.0, 1.5))
    cams["D"] = _shot(c, "D сквозь стекло", a, b, shd, 26.0, fstop=2.8)

    # S4 (1) — низко сзади: стоп-огни уходящего ПАЗа в снегу, слева проносится второй
    a, b = F["S4"][0], CUT_S4 - 1

    def s4a(f):
        t = (f - a) / float(b - a)
        loc = add((8.5 - 0.5 * t, G["by"] - 2.05, zr + 0.20), jolt(f, PASS2 - 2, 0.012, n=9))
        look = (-8.0, G["by"] - 0.3, 1.05 + 0.2 * t)
        return (loc, look)
    cams["S4 сзади"] = _shot(c, "S4 сзади", a, b, s4a, 18.0)

    # S4 (2) — общий план вдоль бордюра: герой смотрит вслед, огни двух автобусов тают в снегу
    a, b = CUT_S4, F["S4"][1]

    def s4b(f):
        t = (f - a) / float(b - a)
        hx, hy, hz = hero_at(f)
        loc = (hx + 6.2 - 1.4 * sm(t), k + 0.12, 1.25)
        look = (hx - 9.0, k - 0.35, 1.30)
        return (loc, look, (hx, hy, hz + 1.4))
    cams["S4 общий"] = _shot(c, "S4 общий", a, b, s4b, 28.0, fstop=2.8)
    return cams


def check_cameras(cams, crowd, log):
    """Камера не должна стоять в человеке: ближайшие актёры к положению камеры на её кадрах."""
    for name, cam in cams.items():
        f0, f1 = cam["кадры"]
        worst = (9.0, "")
        for f in range(f0, f1 + 1, 6):
            bpy.context.scene.frame_set(f)
            p = cam.matrix_world.translation
            for arm in crowd:
                q = arm.matrix_world.translation
                d = math.hypot(p.x - q.x, p.y - q.y)
                if d < worst[0]:
                    worst = (d, arm.name)
        if worst[0] < 0.5:
            log(f"  ВНИМАНИЕ: камера {name} в {worst[0]:.2f} м от {worst[1]}")


def hide_traffic(traffic):
    """Машины соседней с остановкой полосы, которые в S2a идут бок о бок с подходящим ПАЗом и
    закрывают полкадра, в этой сцене не рендерятся (сам поток не меняется)."""
    names = set()
    for f in range(F["S2a"][0], F["S2a"][1] + 1, 2):
        for nm, lane, x, y, ln in traffic.positions(f):
            if lane == "w2" and -12.0 < x < 30.0:
                names.add(nm)
    out = []
    for nm in sorted(names):
        o = bpy.data.objects.get(nm)
        if not o:
            continue
        for ob in [o, *o.children_recursive]:
            ob.hide_render = True
            ob.hide_viewport = True
        out.append(nm)
    return out


# ---------------------------------------------------------------- сборка
def build(preview=True, log=print):
    """Собирает сцену S1a–S4 в текущем файле. Возвращает словарь: корни автобусов, герой, толпа, камеры."""
    import actors
    import bus
    import kit
    import location
    t0 = time.time()
    sc = kit.setup(preview=preview)
    location.build(crowd=False)
    _geo()
    ground_init()
    actors.load_actions()
    log(f"локация {time.time() - t0:.1f} с; корень ПАЗа у остановки ({G['bx']:.2f}, {G['by']:.2f}, {G['bz']:.2f}), "
        f"дверь x={G['dx']:.2f}, бордюр y={G['kerb']:.2f}")
    log(f"склейки: S1a {F0}, S1b {F['S1b'][0]}, S2a {F['S2a'][0]}, A {CUT_A}, B {CUT_B}, D {CUT_D}, "
        f"S4 {F['S4'][0]}, S4b {CUT_S4}; двери {DOOR_OPEN}→{DOOR_CLOSE}, стоп {STOP}, отъезд {DEPART}")

    # герой — первым: пока сцена лёгкая, считаются шаги по опорной ноге, телефон и пар
    cp = kit.coll("Люди")
    hero, hero_mesh = build_hero(cp, log)
    phones = fix_phones([hero], F0, PHONE_OFF, log)
    for ph in phones or []:
        phone_light(ph, cp, PHONE_OFF)
    fx = kit.coll("Эффекты")
    build_breath(hero, fx, [F["S1b"][0] + 6, F["S1b"][0] + 33, F["S1b"][0] + 52, F["S2a"][0] + 24,
                            JOLT - 2, BACK0 + 6, CUT_D + 4, CUT_D + 20, CUT_S4 + 4, CUT_S4 + 21])
    log(f"герой {time.time() - t0:.1f} с")

    crowd = build_crowd(cp, log)
    cph = fix_phones(crowd, F0, F1, log)
    for ph in cph or []:
        phone_light(ph, cp, F1)

    # автобусы
    b1 = bus.build("ПАЗ", crowded=True, route="45")
    b2 = bus.build("ПАЗ 2", crowded=True, route="90")
    for root, fxn, y in ((b1, bus_x, G["by"]), (b2, bus2_x, G["by2"])):
        root.rotation_euler = (0.0, 0.0, math.pi)
        for f in range(F0 - 1, F1 + 2):
            root.location = (fxn(f), y, G["bz"])
            root.keyframe_insert("location", frame=f)
            if root is b1:
                root.rotation_euler = (0.0, bus_pitch(f), math.pi)
                root.keyframe_insert("rotation_euler", frame=f)
        _linear(root)
        split_wheels(root, fxn, F0 - 1, F1 + 1)
    bus.lights(b1, on=True, stop=True)
    bus.lights(b2, on=True, stop=False)
    bus.set_fog(b1, 0.72, door=0.06)
    build_halos(b1)
    bus.set_fog(b2, 0.72)
    bus.door_anim(b1, DOOR_OPEN, DOOR_CLOSE)
    log(f"автобусы {time.time() - t0:.1f} с")

    # пассажиры
    src, pas = build_passengers(log)
    hero_hands(hero, pas[0], cp)
    instance_passengers(src, [b1, b2])
    log(f"пассажиры {time.time() - t0:.1f} с")

    # машины на фоне строит location.build() (traffic.py); здесь из кадра S2a убираются те,
    # что идут бок о бок с подходящим ПАЗом во второй полосе
    try:
        import traffic
        log(f"машины: убраны из кадра S2a (соседняя полоса рядом с ПАЗом): {hide_traffic(traffic)}")
    except Exception as e:  # noqa: BLE001
        log(f"машины: {e}")

    # камеры и маркеры
    cams = build_cameras(kit.coll("Камеры S1–S4"))
    sc.camera = cams["S1a"]
    sc.frame_start, sc.frame_end = 0, T.LAST_FRAME
    check_cameras(cams, crowd + [hero], log)

    # слякоть и водяная пыль
    build_spray(fx, "Слякоть 1", bus_x, G["by"], (F["S1b"][1] - 6, STOP - 1), 22.0, 5, pool=320, size=3.2)
    build_mist(fx, "Пыль 1", bus_x, G["by"], (F["S1b"][1] - 6, STOP - 1), 6.0, 15, pool=90)
    build_mist(fx, "Пыль 2", bus2_x, G["by2"], (F["S4"][0] - 4, F1), 2.0, 17, pool=40)
    build_spray(fx, "Слякоть 1 отъезд", bus_x, G["by"], (DEPART + 6, F1), 2.0, 6, pool=30)
    build_spray(fx, "Слякоть 2", bus2_x, G["by2"], (F["S4"][0] - 4, F1), 6.0, 7, pool=120, size=0.8, up=0.4)
    if hasattr(location, "limit_shadows"):
        log(f"тени ламп ограничены (против мерцания): {location.limit_shadows()}")
    sc.frame_set(F0)
    log(f"сцена собрана за {time.time() - t0:.1f} с, объектов {len(bpy.data.objects)}")
    return {"bus": b1, "bus2": b2, "hero": hero, "hero_mesh": hero_mesh, "crowd": crowd, "cameras": cams,
            "hero_end": (hero_at(F1), hero.rotation_euler.z)}


def camera_at(f):
    """Камера кадра f по маркерам timeline."""
    sc = bpy.context.scene
    ms = sorted((m for m in sc.timeline_markers if m.camera and m.frame <= f), key=lambda m: m.frame)
    return ms[-1].camera if ms else sc.camera


def draft_settings():
    sc = bpy.context.scene
    sc.render.resolution_percentage = 50
    sc.render.use_motion_blur = False
    sc.eevee.taa_render_samples = 12
    sc.render.image_settings.file_format = "PNG"


def render(f0=F0, f1=F1, step=1, folder=DRAFT, log=print, frames=None):
    """Черновик: PNG 960×540 с глобальными номерами кадров (только диапазон 0–364)."""
    import kit
    sc = bpy.context.scene
    draft_settings()
    Path(folder).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    todo = list(frames) if frames else list(range(f0, f1 + 1, step))
    todo = [f for f in todo if F0 <= f <= F1]
    with kit.gpu_slot(f"Улица {todo[0]}–{todo[-1]}" if todo else "Улица"):
        for i, f in enumerate(todo):
            sc.frame_set(f)
            sc.camera = camera_at(f)
            sc.render.filepath = str(Path(folder) / f"{f:04d}.png")
            bpy.ops.render.render(write_still=True)
            if i % 10 == 0 or i == len(todo) - 1:
                log(f"кадр {f} ({i + 1}/{len(todo)}), {time.time() - t0:.0f} с")


def scene_of(f):
    for c in CODES:
        if F[c][0] <= f <= F[c][1]:
            return c
    return ""


def sheet(step=12, folder=DRAFT, out=SHEET, frames=None, cols=6, tile=(480, 270)):
    """Раскадровка диапазона 0–364 каждые step кадров (обычный Python с Pillow)."""
    from PIL import Image, ImageDraw
    fr = list(frames) if frames else list(range(F0, F1 + 1, step))
    fr = [f for f in fr if (Path(folder) / f"{f:04d}.png").exists()]
    rows = (len(fr) + cols - 1) // cols
    S = Image.new("RGB", (cols * tile[0], rows * tile[1]), (12, 12, 14))
    for i, f in enumerate(fr):
        im = Image.open(Path(folder) / f"{f:04d}.png").convert("RGB").resize(tile, Image.LANCZOS)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 92, 15), fill=(0, 0, 0))
        d.text((4, 2), f"{scene_of(f)}  {f}", fill=(255, 230, 90))
        S.paste(im, ((i % cols) * tile[0], (i // cols) * tile[1]))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    S.save(out, quality=88)
    return out


def main():
    import traceback
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if "--sheet" in args:
        kw = {}
        if "--folder" in args:
            kw["folder"] = Path(args[args.index("--folder") + 1])
            kw["out"] = kw["folder"] / "_sheet.jpg"
        if "--frames" in args:
            kw["frames"] = [int(x) for x in args[args.index("--frames") + 1].split(",")]
        print(sheet(**kw))
        return
    CHECK.mkdir(parents=True, exist_ok=True)
    tag = args[args.index("--tag") + 1] if "--tag" in args else ""
    logf, done = CHECK / f"_log{tag}.txt", CHECK / f"_done{tag}"
    if done.exists():
        done.unlink()
    lines = []

    def log(*a):
        lines.append(" ".join(str(x) for x in a))
        logf.write_text("\n".join(lines), encoding="utf-8")
    try:
        if "--build" in args:
            build(log=log)
            bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
            log("сохранено", BLEND.name)
        else:
            bpy.ops.wm.open_mainfile(filepath=str(BLEND))
            _geo()
            import location
            if hasattr(location, "limit_shadows"):
                location.limit_shadows()             # пул теней Eevee не переполняется (против мерцания)
        if "--test" in args:
            fr = [int(x) for x in args[args.index("--test") + 1].split(",")]
            render(folder=CHECK, log=log, frames=fr)
        if "--render" in args:
            i = args.index("--render")
            render(int(args[i + 1]), int(args[i + 2]), log=log)
        log("OK")
    except Exception:  # noqa: BLE001
        log("ERROR\n" + traceback.format_exc())
    done.write_text("1")


if __name__ == "__main__":
    main()
