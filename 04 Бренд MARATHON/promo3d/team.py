"""Команда-великаны для S5–S6: шесть фигур по кругу вокруг города-макета, рука героя с пальцами, стекло-панель.

Вызывает sky.py: build_giants → build_hand/animate_hand → lower_palm (ладонь на стекло) → place_floors →
button_point/press_button (девочка жмёт кнопку) → build_glass → build_city_wave.

 * Великаны — люди people/actors (скелеты Mixamo), одежда с фактурами Poly Haven, без лиц, у двух девочек косы
   (их делает этот модуль). Рост 1150–1400 м: город для них — «муравейник». Пользователь — самый крупный,
   стоит ближе всех к остановке (камере). Все наклонены над стеклом, лицом в центр круга.
 * Кисть героя — отдельная модель (ладонь и пять пальцев по три фаланги) на кости RightHand, варежка скрыта,
   рукав доведён до запястья. Руки ведут IK + Copy Rotation с ключами влияния.
 * Стекло — горизонтальный диск на уровне ладони героя: бегущие цифры кольцом у обода (центр чистый),
   блоки клавиш у каждого, большая кнопка под пальцем девочки, волна света от неё.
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
import people  # noqa: E402
import actors  # noqa: E402

P = actors.P
A, A_END = T.frames("S5")
B, B_END = T.frames("S6")
ENTER = T.frame(T.ENTER)

CENTER = Vector((0.0, -250.0, 0.0))   # центр круга великанов и стекла (южнее остановки: герой у самой камеры)
GLASS_R = 380.0                       # радиус консоли (прозрачный диск с приборами)
GLASS_C = CENTER + Vector((0.0, -80.0, 0.0))   # консоль сдвинута от героя: его живот над краем, не сквозь
HERO_FLOOR = -170.0                   # где стоит герой (ноги в облаках)
CONSOLE_K = 0.56                      # консоль на высоте пояса героя (доля роста)

# ── моменты: склейки S6 на долях такта; порядок: «стоп» → кулак → кнопка ──
_BEATS = [T.frame(b) for b in T.beats_in(B / T.FPS - 0.01, T.ENTER)]
CUT_SIDE = B                          # 426: план сбоку-сверху: круг, консоль, под ней карта города
CUT_BELOW = _BEATS[1]                 # 456: снова снизу, из «муравейника»
RAISE = (CUT_SIDE + 12, CUT_SIDE + 26)    # 438–452: герой поднимает ладонь «стоп» высоко над консолью
FIST = (_BEATS[1] + 5, _BEATS[1] + 11)    # 461–467: кулак
PRESS = ENTER - 5                     # 481: девочка жмёт кнопку запуска
REACH = (PRESS - 11, PRESS)           # её рука тянется к кнопке
WAVE_PANEL = (PRESS, ENTER + 4)       # волна по консоли
WAVE_CITY = (PRESS + 1, ENTER)        # и по городу


def _в(тело, верх, низ, **kw):
    return people._в(тело, верх, низ, кожа="бледная", **kw)


# Состав: пользователь — мальчик (самый крупный и ближний), ещё мальчик и четыре девочки. Без лиц.
# Все по кругу вокруг города, смотрят вниз в центр. name, вариант, рост (м), угол на круге (°), радиус, роль
GIANTS = [
    ("Лидер", _в("ком_б", ("худи", "бордо", 0.50), ("джинсы", "деним"), обувь=("графит", 0.16),
                 волосы=("короткие", "тёмные")), 1400.0, 90.0, 430.0, "hero"),
    ("Кнопка", _в("жен", ("пуховик", "горчичный", 0.40), ("колготки", "чёрный"), обувь=("молочный", 0.33),
                  волосы=("длинные", "светлые"), чёлка=True, косы=2), 1180.0, 30.0, 620.0, "press"),
    ("Восток", _в("жен", ("пальто", "бежевый", 0.34), ("колготки", "чёрный"), обувь=("чёрный", 0.36),
                  волосы=("хвост", "рыжие"), чёлка=True), 1150.0, -30.0, 620.0, "idle"),
    ("Второй", _в("муж", ("куртка", "синий", 0.50), ("брюки", "графит"), обувь=("коричневый", 0.16),
                  волосы=("ёжик", "тёмные")), 1260.0, -90.0, 630.0, "idle"),
    ("Край", _в("жен", ("парка", "молочный", 0.36), ("колготки", "графит"), обувь=("коричневый", 0.34),
                волосы=("длинные", "тёмные"), косы=1), 1150.0, 210.0, 620.0, "idle"),
    ("Запад", _в("жен", ("пуховик", "пыльно-розовый", 0.36), ("колготки", "чёрный"), обувь=("молочный", 0.34),
                 волосы=("длинные", "каштан"), чёлка="длинная"), 1160.0, 150.0, 620.0, "idle"),
]
# наклон над стеклом (COMBINE): кость → градусы вперёд (лицо вниз, в центр круга)
LEAN = {"Spine": 13, "Spine1": 12, "Spine2": 9, "Neck": 12, "Head": 26}
LEAN_HERO = {"Spine": 12, "Spine1": 11, "Spine2": 8, "Neck": 12, "Head": 24}


def _ss(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def pose_layer(arm, keys, name, start=None):
    """NLA-слой COMBINE с поворотами костей вперёд-вниз: keys = [(кадр, {кость: градусы}), ...].

    Ось X кости — поперёк тела, +угол — лицо (корпус) вниз. Вызывать после actors.play()."""
    a = bpy.data.actions.new(name)
    slot = a.slots.new(id_type="OBJECT", name=arm.name)
    strip = a.layers.new("слой").strips.new(type="KEYFRAME")
    bag = strip.channelbag(slot, ensure=True)
    bones = sorted({b for _, d in keys for b in d})
    for bone in bones:
        path = f'pose.bones["{P}{bone}"].rotation_quaternion'
        qs = [(fr, Quaternion((1, 0, 0), math.radians(d.get(bone, 0.0)))) for fr, d in keys]
        for i in range(4):
            fc = bag.fcurves.new(path, index=i)
            fc.keyframe_points.add(len(qs))
            for kp, (fr, q) in zip(fc.keyframe_points, qs):
                kp.co = (fr, q[i])
                kp.interpolation = "BEZIER"
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
            fc.update()
    ad = arm.animation_data or arm.animation_data_create()
    tr = ad.nla_tracks.new()
    tr.name = name
    st = tr.strips.new(name, int(keys[0][0] if start is None else start), a)
    st.action_slot = slot
    st.blend_type = "COMBINE"
    st.extrapolation = "HOLD"
    return st


def _yaw(src, dst):
    d = Vector(dst) - Vector(src)
    return math.atan2(d.x, -d.y)              # скелет смотрит в −Y


def _hair_mat(mesh):
    for m in mesh.data.materials:
        if m and m.name.startswith("волосы"):
            return m
    return mesh.data.materials[0]


def braids(arm, mesh, c, n=2):
    """Косы (people их не делает): плетёная трубка из-за уха через плечо на грудь, крепится к кости шеи.
    n=2 — две косы спереди, n=1 — одна толстая на левом плече."""
    H = arm.data.bones[P + "HeadTop_End"].head_local.z / 1.0
    k = H / 1.70
    mat = _hair_mat(mesh)
    out = []
    for side in ((-1, 1) if n == 2 else (1,)):
        r0 = (0.024 if n == 2 else 0.032) * k
        pts = [Vector((side * 0.080, 0.015, 1.53)), Vector((side * 0.100, -0.010, 1.43)),
               Vector((side * 0.128, -0.120, 1.385)), Vector((side * 0.122, -0.225, 1.28)),
               Vector((side * 0.112, -0.240, 1.15)), Vector((side * 0.108, -0.236, 1.06 if n == 2 else 1.00))]
        pts = [Vector((p.x * k, p.y * k, p.z * k)) for p in pts]
        path = _catmull(pts, 8)
        rings = []
        L = sum((b - a).length for a, b in zip(path, path[1:]))
        acc = 0.0
        for j, p in enumerate(path):
            if j:
                acc += (p - path[j - 1]).length
            t = (path[min(j + 1, len(path) - 1)] - path[max(j - 1, 0)]).normalized()
            a = t.cross(Vector((0, 0, 1)) if abs(t.z) < 0.95 else Vector((1, 0, 0))).normalized()
            b = t.cross(a)
            u = acc / L
            plait = 0.82 + 0.18 * abs(math.sin(acc / (0.034 * k) * math.pi))      # звенья плетения
            r = r0 * (1.0 - 0.45 * u) * plait
            shift = a * (0.25 * r * math.sin(acc / (0.034 * k) * math.pi))
            rings.append([tuple(p + shift + a * math.cos(q) * r * 1.15 + b * math.sin(q) * r)
                          for q in (2 * math.pi * i / 8 for i in range(8))])
        o = _loft(f"{arm.name} коса {side}", rings, mat, c)
        # резинка и кисточка на конце
        e = path[-1]
        t = (path[-1] - path[-2]).normalized()
        tip = _loft(f"{arm.name} кисточка {side}", [[tuple(e + Vector((math.cos(q) * r0 * w, math.sin(q) * r0 * w, 0)) + t * d)
                                                      for q in (2 * math.pi * i / 8 for i in range(8))]
                                                     for d, w in ((0.0, 0.5), (0.02 * k, 0.75), (0.06 * k, 0.35))], mat, c)
        for ob in (o, tip):
            _parent_bone(ob, arm, "Neck", Matrix.Identity(4))
            ob.visible_shadow = False
            out.append(ob)
    return out


def build_giants(c, log=print):
    """Шесть великанов по кругу у CENTER. Высота ног (облачный пол) задаётся позже, по стеклу (place_floors).
    Возвращает {"hero": (arm, mesh), "all": [(name, arm, mesh, info)], "presser": (...)}."""
    actors.load_actions()
    out = []
    for i, (name, v, H, ang, R, role) in enumerate(GIANTS):
        arm, mesh = actors.make_actor(v, f"Великан {name}", c, вещи=False)
        s = H / people.ТЕЛА[v["тело"]]["H"]
        arm.scale = (s,) * 3
        a = math.radians(ang)
        xy = CENTER.xy + Vector((math.cos(a), math.sin(a))) * R
        arm.location = (xy.x, xy.y, HERO_FLOOR)
        arm.rotation_euler = (0, 0, _yaw(xy, CENTER.xy))
        mesh.visible_shadow = False
        sp = 0.55 + 0.05 * (i % 3)
        actors.play(arm, "idle", A - 60 - 23 * i, speed=sp, loop=True, end=ENTER + 10)
        if v.get("косы"):
            braids(arm, mesh, c, v["косы"])
        lean = LEAN_HERO if role == "hero" else LEAN
        k0 = {b: d * 0.75 for b, d in lean.items()}
        pose_layer(arm, [(A - 20, k0), (B + 6 * i, lean)], f"наклон {name}")
        info = {"scale": s, "H": H, "xy": xy, "yaw": arm.rotation_euler.z, "act": role, "angle": ang, "R": R}
        out.append((name, arm, mesh, info))
        log(f"великан {name}: рост {H:.0f} м, база {arm.get('база')}")
    return {"hero": (out[0][1], out[0][2]), "all": out, "presser": out[1]}


def place_floors(giants, zg):
    """Ноги: у всех, кроме героя, стекло на уровне пояса (0,55 роста)."""
    for name, arm, mesh, info in giants["all"]:
        if info["act"] != "hero":
            arm.location.z = zg - 0.55 * info["H"]
        info["floor"] = arm.location.z


def bone_world(arm, bone, frame, tail=False):
    sc = bpy.context.scene
    sc.frame_set(frame)
    pb = arm.pose.bones[P + bone]
    return arm.matrix_world @ (pb.tail if tail else pb.head)


# ───────────────────────── кисть героя ─────────────────────────

def _ring(cx, cy, cz, w, h, n=10, e=2.6):
    """Сечение пальца/ладони в плоскости XZ на высоте y (суперэллипс)."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        ca, sa = math.cos(a), math.sin(a)
        x = math.copysign(abs(ca) ** (2 / e), ca) * w / 2
        z = math.copysign(abs(sa) ** (2 / e), sa) * h / 2
        pts.append((cx + x, cy, cz + z))
    return pts


def _loft(name, rings, mat, c, u0=None):
    """Труба по кольцам; u0 — развёртка как у рукавов people (u = u0 + доля окружности × периметр, v — длина)."""
    v, f = [], []
    n = len(rings[0])
    for r in rings:
        v += r
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            f.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    f.append(tuple(reversed(range(n))))
    f.append(tuple((len(rings) - 1) * n + i for i in range(n)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)      # нормали наружу: свет снизу ложится на ладонь
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()
    if u0 is not None:
        per = [sum((Vector(r[i]) - Vector(r[(i + 1) % n])).length for i in range(n)) for r in rings]
        vv = [0.0]
        for a, b in zip(rings, rings[1:]):
            vv.append(vv[-1] + (Vector(a[0]) - Vector(b[0])).length)
        uv = me.uv_layers.new(name="UV")
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                k, i = divmod(vi, n)
                uv.data[li].uv = (u0 + i / n * per[k], vv[k])
    o = bpy.data.objects.new(name, me)
    c.objects.link(o)
    me.materials.append(mat)
    return o


def _phalanx(name, L, w, h, taper, mat, c, tip=False):
    """Звено пальца вдоль +Y от шарнира (0) до L; начало заходит в предыдущее звено, конец скруглён."""
    r = h / 2
    rings = [_ring(0, -0.55 * r, 0, w * 0.55, h * 0.5), _ring(0, -0.15 * r, 0, w * 0.92, h * 0.94),
             _ring(0, 0.25 * L, 0.0, w, h), _ring(0, 0.7 * L, 0.0, w * (1 + taper) / 2 * 1.02, h * (1 + taper) / 2)]
    rings += [_ring(0, L, 0, w * taper, h * taper)]
    if tip:
        rings += [_ring(0, L + 0.35 * r * taper, 0.0, w * taper * 0.82, h * taper * 0.8),
                  _ring(0, L + 0.72 * r * taper, 0.0, w * taper * 0.42, h * taper * 0.42)]
    else:
        rings += [_ring(0, L + 0.5 * r * taper, 0, w * taper * 0.6, h * taper * 0.55)]
    return _loft(name, rings, mat, c)


# пальцы в осях ладони (м, рост ~1,8 м): x — к мизинцу, y — к пальцам, z — тыльная сторона
FINGERS = {            # корень (x, y, z), длины фаланг, ширина, толщина
    "index": ((-0.031, 0.104, 0.0), (0.044, 0.026, 0.021), 0.0205, 0.0185),
    "middle": ((-0.0095, 0.108, 0.0), (0.048, 0.030, 0.022), 0.021, 0.019),
    "ring": ((0.0115, 0.104, -0.001), (0.045, 0.028, 0.021), 0.0195, 0.0178),
    "pinky": ((0.0305, 0.095, -0.002), (0.035, 0.021, 0.019), 0.0168, 0.0155),
}
THUMB = ((-0.026, 0.020, -0.010), (0.046, 0.033, 0.028), 0.026, 0.023)

# позы: палец → (развод, сгиб основной, средней, концевой фаланги), град; большой — (развод, сгиб, вращение, фаланги…)
POSES = {
    "relaxed": {"index": (3, -16, -24, -12), "middle": (0, -20, -30, -14), "ring": (-3, -24, -33, -15),
                "pinky": (-7, -28, -36, -16), "thumb": (30, -14, -45, -14, -12)},
    "open": {"index": (6, 6, -2, -2), "middle": (0, 5, -2, -2), "ring": (-6, 4, -2, -2), "pinky": (-12, 3, -3, -2),
             "thumb": (36, 2, -22, -6, -4)},
    "fist": {"index": (2, -88, -100, -58), "middle": (0, -90, -104, -60), "ring": (-2, -90, -104, -58),
             "pinky": (-5, -88, -100, -55), "thumb": (8, -32, -80, -34, -46)},
}


def _hand_frame(arm, S="Right"):
    """Оси ладони в покое скелета: матрица 4×4 armature-space. x — к мизинцу (правая), y — к пальцам, z — тыл."""
    b = arm.data.bones
    wrist = b[P + f"{S}Hand"].head_local
    a = (b[P + f"{S}HandIndex1"].head_local - wrist).normalized()
    z = Vector((0, 0, 1))
    z = (z - a * z.dot(a)).normalized()
    x = a.cross(z)
    M = Matrix((x, a, z)).transposed().to_4x4()
    M.translation = wrist
    return M


def _mask_mitten(mesh):
    """Прячет варежку правой руки (вершины с весом кисти) маской."""
    gi = {g.index: g.name for g in mesh.vertex_groups}
    grp = mesh.vertex_groups.new(name="_варежка")
    ids, ext = [], []
    for v in mesh.data.vertices:
        s = sum(g.weight for g in v.groups if gi.get(g.group, "").startswith(P + "RightHand"))
        if s > 0.4:
            ids.append(v.index)
            ext.append(v.co.x)
    grp.add(ids, 1.0, "REPLACE")
    m = mesh.modifiers.new("Без варежки", "MASK")
    m.vertex_group = grp.name
    m.invert_vertex_group = True
    return (max(ext) - min(ext)) if ext else 0.25


def _parent_bone(ob, arm, bone, M):
    """ob в осях скелета (M, покой) — прикрепить к кости, как people-вещи в actors.attach_props."""
    b = arm.data.bones[P + bone]
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = b.name
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted() @ M


def _skin(mesh):
    for m in mesh.data.materials:
        if m and m.name.startswith("кожа"):
            return m
    return mesh.data.materials[0]


def build_hand(hero, c, log=print):
    """Кисть с пальцами для героя-великана: варежка скрыта, звенья на кости RightHand. Ключи поз и подъёма."""
    arm, mesh = hero
    ext = _mask_mitten(mesh)
    k = max(0.85, min(1.3, ext / 0.205))          # варежка у людей крупнее настоящей кисти — подгоняем
    M = _hand_frame(arm)
    skin = _skin(mesh)
    S = Matrix.Scale(k, 4)
    # ладонь: от запястья к костяшкам, к большому пальцу толще
    rings = [_ring(0.0, -0.004, -0.002, 0.058, 0.036, 12), _ring(0.0, 0.012, -0.002, 0.066, 0.034, 12),
             _ring(-0.002, 0.035, -0.003, 0.076, 0.034, 12), _ring(0.0, 0.075, -0.003, 0.086, 0.031, 12),
             _ring(0.0, 0.100, -0.002, 0.086, 0.026, 12), _ring(0.0, 0.112, -0.004, 0.072, 0.018, 12)]
    palm = _loft("Кисть ладонь", rings, skin, c)
    _parent_bone(palm, arm, "RightHand", M @ S)
    # рукав худи до запястья: закрывает открытую манжету (без масштаба кисти — по рукаву)
    cloth = next((m for m in mesh.data.materials if m and m.name.split(".")[0] in ("худи", "пуховик", "куртка", "пальто", "парка")),
                 mesh.data.materials[0])
    cuff = _loft("Кисть манжета", [_ring(0.0, -0.20, -0.002, 0.100, 0.092, 12), _ring(0.0, -0.06, -0.002, 0.104, 0.094, 12),
                                   _ring(0.0, -0.018, -0.002, 0.096, 0.084, 12), _ring(0.0, -0.006, -0.002, 0.084, 0.068, 12),
                                   _ring(0.0, 0.004, -0.002, 0.070, 0.050, 12)], cloth, c, u0=people.СДВИГ_РУКАВА)
    _parent_bone(cuff, arm, "RightHand", M)
    parts = {"palm": palm, "cuff": cuff}

    def chain(key, root, lens, w, h, rmode="YXZ"):
        prev, out = palm, []
        pos = Vector(root)
        for j, L in enumerate(lens):
            taper = 0.9 if j < len(lens) - 1 else 0.78
            o = _phalanx(f"Кисть {key} {j + 1}", L, w * (1 - 0.06 * j), h * (1 - 0.07 * j), taper, skin, c,
                         tip=j == len(lens) - 1)
            o.parent = prev
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.location = pos
            o.rotation_mode = rmode
            out.append(o)
            prev, pos = o, Vector((0, L, 0))
        return out

    for key, (root, lens, w, h) in FINGERS.items():
        parts[key] = chain(key, root, lens, w, h)
    parts["thumb"] = chain("thumb", THUMB[0], THUMB[1], THUMB[2], THUMB[3])
    for o in [palm, cuff] + [x for v in parts.values() if isinstance(v, list) for x in v]:
        o.visible_shadow = False
    log(f"кисть: масштаб {k:.2f} (варежка {ext:.3f} м)")
    return parts


def key_pose(parts, pose, frame, mix=None):
    """Ключ позы pose (или смеси {поза: доля}) на кадре frame: вращения всех звеньев."""
    w = mix or {pose: 1.0}

    def val(f, i):
        return sum(POSES[p][f][i] * a for p, a in w.items())
    for f in ("index", "middle", "ring", "pinky"):
        ph = parts[f]
        ph[0].rotation_euler = (math.radians(val(f, 1)), 0, math.radians(val(f, 0)))
        ph[1].rotation_euler = (math.radians(val(f, 2)), 0, 0)
        ph[2].rotation_euler = (math.radians(val(f, 3)), 0, 0)
        for o in ph:
            o.keyframe_insert("rotation_euler", frame=frame)
    th = parts["thumb"]
    th[0].rotation_euler = (math.radians(val("thumb", 1)), math.radians(val("thumb", 2)), math.radians(val("thumb", 0)))
    th[1].rotation_euler = (math.radians(val("thumb", 3)), 0, 0)
    th[2].rotation_euler = (math.radians(val("thumb", 4)), 0, 0)
    for o in th:
        o.keyframe_insert("rotation_euler", frame=frame)


def animate_hand(parts):
    """Расслабленная → открытая ладонь «стоп» при подъёме → кулак (FIST) и держит до конца."""
    key_pose(parts, "relaxed", A - 5)
    key_pose(parts, "relaxed", RAISE[0] + 2)
    key_pose(parts, "open", RAISE[1] - 2)
    key_pose(parts, "open", FIST[0])
    key_pose(parts, None, FIST[0] + 3, {"open": 0.62, "fist": 0.38})
    key_pose(parts, "fist", FIST[1] - 1)
    key_pose(parts, None, FIST[1] + 1, {"fist": 1.04, "open": -0.04})    # дожим
    key_pose(parts, "fist", ENTER + 2)


# поднятая рука (оси скелета в покое, лицом в −Y, правая сторона — −X)
def _empty(arm, name, loc):
    e = bpy.data.objects.new(name, None)
    arm.users_collection[0].objects.link(e)
    e.empty_display_size = 0.05
    e.parent = arm
    e.location = loc
    return e


def _local(arm, world):
    return arm.matrix_world.inverted() @ world


def reach_arm(arm, side, fingers_dir, palm_dir, path, infl, pole_off, log=print, tag="рука"):
    """Рука по пути запястья path = [(кадр, точка в осях скелета)]: IK предплечья (цепочка 2) и Copy Rotation
    кисти (пальцы по fingers_dir, ладонь по palm_dir, оси скелета). infl — [(кадр, влияние)].
    pole_off — полюс локтя от плеча (оси скелета). Возвращает (цель, ik)."""
    S = side
    sc = bpy.context.scene
    f_end = path[-1][0]
    sh = _local(arm, bone_world(arm, f"{S}Arm", min(f_end, ENTER)))
    tgt = _empty(arm, f"{arm.name} цель {tag}", path[0][1])
    pole = _empty(arm, f"{arm.name} локоть {tag}", sh + pole_off)
    H0 = _hand_frame(arm, S).to_3x3()
    a = fingers_dir.normalized()
    z = -palm_dir.normalized()
    z = (z - a * z.dot(a)).normalized()
    D = Matrix((a.cross(z), a, z)).transposed()
    R0 = arm.data.bones[P + f"{S}Hand"].matrix_local.to_3x3()
    rot = _empty(arm, f"{arm.name} поворот {tag}", path[0][1])
    rot.rotation_mode = "QUATERNION"
    rot.rotation_quaternion = (D @ H0.transposed() @ R0).to_quaternion()
    fa = arm.pose.bones[P + f"{S}ForeArm"]
    ik = fa.constraints.new("IK")
    ik.target, ik.pole_target = tgt, pole
    ik.chain_count = 2
    ik.use_tail = True
    hand = arm.pose.bones[P + f"{S}Hand"]
    cr = hand.constraints.new("COPY_ROTATION")
    cr.target = rot
    cr.mix_mode = "REPLACE"
    cr.target_space = cr.owner_space = "WORLD"
    for f, p in path:
        tgt.location = p
        tgt.keyframe_insert("location", frame=f)
    for con in (ik, cr):
        for f, v in infl:
            con.influence = v
            con.keyframe_insert("influence", frame=f)
    fe = min(f_end, ENTER)
    sc.frame_set(fe)
    best = None
    for ang in (-90, 0, 90, 180):
        ik.pole_angle = math.radians(ang)
        bpy.context.view_layer.update()
        el = arm.matrix_world @ arm.pose.bones[P + f"{S}ForeArm"].head
        d = (el - pole.matrix_world.translation).length
        if best is None or d < best[0]:
            best = (d, ang)
    ik.pole_angle = math.radians(best[1])
    bpy.context.view_layer.update()
    err = (arm.matrix_world @ hand.head - tgt.matrix_world.translation).length / arm.scale.x
    log(f"{tag}: полюс {best[1]}°, промах запястья {err * 100:.1f} см (в росте скелета)")
    return tgt, ik


def raise_palm(arm, log=print):
    """Герой поднимает правую ладонь «стоп» высоко над консолью (на уровне плеча, ладонью вниз-вперёд,
    к городу и камере снизу), потом сжимает кулак и чуть «припечатывает» им вперёд-вниз."""
    sh = _local(arm, bone_world(arm, "RightArm", RAISE[1]))
    fk = _local(arm, bone_world(arm, "RightHand", RAISE[0]))
    end = sh + Vector((0.13, -0.38, -0.04))          # вперёд и к середине: снизу ладонь перед лицом, над консолью
    mid = (fk + end) / 2 + Vector((0.0, 0.0, 0.06))
    push = Vector((0.0, -0.035, -0.03))
    path = [(RAISE[0], fk), (RAISE[0] + 7, mid), (RAISE[1], end), (FIST[0], end),
            (FIST[1] + 1, end + push), (ENTER + 2, end + push)]
    fdir = Vector((0.0, -1.0, 0.30))
    pdir = Vector((0.0, -0.55, -0.85))
    return reach_arm(arm, "Right", fdir, pdir, path, [(RAISE[0], 0.0), (RAISE[0] + 3, 1.0)],
                     Vector((-0.30, 0.10, -0.25)), log, "ладонь героя")


def press_button(arm, button_world, log=print):
    """Девочка тянется правой рукой к кнопке на стекле: кончик варежки (палец) на кнопке в PRESS."""
    fk = _local(arm, bone_world(arm, "RightHand", REACH[0]))
    goal = _local(arm, button_world)
    fdir = Vector((0.0, -0.55, -1.0))
    pdir = Vector((0.0, 0.6, -0.4))
    wrist = goal - fdir.normalized() * 0.20
    tgt = None
    for it in range(3):
        hover = wrist + Vector((0.0, 0.03, 0.06))
        path = [(REACH[0], fk), (REACH[0] + 5, (fk + hover) / 2 + Vector((0, -0.04, 0.05))), (PRESS - 2, hover),
                (PRESS, wrist), (ENTER + 2, wrist)]
        if tgt is None:
            tgt, ik = reach_arm(arm, "Right", fdir, pdir, path, [(REACH[0], 0.0), (REACH[0] + 4, 1.0)],
                                Vector((-0.25, 0.12, -0.15)), log, "кнопка")
        else:
            tgt.animation_data_clear()
            for f, p in path:
                tgt.location = p
                tgt.keyframe_insert("location", frame=f)
        tip = _local(arm, bone_world(arm, "RightHandIndex3", PRESS, tail=True))
        wrist = wrist + (goal - tip)
    tip = bone_world(arm, "RightHandIndex3", PRESS, tail=True)
    log(f"кнопка: палец от кнопки {(tip - button_world).length:.1f} м")
    return tip


# ───────────────────────── цифровая панель ─────────────────────────

GLYPHS = {  # 5×7
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "A": "01110 10001 10001 11111 10001 10001 10001", "C": "01110 10001 10000 10000 10000 10001 01110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    ".": "00000 00000 00000 00000 00000 01100 01100", ":": "00000 01100 01100 00000 01100 01100 00000",
}
ATLAS_N = 64           # клеток по каждой стороне атласа
CELL = (8, 12)         # пикселей на клетку


def digits_image():
    img = bpy.data.images.get("_цифры")
    if img:
        return img
    rnd = np.random.default_rng(7)
    cw, ch = CELL
    W, H = ATLAS_N * cw, ATLAS_N * ch
    arr = np.zeros((H, W), dtype=np.float32)
    keys = list(GLYPHS)
    prob = np.array([3.0 if k.isdigit() else (1.0 if k.isalpha() else 0.4) for k in keys])
    prob /= prob.sum()
    for r in range(ATLAS_N):
        for cc in range(ATLAS_N):
            if rnd.random() < 0.12:
                continue
            g = GLYPHS[keys[rnd.choice(len(keys), p=prob)]].split()
            for gy, row in enumerate(g):
                for gx, ch_ in enumerate(row):
                    if ch_ == "1":
                        y = r * ch + 2 + gy
                        arr[H - 1 - y, cc * cw + 1 + gx] = 1.0
    rgba = np.stack([arr, arr, arr, np.ones_like(arr)], -1)
    img = bpy.data.images.new("_цифры", W, H, alpha=False, float_buffer=False)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    img.colorspace_settings.name = "Non-Color"
    return img


class _N:
    """Короткая запись узлов материала."""

    def __init__(self, mat):
        self.nt = mat.node_tree
        for n in list(self.nt.nodes):
            if n.bl_idname != "ShaderNodeOutputMaterial":
                self.nt.nodes.remove(n)
        self.out = kit.first(self.nt, "ShaderNodeOutputMaterial")

    def n(self, t, **inp):
        node = self.nt.nodes.new(t)
        for k, v in inp.items():
            self.set(node.inputs[k], v)
        return node

    def set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v

    def m(self, op, a, b=None, clamp=False):
        node = self.nt.nodes.new("ShaderNodeMath")
        node.operation, node.use_clamp = op, clamp
        self.set(node.inputs[0], a)
        if b is not None:
            self.set(node.inputs[1], b)
        return node.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        node = self.nt.nodes.new("ShaderNodeMix")
        node.data_type, node.blend_type = "RGBA", blend
        self.set(node.inputs[0], fac)
        self.set(node.inputs[6], a)
        self.set(node.inputs[7], b)
        return node.outputs[2]

    def value(self, name, v=0.0):
        node = self.nt.nodes.new("ShaderNodeValue")
        node.name = node.label = name
        node.outputs[0].default_value = v
        return node

    def frame(self):
        node = self.value("кадр")
        d = node.outputs[0].driver_add("default_value").driver
        d.type = "SCRIPTED"
        d.expression = "frame"
        return node.outputs[0]

    def wave(self, centre):
        """Кольцо волны: 0..1 вокруг centre на радиусе «волна» (Value с ключами) и затухание «волна сила»."""
        geo = self.n("ShaderNodeNewGeometry")
        dist = self.n("ShaderNodeVectorMath")
        dist.operation = "DISTANCE"
        self.set(dist.inputs[0], geo.outputs["Position"])
        dist.inputs[1].default_value = centre
        r = self.value("волна", -100.0)
        k = self.value("волна сила", 0.0)
        x = self.m("DIVIDE", self.m("SUBTRACT", dist.outputs["Value"], r.outputs[0]), 34.0)
        ring = self.m("MULTIPLY", self.m("POWER", self.m("MAXIMUM", self.m("SUBTRACT", 1.0, self.m("ABSOLUTE", x)), 0.0), 2.0),
                      k.outputs[0])
        # за фронтом остаётся слабое свечение
        return ring


def _wave_keys(mat, r_frames, r_max, strength=1.0):
    nt = mat.node_tree
    r = nt.nodes["волна"].outputs[0]
    k = nt.nodes["волна сила"].outputs[0]
    f0, f1 = r_frames
    for f in range(f0 - 1, f1 + 3):
        u = min(1.0, max(0.0, (f - f0) / float(f1 - f0)))
        r.default_value = -60.0 if f < f0 else r_max * (1 - (1 - u) ** 1.6)
        r.keyframe_insert("default_value", frame=f)
        k.default_value = 0.0 if f < f0 else strength
        k.keyframe_insert("default_value", frame=f)


def _catmull(pts, n):
    """Плавная кривая через точки (Catmull-Rom), n отсчётов на участок."""
    P_ = [pts[0] * 2 - pts[1]] + list(pts) + [pts[-1] * 2 - pts[-2]]
    out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for j in range(n):
            t = j / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1].copy())
    return out


PANEL_W = 82.0         # масштаб «хвоста» колонок цифр, м
CELL_M = (7.5, 11.0)    # клетка цифры на стекле, м


def button_point(giants, zg):
    """Где на стекле кнопка девочки: впереди её плеча на уровне стекла, внутри круга."""
    name, arm, mesh, info = giants["presser"]
    sh = bone_world(arm, "RightArm", PRESS)
    fwd = Vector((math.sin(info["yaw"]), -math.cos(info["yaw"]), 0.0))
    p = Vector((sh.x, sh.y, zg)) + fwd * (0.16 * info["H"])
    r = (p.xy - GLASS_C.xy).length
    if r > GLASS_R - 40.0:
        p.xy = GLASS_C.xy + (p.xy - GLASS_C.xy) * ((GLASS_R - 40.0) / r)
    return p


def constant_keys(idb):
    """Ступенчатые ключи у всех кривых анимации idb (мигание курсора и т. п.)."""
    ad = idb.animation_data
    if not ad or not ad.action:
        return
    a = ad.action
    try:
        fcs = [fc for ly in a.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]
    except AttributeError:
        fcs = list(a.fcurves)
    for fc in fcs:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


class _Station:
    """Пульт-станция на консоли: оси u (по касательной), w (наружу, к великану), z вверх; начало — центр станции."""

    def __init__(self, ctr, rad):
        self.c = Vector(ctr)
        self.w = Vector((rad.x, rad.y, 0)).normalized()
        self.u = Vector((0, 0, 1)).cross(self.w).normalized()

    def pt(self, u, w, z=0.0):
        return self.c + self.u * u + self.w * w + Vector((0, 0, z))

    def box(self, m, u0, u1, w0, w1, z0, z1):
        P = self.pt
        m.hexa([P(u0, w0, z0), P(u1, w0, z0), P(u1, w1, z0), P(u0, w1, z0),
                P(u0, w0, z1), P(u1, w0, z1), P(u1, w1, z1), P(u0, w1, z1)])

    def frame(self, m, u0, u1, w0, w1, z, r=0.6):
        cs = [self.pt(u0, w0, z), self.pt(u1, w0, z), self.pt(u1, w1, z), self.pt(u0, w1, z)]
        for a, b in zip(cs, cs[1:] + cs[:1]):
            m.tube(a, b, r, r, n=5)

    def rot(self):
        return math.atan2(self.u.y, self.u.x)


def _text(c, name, body, size, mat, st, u, w, z, ext=0.12):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = size * ext
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    o = bpy.data.objects.new(name, cu)
    c.objects.link(o)
    o.location = st.pt(u, w, z)
    o.rotation_euler = (0, 0, st.rot())
    cu.materials.append(mat)
    o.visible_shadow = False
    return o


def _solid(name, col, rough=0.35, metal=0.5, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*col, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    return m


def build_console(giants, zg, btn, c, map_image=None, log=print):
    """Прозрачная пульт-консоль над городом: у каждого великана своя станция — тумблеры, рычаги-ползунки,
    поля ввода с текстом и мигающим курсором, окна с графиками и таблицами, мини-карта с маршрутами,
    индикаторы; у девочки — большая кнопка запуска. Всё объёмное, видно и снизу, и сбоку."""
    from location import Mesh
    C = GLASS_C
    up = Vector((0, 0, 1))
    # прозрачный диск-основа: тонкая сетка и обод (без бегущих цифр)
    rings, seg = 12, 128
    v, f = [(C.x, C.y, zg)], []
    for i in range(1, rings + 1):
        r = GLASS_R * i / rings
        v += [(C.x + r * math.cos(2 * math.pi * j / seg), C.y + r * math.sin(2 * math.pi * j / seg), zg) for j in range(seg)]
    for j in range(seg):
        f.append((0, 1 + j, 1 + (j + 1) % seg))
    for i in range(rings - 1):
        b0, b1 = 1 + i * seg, 1 + (i + 1) * seg
        for j in range(seg):
            jj = (j + 1) % seg
            f.append((b0 + j, b1 + j, b1 + jj, b0 + jj))
    me = bpy.data.meshes.new("Консоль стекло")
    me.from_pydata(v, [], f)
    uv = me.uv_layers.new(name="UV")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x - C.x + 3000.0, co.y - C.y + 3000.0)
    me.update()
    glass = bpy.data.objects.new("Консоль стекло", me)
    c.objects.link(glass)
    m_glass = panel_material(btn, edges=False, digits=False)
    me.materials.append(m_glass)
    glass.visible_shadow = False

    WHITE, BLUE, AMBER = (0.88, 0.94, 1.0), (0.45, 0.72, 1.0), (1.0, 0.6, 0.22)
    m_w = _glow_mat("Консоль белый", WHITE, 4.0, btn)
    m_b = _glow_mat("Консоль голубой", BLUE, 4.5, btn)
    m_a = _glow_mat("Консоль янтарь", AMBER, 5.0, btn)
    m_body = _solid("Консоль корпус", (0.10, 0.15, 0.24), alpha=0.38)
    m_lamp = _keys_mat("Консоль лампы", btn)
    M = {k: Mesh() for k in ("w", "b", "a", "body", "lamp")}
    lamp_cols = []

    def lamp(st, u, w, r, col, z=0.0):
        k0 = len(M["lamp"].v)
        M["lamp"].tube(st.pt(u, w, z), st.pt(u, w, z + r * 0.8), r, r * 0.8, n=8)
        lamp_cols.extend([col] * (len(M["lamp"].f) - len(lamp_cols)))
        del k0

    # обод: светлая окружность, засечки и кольцо индикаторов
    rim = [Vector((C.x + GLASS_R * math.cos(2 * math.pi * j / 160), C.y + GLASS_R * math.sin(2 * math.pi * j / 160), zg))
           for j in range(160)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        M["w"].tube(a, b, 1.4, 1.4, n=6, caps=False)
    rnd = random.Random(9)
    for j in range(48):
        ang = 2 * math.pi * (j + 0.5) / 48
        d = Vector((math.cos(ang), math.sin(ang), 0))
        st = _Station(C + d * (GLASS_R - 16) + up * zg, d)
        lamp(st, 0, 0, 3.2, (AMBER, BLUE, WHITE)[j % 3])
    cursors, sliders, toggles = [], [], []
    stations = {}
    for name, arm, mesh, info in giants["all"]:
        d = (info["xy"] - C.xy).normalized().to_3d()
        if info["act"] == "press":
            ctr = Vector((btn.x, btn.y, zg)) - d * 6.0
        elif info["act"] == "hero":                     # ближе к центру: снизу не закрывает лицо героя
            ctr = C + d * 150.0 + up * zg
        else:
            ctr = C + d * (GLASS_R - 115.0) + up * zg
        st = _Station(ctr, d)
        stations[name] = st
        # плита станции и рамка
        st.box(M["body"], -82, 82, -52, 52, 0.0, 2.2)
        st.frame(M["w"], -82, 82, -52, 52, 2.4, 0.8)
        role = {"hero": "map", "press": "launch", "Второй": "input", "Запад": "sliders",
                "Восток": "table", "Край": "toggles"}.get(info["act"]) or \
            {"Второй": "input", "Запад": "sliders", "Восток": "table", "Край": "toggles"}[name]
        if role == "map":
            # мини-карта города с маршрутами (картинка карты) и окно графика
            o = _map_tile(c, "Консоль мини-карта", st, -76, 22, -46, 34, 2.6, map_image)
            st.frame(M["b"], -76, 22, -46, 34, 2.8, 0.6)
            st.box(M["body"], 30, 78, -46, 10, 2.2, 3.0)
            st.frame(M["w"], 30, 78, -46, 10, 3.2, 0.45)
            pts = [st.pt(33 + i * 2.2, -40 + 22 + 16 * math.sin(i * 0.55) * math.exp(-i * 0.02) + rnd.uniform(-2, 2), 3.6)
                   for i in range(20)]
            for a_, b_ in zip(pts, pts[1:]):
                M["a"].tube(a_, b_, 0.7, 0.7, n=5)
            for i in range(6):                                  # столбики
                h = rnd.uniform(4, 22)
                st.box(M["b"], 33 + i * 7.5, 38 + i * 7.5, 16, 16 + h * 0.0 + 4, 2.4, 2.4 + h)
            _text(c, "Консоль подпись карты", "МАРШРУТЫ  3, 5, 13, 19, 45", 6.0, m_w, st, -27, 42, 2.6)
            _text(c, "Консоль подпись графика", "ПОТОК  1240 ЧЕЛ/Ч", 4.2, m_a, st, 54, 30, 2.6)
        elif role == "launch":
            _text(c, "Консоль старт", "ЗАПУСК", 9.0, m_a, st, 44, 30, 2.6)
            for i in range(8):                                  # тумблеры
                u = 26 + (i % 4) * 13
                w = -12 - (i // 4) * 22
                st.box(M["body"], u - 4, u + 4, w - 5, w + 5, 2.2, 5.0)
                toggles.append((st, u, w, 1 if rnd.random() < 0.5 else -1))
                lamp(st, u, w + 8, 1.6, AMBER if i % 3 else BLUE, 2.4)
            # большая кнопка: корпус, защитное кольцо, подпись
            M["body"].tube(btn - up * 1.0, btn + up * 3.5, 17.0, 17.0, n=24)
            ring = [btn + up * 4.2 + Vector((math.cos(2 * math.pi * j / 40), math.sin(2 * math.pi * j / 40), 0)) * 18.5
                    for j in range(40)]
            for a_, b_ in zip(ring, ring[1:] + ring[:1]):
                M["w"].tube(a_, b_, 1.2, 1.2, n=6, caps=False)
            for j in range(6):
                ang = 2 * math.pi * j / 6
                dd = Vector((math.cos(ang), math.sin(ang), 0))
                M["w"].tube(btn + dd * 18.5 + up * 4.2, btn + dd * 22.0 + up * 1.0, 0.9, 0.9, n=5)
        elif role == "input":
            for k_, txt in enumerate(("ОСТАНОВКА: РОЖДЕСТВЕНСКАЯ", "ИНТЕРВАЛ: 6 МИН", "АВТОБУСОВ: +4")):
                w = 30 - k_ * 24
                st.box(M["body"], -74, 74, w - 9, w + 9, 2.2, 3.4)
                st.frame(M["b"], -74, 74, w - 9, w + 9, 3.6, 0.5)
                _text(c, f"Консоль поле {name} {k_}", txt, 6.2, m_w, st, -4, w, 3.8)
                cur = Mesh()
                st.box(cur, 66, 69, w - 6, w + 6, 3.6, 5.0)
                cursors.append(cur.obj(f"Консоль курсор {name} {k_}", None, c))
        elif role == "sliders":
            for i in range(7):
                u = -66 + i * 19
                st.box(M["b"], u - 1.2, u + 1.2, -40, 30, 2.4, 3.6)          # прорезь
                pos = rnd.uniform(-32, 22)
                knob = Mesh()
                st.box(knob, u - 6, u + 6, -4, 4, 2.4, 9.0)
                ko = knob.obj(f"Консоль ползунок {name} {i}", m_body, c)
                kt = Mesh()
                st.box(kt, u - 6.2, u + 6.2, -1.2, 1.2, 9.0, 9.8)
                kto = kt.obj(f"Консоль ползунок метка {name} {i}", m_a if i % 2 else m_w, c)
                kto.parent = ko
                sliders.append((ko, st, pos, rnd.uniform(-20, 20)))
                _text(c, f"Консоль шкала {name} {i}", f"{rnd.randint(10, 99)}", 4.0, m_b, st, u, 40, 2.6)
        elif role == "table":
            st.box(M["body"], -74, 74, -44, 44, 2.2, 3.0)
            rows = ["МАРШР  ИНТ  ЗАГР", "45     6    97%", "13     9    88%", "19     7    91%", "5      12   76%"]
            for k_, line in enumerate(rows):
                _text(c, f"Консоль таблица {k_}", line, 6.0, m_a if k_ == 0 else m_w, st, -6, 34 - k_ * 16, 3.2)
            for k_ in range(6):
                lamp(st, 66, -34 + k_ * 13, 2.4, (BLUE, WHITE, AMBER)[k_ % 3], 3.0)
        elif role == "toggles":
            for i in range(14):
                u = -66 + (i % 7) * 21
                w = 18 - (i // 7) * 34
                st.box(M["body"], u - 5, u + 5, w - 6, w + 6, 2.2, 5.5)
                toggles.append((st, u, w, 1 if rnd.random() < 0.6 else -1))
                lamp(st, u, w + 10, 1.8, BLUE if i % 4 else AMBER, 2.4)
            _text(c, "Консоль режим", "РЕЖИМ  АВТО", 5.0, m_b, st, 0, 46, 2.6)
    # рычажки тумблеров: наклонный стержень с шариком
    for st, u, w, sgn in toggles:
        base = st.pt(u, w, 5.0)
        tip = st.pt(u, w + sgn * 6.0, 16.5)
        M["w"].tube(base, tip, 1.3, 1.0, n=6)
        M["a"].tube(tip, tip + (tip - base).normalized() * 3.0, 2.2, 2.0, n=8)
    objs = {}
    for k, mat in (("w", m_w), ("b", m_b), ("a", m_a), ("body", m_body)):
        if M[k].f:
            objs[k] = M[k].obj(f"Консоль {k}", mat, c)
            objs[k].visible_shadow = False
    o_l = M["lamp"].obj("Консоль лампы", m_lamp, c)
    ca = o_l.data.color_attributes.new("цвет", "FLOAT_COLOR", "CORNER")
    for poly in o_l.data.polygons:
        col = lamp_cols[min(poly.index, len(lamp_cols) - 1)]
        for li in poly.loop_indices:
            ca.data[li].color = (*col, 1.0)
    o_l.visible_shadow = False
    # мигающие курсоры
    m_cur = _glow_mat("Консоль курсор", WHITE, 7.0, btn)
    e = kit.first(m_cur.node_tree, "ShaderNodeEmission").inputs["Strength"]
    for fr in range(A - 2, ENTER + 4, 6):
        e.default_value = 9.0 if (fr // 6) % 2 == 0 else 0.0
        e.keyframe_insert("default_value", frame=fr)
    constant_keys(m_cur.node_tree)
    for o in cursors:
        o.data.materials.append(m_cur)
        o.visible_shadow = False
    # ползунки медленно едут
    for ko, st, pos, dv in sliders:
        for fr, k in ((A, 0.0), (ENTER, 1.0)):
            ko.location = st.w * (pos + dv * k)
            ko.keyframe_insert("location", frame=fr)
    # кнопка запуска: светящаяся шапка, опускается при нажатии
    cap = Mesh()
    cap.tube(Vector((0, 0, 0)), Vector((0, 0, 3.0)), 12.5, 11.5, n=24)
    m_big = _glow_mat("Консоль кнопка запуска", AMBER, 9.0, btn)
    o_b = cap.obj("Консоль кнопка запуска", m_big, c)
    o_b.visible_shadow = False
    for fr, z in ((PRESS - 1, 3.5), (PRESS, 1.5), (ENTER + 3, 1.5)):
        o_b.location = btn + up * z
        o_b.keyframe_insert("location", frame=fr)
    e = kit.first(m_big.node_tree, "ShaderNodeEmission").inputs["Strength"]
    for fr, v_ in ((PRESS - 8, 7.0), (PRESS - 4, 10.0), (PRESS - 1, 8.0), (PRESS, 160.0), (PRESS + 2, 100.0), (ENTER + 2, 60.0)):
        e.default_value = v_
        e.keyframe_insert("default_value", frame=fr)
    ld = bpy.data.lights.new("Кнопка вспышка", "POINT")
    ld.color, ld.shadow_soft_size, ld.use_shadow = (1.0, 0.8, 0.55), 14.0, False
    ld.volume_factor = 0.0
    lo = bpy.data.objects.new(ld.name, ld)
    c.objects.link(lo)
    lo.location = btn + up * 10.0
    for fr, v_ in ((PRESS - 1, 0.0), (PRESS, 3.0e7), (PRESS + 2, 1.8e7), (ENTER + 2, 0.8e7)):
        ld.energy = v_
        ld.keyframe_insert("energy", frame=fr)
    r_max = (btn.xy - C.xy).length + GLASS_R
    for m in (m_glass, m_w, m_b, m_a, m_lamp, m_big):
        _wave_keys(m, WAVE_PANEL, r_max, 1.0)
    # надписи и мини-карта снизу читаются прямо: зеркальные копии под плитами станций
    under = 0
    for o in [x for x in c.objects if x.name.startswith("Консоль") and x.type == "FONT"]:
        d = o.copy()
        c.objects.link(d)
        d.name = o.name + " снизу"
        d.location.z = zg - 1.2
        d.scale.x = -o.scale.x
        under += 1
    tile = c.objects.get("Консоль мини-карта")
    if tile:
        d = tile.copy()
        d.data = tile.data.copy()
        c.objects.link(d)
        d.name = "Консоль мини-карта снизу"
        for v_ in d.data.vertices:
            v_.co.z = zg - 1.2
        for l_ in d.data.uv_layers[0].data:
            l_.uv = (1.0 - l_.uv[0], l_.uv[1])
        under += 1
    log(f"консоль: z {zg:.0f} м, радиус {GLASS_R:.0f}, станций {len(stations)}, тумблеров {len(toggles)}, "
        f"копий надписей снизу {under}, "
        f"ползунков {len(sliders)}, полей ввода {len(cursors)}, кнопка {tuple(round(x) for x in btn)}")
    return {"glass": glass, "button": o_b, "button_pos": btn, "materials": [m_glass, m_w, m_b, m_a, m_big], "z": zg,
            "stations": stations}


def _map_tile(c, name, st, u0, u1, w0, w1, z, image):
    """Прямоугольник с картой города (картинка) на станции."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(st.pt(u0, w0, z)), tuple(st.pt(u1, w0, z)), tuple(st.pt(u1, w1, z)), tuple(st.pt(u0, w1, z))],
                   [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UV")
    for li, q in zip(range(4), ((0.15, 0.15), (0.85, 0.15), (0.85, 0.85), (0.15, 0.85))):
        uv.data[li].uv = q
    o = bpy.data.objects.new(name, me)
    c.objects.link(o)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    N = _N(mat)
    e = N.n("ShaderNodeEmission")
    if image is not None:
        t = N.n("ShaderNodeTexImage")
        t.image = image
        N.set(e.inputs["Color"], t.outputs["Color"])
    else:
        e.inputs["Color"].default_value = (0.2, 0.3, 0.5, 1.0)
    e.inputs["Strength"].default_value = 2.2
    N.set(N.out.inputs["Surface"], e.outputs[0])
    me.materials.append(mat)
    o.visible_shadow = False
    return o


def panel_material(centre, edges=True, digits=True):
    """Стекло панели: почти прозрачное, колонки бегущих цифр (атлас), лёгкая сетка, волна от кнопки."""
    mat = bpy.data.materials.new("Панель стекло")
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = False
    N = _N(mat)
    uvn = N.n("ShaderNodeUVMap")
    uvn.uv_map = "UV"
    sep = N.n("ShaderNodeSeparateXYZ")
    N.set(sep.inputs[0], uvn.outputs[0])
    u, v = sep.outputs[0], sep.outputs[1]                    # метры вдоль и поперёк
    cw, ch = CELL_M
    col = N.m("FLOOR", N.m("DIVIDE", u, cw))
    lx = N.m("FRACT", N.m("DIVIDE", u, cw))
    rnd1 = N.n("ShaderNodeTexWhiteNoise")
    rnd1.noise_dimensions = "1D"
    N.set(rnd1.inputs["W"], col)
    h1 = rnd1.outputs["Value"]
    rnd2 = N.n("ShaderNodeTexWhiteNoise")
    rnd2.noise_dimensions = "1D"
    N.set(rnd2.inputs["W"], N.m("ADD", col, 17.3))
    h2 = rnd2.outputs["Value"]
    fr = N.frame()
    speed = N.m("ADD", 0.08, N.m("MULTIPLY", h1, 0.32))       # клеток за кадр
    # цифры едут вниз по ленте (к нижней кромке, v растёт вверх по наклону)
    rv = N.m("ADD", N.m("DIVIDE", v, ch), N.m("ADD", N.m("MULTIPLY", fr, speed), N.m("MULTIPLY", h2, 64.0)))
    row = N.m("FLOOR", rv)
    ly = N.m("FRACT", rv)
    tu = N.m("DIVIDE", N.m("ADD", N.m("MODULO", col, float(ATLAS_N)), lx), float(ATLAS_N))
    tv = N.m("DIVIDE", N.m("ADD", N.m("MODULO", N.m("ADD", N.m("MODULO", row, float(ATLAS_N)), float(ATLAS_N)), float(ATLAS_N)), ly),
             float(ATLAS_N))
    comb = N.n("ShaderNodeCombineXYZ")
    N.set(comb.inputs[0], tu)
    N.set(comb.inputs[1], tv)
    tex = N.n("ShaderNodeTexImage")
    tex.image = digits_image()
    tex.interpolation = "Closest"
    tex.extension = "REPEAT"
    N.set(tex.inputs["Vector"], comb.outputs[0])
    glyph = tex.outputs["Color"]
    # «хвост»: яркая голова колонки, затухание вверх; часть колонок погашена
    tail = N.m("FRACT", N.m("ADD", N.m("MULTIPLY", N.m("DIVIDE", v, PANEL_W), 0.9),
                                   N.m("ADD", N.m("MULTIPLY", fr, N.m("MULTIPLY", speed, 0.03)), h2)))
    bright = N.m("POWER", tail, 2.2)
    alive = N.m("GREATER_THAN", h1, 0.58)
    bright = N.m("MULTIPLY", N.m("ADD", N.m("MULTIPLY", bright, 0.85), 0.15), alive)
    if not edges:                    # круглое стекло: цифры кольцом у обода, центр чистый (видны лица)
        du, dv = N.m("SUBTRACT", u, 3000.0), N.m("SUBTRACT", v, 3000.0)
        rr = N.m("DIVIDE", N.m("SQRT", N.m("ADD", N.m("MULTIPLY", du, du), N.m("MULTIPLY", dv, dv))), GLASS_R)
        rin = N.n("ShaderNodeMapRange", Value=rr)
        rin.interpolation_type = "SMOOTHSTEP"
        for k_, v_ in (("From Min", 0.50), ("From Max", 0.70)):
            rin.inputs[k_].default_value = v_
        bright = N.m("MULTIPLY", bright, rin.outputs["Result"])
    # цвет колонки: белый / голубой / янтарный
    c_col = N.mix(N.m("GREATER_THAN", h2, 0.55), (0.72, 0.86, 1.0, 1.0), (1.0, 0.97, 0.92, 1.0))
    c_col = N.mix(N.m("GREATER_THAN", h2, 0.83), c_col, (1.0, 0.62, 0.22, 1.0))
    bw = N.n("ShaderNodeRGBToBW")
    N.set(bw.inputs[0], glyph)
    lum = N.m("MULTIPLY", bw.outputs[0], bright) if digits else 0.0
    # тонкая сетка и подсвеченные кромки
    gu = N.m("LESS_THAN", N.m("FRACT", N.m("DIVIDE", u, 29.0)), 0.012)
    gv = N.m("LESS_THAN", N.m("FRACT", N.m("DIVIDE", v, 11.0)), 0.03)
    edge = (N.m("MAXIMUM", N.m("LESS_THAN", v, 1.2), N.m("GREATER_THAN", v, PANEL_W - 1.2)) if edges else 0.0)
    grid = N.m("MAXIMUM", N.m("MULTIPLY", N.m("MAXIMUM", gu, gv), 0.05 if digits else 0.10), edge)
    wave = N.wave(centre)
    e1 = N.n("ShaderNodeEmission")
    N.set(e1.inputs["Color"], c_col)
    N.set(e1.inputs["Strength"], N.m("ADD", N.m("MULTIPLY", lum, 2.4), N.m("ADD", N.m("MULTIPLY", grid, 1.2),
                                                                             N.m("MULTIPLY", wave, 8.0))))
    # стекло: прозрачное с лёгким холодным оттенком и бликом
    pr = N.n("ShaderNodeBsdfPrincipled")
    pr.inputs["Base Color"].default_value = (0.6, 0.72, 0.9, 1.0)
    pr.inputs["Roughness"].default_value = 0.12
    pr.inputs["Alpha"].default_value = 1.0
    tr = N.n("ShaderNodeBsdfTransparent")
    mix = N.n("ShaderNodeMixShader")
    N.set(mix.inputs[0], N.m("ADD", 0.0, N.m("MULTIPLY", wave, 0.02)))
    N.set(mix.inputs[1], tr.outputs[0])
    N.set(mix.inputs[2], pr.outputs[0])
    add = N.n("ShaderNodeAddShader")
    N.set(add.inputs[0], mix.outputs[0])
    N.set(add.inputs[1], e1.outputs[0])
    N.set(N.out.inputs["Surface"], add.outputs[0])
    return mat


def _glow_mat(name, col, strength, centre):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    N = _N(mat)
    wave = N.wave(centre)
    e = N.n("ShaderNodeEmission", Color=(*col, 1.0), Strength=strength)
    e2 = N.n("ShaderNodeEmission", Color=(1.0, 0.92, 0.8, 1.0))
    N.set(e2.inputs["Strength"], N.m("MULTIPLY", wave, strength * 3.0))
    add = N.n("ShaderNodeAddShader")
    N.set(add.inputs[0], e.outputs[0])
    N.set(add.inputs[1], e2.outputs[0])
    N.set(N.out.inputs["Surface"], add.outputs[0])
    return mat


def _keys_mat(name, centre):
    """Кнопки: цвет из атрибута, мерцание шумом по месту и кадру, волна."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    N = _N(mat)
    at = N.n("ShaderNodeAttribute")
    at.attribute_name = "цвет"
    geo = N.n("ShaderNodeNewGeometry")
    noise = N.n("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    N.set(noise.inputs["Vector"], geo.outputs["Position"])
    N.set(noise.inputs["W"], N.m("MULTIPLY", N.frame(), 0.09))
    noise.inputs["Scale"].default_value = 0.08
    flick = N.m("ADD", 0.35, N.m("MULTIPLY", N.m("GREATER_THAN", noise.outputs["Fac"], 0.47), 1.0))
    wave = N.wave(centre)
    e = N.n("ShaderNodeEmission")
    N.set(e.inputs["Color"], at.outputs["Color"])
    N.set(e.inputs["Strength"], N.m("ADD", N.m("MULTIPLY", flick, 5.5), N.m("MULTIPLY", wave, 30.0)))
    N.set(N.out.inputs["Surface"], e.outputs[0])
    return mat


# ───────────────────────── волна по городу ─────────────────────────

def build_city_wave(c, centre, r_max=520.0):
    """Расходящееся кольцо света по городу (открытая труба с градиентом по высоте)."""
    n, h = 96, 1.0
    v, f = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        v += [(math.cos(a), math.sin(a), 0.0), (math.cos(a), math.sin(a), h)]
    for i in range(n):
        j = (i + 1) % n
        f.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    me = bpy.data.meshes.new("Волна города")
    me.from_pydata(v, [], f)
    me.update()
    o = bpy.data.objects.new("Волна города", me)
    c.objects.link(o)
    mat = bpy.data.materials.new("Волна города")
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = False
    N = _N(mat)
    tc = N.n("ShaderNodeTexCoord")
    sep = N.n("ShaderNodeSeparateXYZ")
    N.set(sep.inputs[0], tc.outputs["Generated"])
    fade = N.m("POWER", N.m("SUBTRACT", 1.0, sep.outputs["Z"], clamp=True), 2.5)
    k = N.value("сила", 0.0)
    e = N.n("ShaderNodeEmission", Color=(1.0, 0.86, 0.66, 1.0))
    N.set(e.inputs["Strength"], N.m("MULTIPLY", N.m("MULTIPLY", fade, k.outputs[0]), 9.0))
    tr = N.n("ShaderNodeBsdfTransparent")
    add = N.n("ShaderNodeAddShader")
    N.set(add.inputs[0], tr.outputs[0])
    N.set(add.inputs[1], e.outputs[0])
    N.set(N.out.inputs["Surface"], add.outputs[0])
    me.materials.append(mat)
    o.visible_shadow = False
    o.location = (centre.x, centre.y, -1.0)
    f0, f1 = WAVE_CITY
    for f in range(f0 - 1, f1 + 3):
        u = min(1.0, max(0.0, (f - f0) / float(f1 - f0)))
        r = 5.0 + r_max * (1 - (1 - u) ** 1.5)
        o.scale = (r, r, 18.0 + 22.0 * u)
        o.keyframe_insert("scale", frame=f)
        kv = k.outputs[0]
        kv.default_value = 0.0 if f < f0 else 1.0
        kv.keyframe_insert("default_value", frame=f)
    return o
