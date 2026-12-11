"""Актёры промо-ролика: персонажи из people.py на скелетах Mixamo и их движения.

Из других модулей:
    import actors
    arm, mesh = actors.make_actor(people.CROWD[3], "прохожий", coll)   # одетый вариант на скелете своей базы
    arm, mesh = actors.load_rig("hero", "герой", coll)                 # сама база (как грузилась в Mixamo)
    actors.load_actions()                                              # движения из mixamo/anim
    actors.play(arm, "walking", 0)                                     # ходьба на месте с кадра 0, по кругу
    actors.play(arm, "push", 48, loop=False)                           # с кадра 48 плавно перейти к толчку
    arm.location = ...; arm.keyframe_insert("location", frame=...)     # перемещение — ключами объекта-скелета

Запуск (подгонка скелетов для баз без Mixamo и контрольные листы):
    blender-launcher.exe -b --python actors.py

Как устроено:
 * Mixamo вернул FBX в сантиметрах, с поворотом скелета на 90° и без материалов. Поэтому скелет
   пересобирается начисто: объект без поворота и масштаба (метры, Z вверх, лицом в −Y), ориентация каждой
   кости — точно как в FBX. Меш строится заново через people (с настоящими материалами), веса переносятся
   с меша Mixamo по ближайшей точке поверхности.
 * Базы, которые в Mixamo не грузились (ПОДГОНКА), получают скелет ближайшей скачанной базы: суставы
   переносятся гладким отображением «тело-источник → тело-цель» (то же самое одетое тело, построенное
   на двух наборах пропорций), ориентация костей не меняется. Результат лежит в mixamo/rig/<база>.blend.
 * Движения записаны на скелете героя. Для каждой базы делается копия действия: вращения пересчитываются
   под ориентацию её костей (поза относительно T-позы та же), смещение таза масштабируется по высоте таза.
 * play() кладёт каждое действие NLA-полосой на свою дорожку выше предыдущих; плавный вход (blend) даёт
   переход от предыдущего действия.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # noqa: E402
import people  # noqa: E402

RIG = HERE / "mixamo" / "rig"
ANIM = HERE / "mixamo" / "anim"
CHECK = kit.OUT / "check" / "actors"
P = "mixamorig:"
# База → чей скелет Mixamo берётся за основу. crowd_f тоже здесь: в скачанном crowd_f.fbx локти стоят
# в 10 см от плеча (должны быть в 26 см), колени на 4 см ниже складки — руки выходят короткими обрубками.
ПОДГОНКА = {"crowd_f": "crowd_m", "crowd_xl": "crowd_m", "team_big": "crowd_m", "team_small": "hero",
            "crowd_teen": "hero"}
СКЛАД = "_базы"          # скрытая коллекция с образцами баз (копируются для каждого актёра)
ПЕРЕХОД = 6              # кадров на плавный переход между действиями по умолчанию


# ───────────────────────── служебное ─────────────────────────

def _склад():
    c = bpy.data.collections.get(СКЛАД)
    if c is None:
        c = bpy.data.collections.new(СКЛАД)
        bpy.context.scene.collection.children.link(c)
        c.hide_render = True
        c.hide_viewport = True
    return c


def _в_коллекцию(obj, c):
    kit.link(obj, c or bpy.context.scene.collection)
    return obj


def _импорт_fbx(path):
    """Импорт FBX; возвращает (новые объекты, новые действия)."""
    import addon_utils
    addon_utils.enable("io_scene_fbx")
    было_о, было_д = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=str(path))
    return ([o for o in bpy.data.objects if o not in было_о], [a for a in bpy.data.actions if a not in было_д])


def _убрать(objs, actions=()):
    """Удалить импортированное вместе с данными (меши, скелеты, материалы без пользователей)."""
    данные = [o.data for o in objs if o.data]
    мат = [s.material for o in objs if o.type == "MESH" for s in o.material_slots if s.material]
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for d in данные:
        if d.users == 0:
            (bpy.data.meshes if isinstance(d, bpy.types.Mesh) else bpy.data.armatures
             if isinstance(d, bpy.types.Armature) else bpy.data.cameras if isinstance(d, bpy.types.Camera)
             else bpy.data.lights).remove(d)
    for m in мат:
        if m.users == 0:
            bpy.data.materials.remove(m)
    for a in actions:
        bpy.data.actions.remove(a)


def _кости_мира(arm, масштаб=1.0):
    """Кости скелета в мировых осях: [(имя, родитель, матрица 4×4 без масштаба, длина)]."""
    R = arm.matrix_world.to_quaternion().to_matrix().to_4x4()
    out = []
    for b in arm.data.bones:
        M = R @ b.matrix_local
        M.translation = (arm.matrix_world @ b.head_local) * масштаб
        out.append((b.name, b.parent.name if b.parent else None, M, b.length * arm.matrix_world.to_scale().x * масштаб))
    return out


def _скелет(name, кости, c=None):
    """Чистый скелет: объект без поворота и масштаба, кости с заданными матрицами (ориентация = как в Mixamo)."""
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for имя, род, M, длина in кости:
        b = data.edit_bones.new(имя)
        b.head, b.tail = (0, 0, 0), (0, max(длина, 0.01), 0)
        b.matrix = M
        eb[имя] = b
    for имя, род, M, длина in кости:
        if род:
            eb[имя].parent = eb[род]
            eb[имя].use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    data.display_type = "STICK"
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return _в_коллекцию(arm, c)


def _веса(mesh):
    """Веса меша плотной таблицей (вершины × группы) и имена групп."""
    names = [g.name for g in mesh.vertex_groups]
    W = np.zeros((len(mesh.data.vertices), len(names)))
    for v in mesh.data.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    return W, names


def _записать_веса(mesh, W, names, макс=4):
    for g in list(mesh.vertex_groups):
        mesh.vertex_groups.remove(g)
    W = W.copy()
    if W.shape[1] > макс:   # не больше четырёх костей на вершину
        порог = np.sort(W, axis=1)[:, -макс][:, None]
        W[W < порог] = 0.0
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    groups = [mesh.vertex_groups.new(name=n) for n in names]
    for j, g in enumerate(groups):
        for i in np.nonzero(W[:, j] > 1e-4)[0]:
            g.add([int(i)], float(W[i, j]), "REPLACE")


def _перенос(src_co, src_tris, W, dst_co):
    """Веса по ближайшей точке поверхности источника (барицентрическая интерполяция по треугольнику).
    Совпадающие вершины (швы развёртки) получают одинаковые веса — разрывов по швам не бывает."""
    pts = [Vector(p) for p in src_co]
    bvh = BVHTree.FromPolygons(pts, [tuple(int(i) for i in t) for t in src_tris])
    out = np.zeros((len(dst_co), W.shape[1]))
    for i, p in enumerate(dst_co):
        loc, _n, idx, _d = bvh.find_nearest(Vector(p))
        t = src_tris[idx]
        w = poly_3d_calc([pts[t[0]], pts[t[1]], pts[t[2]]], loc)
        out[i] = w[0] * W[t[0]] + w[1] * W[t[1]] + w[2] * W[t[2]]
    return out


def _сетка(mesh, мир=False):
    me = mesh.data
    me.calc_loop_triangles()
    co = np.array([(mesh.matrix_world @ v.co) if мир else v.co for v in me.vertices], dtype=float)
    tris = np.array([t.vertices[:] for t in me.loop_triangles], dtype=int)
    return co, tris


def _острова(me):
    """Номер связного куска для каждой вершины."""
    par = list(range(len(me.vertices)))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for e in me.edges:
        a, b = f(e.vertices[0]), f(e.vertices[1])
        if a != b:
            par[a] = b
    return np.array([f(i) for i in range(len(par))])


def _жёсткие_куски(mesh, W, names, kind):
    """Рюкзак двигается целиком (один набор весов на весь кусок), шапка, помпон, капюшон и причёска
    выше подбородка — строго за головой. Так вещи не мнутся и не отстают от тела.
    Ниже колена штанина и голенище идут строго за голенью, ботинок — за стопой: иначе при сгибе
    щиколотки штанина вылезает сквозь голенище."""
    me = mesh.data
    t = people.ТЕЛА[kind]
    hh = t["голова"][2] * 1.08
    z_подб = t["H"] - hh
    isl = _острова(me)
    co = np.array([v.co for v in me.vertices])
    мат_в = [set() for _ in me.vertices]
    for p in me.polygons:
        m = mesh.material_slots[p.material_index].material if mesh.material_slots else None
        for vi in p.vertices:
            мат_в[vi].add(m.name if m else "")
    голова = names.index(P + "Head") if P + "Head" in names else None
    for k in np.unique(isl):
        idx = np.nonzero(isl == k)[0]
        z = co[idx, 2]
        mats = set().union(*(мат_в[i] for i in idx))
        if any(m.startswith("ранец") for m in mats):
            w = W[idx].mean(0)
            w[w < np.sort(w)[-2]] = 0.0
            W[idx] = w / w.sum()
        elif голова is not None and z.min() > z_подб - 0.2 * hh and z.mean() > z_подб + 0.25 * hh:
            W[idx] = 0.0
            W[idx, голова] = 1.0
        elif z.min() < 0.10 and all(P + s + n in names for s in ("Left", "Right") for n in ("Leg", "Foot")):
            z_кол = 0.275 * t["H"]
            for s, сторона in (("Left", co[idx, 0] > 0), ("Right", co[idx, 0] <= 0)):
                голень, стопа, носок = (names.index(P + s + n) if P + s + n in names else None
                                        for n in ("Leg", "Foot", "ToeBase"))
                if z.max() < 0.14:                      # ботинок и подошва: только стопа и носок
                    ii = idx[сторона]
                    w = np.zeros_like(W[ii])
                    for g in (стопа, носок):
                        if g is not None:
                            w[:, g] = W[ii, g]
                    пусто = w.sum(1) < 1e-6
                    w[пусто, стопа] = 1.0
                    W[ii] = w / w.sum(1, keepdims=True)
                elif z.max() < 0.45:                    # голенище: верх за голенью, нижнее кольцо за стопой
                    for ii, g in ((idx[сторона & (z > 0.10)], голень), (idx[сторона & (z <= 0.10)], стопа)):
                        W[ii] = 0.0
                        W[ii, g] = 1.0
                else:                                   # штанина: ниже колена целиком за голенью
                    ii = idx[сторона & (z < z_кол - 0.07)]
                    W[ii] = 0.0
                    W[ii, голень] = 1.0
    return W


def _заправить_штанины(mesh):
    """Нижнее кольцо штанины (оно внутри ботинка) сужается к оси голени: у people штанина на высоте
    края голенища почти равна ему по ширине и спереди проступала сквозь ботинок."""
    me = mesh.data
    isl = _острова(me)
    co = np.array([v.co for v in me.vertices])
    for k in np.unique(isl):
        idx = np.nonzero(isl == k)[0]
        z = co[idx, 2]
        if z.min() < 0.10 and z.max() > 0.45:
            for сторона in (co[idx, 0] > 0, co[idx, 0] <= 0):
                ii = idx[сторона & (z < 0.10)]
                if len(ii) < 3:
                    continue
                c = co[ii, :2].mean(0)
                цель = np.array([c[0], 0.014])
                for i in ii:
                    me.vertices[i].co.xy = цель + (co[i, :2] - c) * 0.62
    me.update()


def _привязать(mesh, arm):
    for m in list(mesh.modifiers):
        if m.type == "ARMATURE":
            mesh.modifiers.remove(m)
    mesh.parent = arm
    mesh.matrix_parent_inverse = Matrix.Identity(4)
    a = mesh.modifiers.new("скелет", "ARMATURE")
    a.object = arm
    return mesh


def _настоящие_материалы(mesh, variant):
    """Слоты меша → материалы people по именам («пуховик.бордо.001» → «пуховик.бордо»)."""
    people._имена_материалов(variant)
    for slot in mesh.material_slots:
        m = slot.material
        if not m:
            continue
        base = m.name
        while base not in people.МАТ and "." in base and base.rsplit(".", 1)[1].isdigit():
            base = base.rsplit(".", 1)[0]
        if base in people.МАТ:
            new = people.МАТ[base]()
            if new is not m:
                slot.material = new
                if m.users == 0:
                    bpy.data.materials.remove(m)


# ───────────────────────── базы ─────────────────────────

def _образец(base):
    """Образец базы в скрытой коллекции: (скелет, меш с весами). Строится один раз за сеанс."""
    arm, mesh = bpy.data.objects.get(f"_база.{base}.скелет"), bpy.data.objects.get(f"_база.{base}")
    if arm and mesh:
        return arm, mesh
    c = _склад()
    variant = people.MIXAMO[base]
    fbx, blend = RIG / f"{base}.fbx", RIG / f"{base}.blend"
    if fbx.exists() and base not in ПОДГОНКА:
        objs, acts = _импорт_fbx(fbx)
        a0 = next(o for o in objs if o.type == "ARMATURE")
        m0 = next(o for o in objs if o.type == "MESH")
        a0.scale = [v * 100 for v in a0.scale]          # Mixamo отдал сантиметры
        bpy.context.view_layer.update()
        кости = _кости_мира(a0)
        co, tris = _сетка(m0, мир=True)
        W, names = _веса(m0)
        _убрать(objs, acts)
        arm = _скелет(f"_база.{base}.скелет", кости, c)
        mesh = people.person(variant, f"_база.{base}", c, симметрично=True)
        Wn = _перенос(co, tris, W, np.array([v.co for v in mesh.data.vertices]))
        _заправить_штанины(mesh)
        Wn = _жёсткие_куски(mesh, Wn, names, variant["тело"])
        _записать_веса(mesh, Wn, names)
        _привязать(mesh, arm)
    elif blend.exists():
        people._имена_материалов(variant)
        with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
            dst.objects = list(src.objects)
        arm = next(o for o in dst.objects if o.type == "ARMATURE")
        mesh = next(o for o in dst.objects if o.type == "MESH")
        for o in (arm, mesh):
            c.objects.link(o)
        arm.name = arm.data.name = f"_база.{base}.скелет"
        mesh.name = mesh.data.name = f"_база.{base}"
        _настоящие_материалы(mesh, variant)
        _привязать(mesh, arm)
    else:
        raise FileNotFoundError(f"нет скелета базы {base}: ни {fbx.name}, ни {blend.name} (см. actors.fit_rigs)")
    arm["база"] = base
    arm["таз"] = arm.data.bones[P + "Hips"].head_local.z
    return arm, mesh


def _копия_скелета(arm0, name, c):
    arm = arm0.copy()
    arm.data = arm0.data.copy()
    arm.name = name
    arm.data.name = name
    arm.animation_data_clear()
    return _в_коллекцию(arm, c)


def load_rig(base, name=None, coll=None):
    """База как она грузилась в Mixamo: (скелет, меш). Скелет — в метрах, без поворота и масштаба объекта,
    лицом в −Y; материалы настоящие. base — имя из people.MIXAMO (hero, crowd_m, crowd_f, crowd_xl, ...)."""
    arm0, mesh0 = _образец(base)
    name = name or base
    arm = _копия_скелета(arm0, f"{name}.скелет", coll)
    mesh = mesh0.copy()
    mesh.data = mesh0.data.copy()
    mesh.name = mesh.data.name = name
    _в_коллекцию(mesh, coll)
    _привязать(mesh, arm)
    return arm, mesh


def make_actor(variant, name, coll=None, вещи=True):
    """Вариант из people (HERO / CROWD[i] / DETAILED[i] / TEAM[i]) на скелете своей базы: (скелет, меш).

    Веса переносятся с базы того же тела. У TEAM[0] скелет увеличен в TEAM_SCALE раз.
    вещи=True — телефон или пакет из people.props() крепится к кости кисти (список в arm["вещи"])."""
    kind = variant["тело"]
    base = people.БАЗА_ТЕЛА[kind]
    arm0, mesh0 = _образец(base)
    arm = _копия_скелета(arm0, f"{name}.скелет", coll)
    mesh = people.person(variant, name, coll)
    co, tris = _сетка(mesh0)
    W, names = _веса(mesh0)
    Wn = _перенос(co, tris, W, np.array([v.co for v in mesh.data.vertices]))
    _заправить_штанины(mesh)
    Wn = _жёсткие_куски(mesh, Wn, names, kind)
    _записать_веса(mesh, Wn, names)
    _привязать(mesh, arm)
    if variant is people.TEAM[0]:
        arm.scale = (people.TEAM_SCALE,) * 3
    if вещи:
        attach_props(arm, variant, name, coll)
    return arm, mesh


def attach_props(arm, variant, name, coll=None):
    """Вещь в руке (people.props) — к правой кисти. Телефон лежит в ладони экраном от неё и поворачивается
    вместе с кистью; пакет висит отвесно от кулака."""
    out = []
    for ob in people.props(variant, name, coll):
        bone = arm.data.bones[P + ob.get("кость", "RightHand")]
        нач, кон = bone.head_local, arm.data.bones[P + "RightHandIndex1"].head_local
        d = (кон - нач).normalized()                 # вдоль кисти к пальцам (в T-позе −X)
        up = Vector((0, 0, 1))
        if not ob.name.endswith("телефон"):
            # пакет висит отвесно: от кисти берётся только положение (иначе он машет вместе с ладонью)
            ob.parent = arm
            ob.matrix_parent_inverse = Matrix.Identity(4)
            con = ob.constraints.new("COPY_LOCATION")
            con.target, con.subtarget, con.head_tail = arm, bone.name, 0.9
            out.append(ob)
            continue
        # телефон: длинная ось (Z) — вдоль пальцев, экран (−Y) — вниз от ладони
        R = Matrix((d.cross(-up).normalized(), up, d)).transposed()
        pos = нач + d * 0.10 - up * 0.028
        M = R.to_4x4()
        M.translation = pos
        ob.parent = arm
        ob.parent_type = "BONE"
        ob.parent_bone = bone.name
        кость_мир = bone.matrix_local @ Matrix.Translation((0, bone.length, 0))   # родитель-кость считает от хвоста
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = кость_мир.inverted() @ M
        out.append(ob)
    arm["вещи"] = [o.name for o in out]
    return out


# ───────────────────────── подгонка скелетов под тела без Mixamo ─────────────────────────

class _Отображение:
    """Гладкое отображение пространства по парам точек (радиальные функции φ(r)=r и линейная часть)."""

    def __init__(self, A, B):
        ключ = np.round(A / 0.004).astype(int)
        _, i = np.unique(ключ, axis=0, return_index=True)
        A, B = A[i], B[i]
        n = len(A)
        K = np.linalg.norm(A[:, None] - A[None], axis=2) + np.eye(n) * 1e-6
        Pm = np.hstack([np.ones((n, 1)), A])
        S = np.zeros((n + 4, n + 4))
        S[:n, :n], S[:n, n:], S[n:, :n] = K, Pm, Pm.T
        rhs = np.vstack([B, np.zeros((4, 3))])
        sol = np.linalg.solve(S, rhs)
        self.A, self.w, self.aff = A, sol[:n], sol[n:]

    def __call__(self, X):
        X = np.atleast_2d(np.asarray(X, dtype=float))
        K = np.linalg.norm(X[:, None] - self.A[None], axis=2)
        return K @ self.w + np.hstack([np.ones((len(X), 1)), X]) @ self.aff


def fit_rig(base, log=print):
    """Скелет для базы без Mixamo: суставы ближайшей скачанной базы переносятся на пропорции целевого тела.
    Ориентация (и крен) каждой кости остаётся как у источника. Сохраняет mixamo/rig/<base>.blend."""
    src = ПОДГОНКА[base]
    arm_s, mesh_s = _образец(src)
    v_s, v_t = people.MIXAMO[src], people.MIXAMO[base]
    k_s, k_t = v_s["тело"], v_t["тело"]
    # одна и та же одежда на двух телах: сетка одинаковая, вершины соответствуют друг другу
    # (если у одежды источника сетка на двух телах разная — берётся одежда цели или простая одежда)
    простая = dict(тело=k_s, верх=("худи", "чёрный", 0.50), низ=("брюки", "чёрный"))
    for v_пары in (v_s, v_t, простая):
        A = people.make(k_s, v_пары, "_подгонка.а", симметрично=True)
        B = people.make(k_t, v_пары, "_подгонка.б", симметрично=True)
        ca, cb = (np.array([v.co for v in o.data.vertices]) for o in (A, B))
        if len(ca) == len(cb):
            break
        for o in (A, B):
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.meshes.remove(me)
    else:
        raise RuntimeError(f"{base}: сетки тел {k_s} и {k_t} не совпали по числу вершин")
    точно = v_пары is v_s and len(ca) == len(mesh_s.data.vertices)
    f = _Отображение(ca, cb)
    Hs, Ht = people.ТЕЛА[k_s]["H"], people.ТЕЛА[k_t]["H"]
    кости = []
    for имя, род, M, длина in _кости_мира(arm_s):
        M = M.copy()
        p = f([M.translation[:]])[0]
        if abs(M.translation.x) < 1e-4:
            p[0] = 0.0
        M.translation = Vector(p)
        кости.append((имя, род, M, длина * Ht / Hs))
    # левая и правая стороны — зеркально (усреднение по парам), чтобы шаг был ровным
    по_имени = {b[0]: b for b in кости}
    for имя, род, M, длина in кости:
        if "Left" in имя:
            Mr = по_имени[имя.replace("Left", "Right")][2]
            l, r = M.translation.copy(), Mr.translation.copy()
            ср = Vector(((l.x - r.x) / 2, (l.y + r.y) / 2, (l.z + r.z) / 2))
            M.translation = ср
            Mr.translation = Vector((-ср.x, ср.y, ср.z))
    c = _склад()
    for n in (f"_база.{base}.скелет", f"_база.{base}"):
        if bpy.data.objects.get(n):
            bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
    arm = _скелет(f"_база.{base}.скелет", кости, c)
    mesh = people.person(v_t, f"_база.{base}", c, симметрично=True)
    # веса: одежда источника на целевом теле несёт веса источника вершина в вершину; с неё — на одежду базы
    Ws, names = _веса(mesh_s)
    if точно:
        B.data.calc_loop_triangles()
        src_co, tris = cb, np.array([t.vertices[:] for t in B.data.loop_triangles], dtype=int)
    else:           # сетка источника, перенесённая тем же отображением на пропорции цели
        src_co, tris = _сетка(mesh_s)
        src_co = f(src_co)
    Wn = _перенос(src_co, tris, Ws, np.array([v.co for v in mesh.data.vertices]))
    _заправить_штанины(mesh)
    Wn = _жёсткие_куски(mesh, Wn, names, k_t)
    _записать_веса(mesh, Wn, names)
    _привязать(mesh, arm)
    for o in (A, B):
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(me)
    arm["база"] = base
    arm["источник"] = src
    arm["таз"] = arm.data.bones[P + "Hips"].head_local.z
    path = RIG / f"{base}.blend"
    bpy.data.libraries.write(str(path), {arm, mesh}, fake_user=True)
    hb = arm.data.bones
    log(f"подгонка {base} ← {src}: таз {arm['таз']:.3f} м, колено {hb[P + 'LeftLeg'].head_local.z:.3f}, "
        f"плечо x {hb[P + 'LeftArm'].head_local.x:.3f}, локоть x {hb[P + 'LeftForeArm'].head_local.x:.3f}, "
        f"запястье x {hb[P + 'LeftHand'].head_local.x:.3f}, голова z {hb[P + 'Head'].head_local.z:.3f} → {path.name}" + ("" if точно else " (веса через отображение)"))
    return arm, mesh


def fit_rigs(log=print):
    for base in ПОДГОНКА:
        fit_rig(base, log)


# ───────────────────────── движения ─────────────────────────

def _кривые(action):
    slot = action.slots[0]
    return action.layers[0].strips[0].channelbag(slot).fcurves


def load_actions(log=None):
    """Движения из mixamo/anim → {имя: действие} (имена без префикса «hero__»). Повторный вызов берёт готовые.

    В действии остаются вращения костей и смещение таза; в свойстве «покой» — ориентации костей
    скелета, на котором движение записано (нужны для пересчёта на другие скелеты)."""
    out = {}
    for f in sorted(ANIM.glob("*__*.fbx")):
        name = f.stem.split("__", 1)[1]
        a = bpy.data.actions.get(name)
        if a is None or "покой" not in a:
            objs, acts = _импорт_fbx(f)
            arm = next(o for o in objs if o.type == "ARMATURE")
            a = arm.animation_data.action
            arm.scale = [v * 100 for v in arm.scale]
            bpy.context.view_layer.update()
            покой = {b[0]: list(b[2].to_quaternion()) for b in _кости_мира(arm)}
            таз = (arm.matrix_world @ arm.data.bones[P + "Hips"].head_local).z
            fcs = _кривые(a)
            сдвиг = 0.0
            for fc in list(fcs):
                путь = fc.data_path
                if путь.endswith(".scale") or (путь.endswith(".location") and "Hips" not in путь):
                    if путь.endswith(".location"):
                        сдвиг = max(сдвиг, max(abs(k.co[1]) for k in fc.keyframe_points))
                    fcs.remove(fc)
            a.name = name
            a.use_fake_user = True
            a["покой"] = json.dumps(покой)
            a["таз"] = таз
            _убрать(objs, [x for x in acts if x is not a])
            if log:
                log(f"движение {name}: кадры {int(a.frame_range[0])}–{int(a.frame_range[1])}, "
                    f"отброшено смещение костей до {сдвиг:.4f} м")
        out[name] = a
    return out


def _qmul(a, b):
    w1, x1, y1, z1 = a.T
    w2, x2, y2, z2 = b.T
    return np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], axis=1)


def action_for(arm, action_name):
    """Действие, пересчитанное под скелет arm (копия «имя@база», делается один раз).

    Вращение каждой кости переводится в оси покоя этого скелета: поворот относительно T-позы в мировых
    осях остаётся тем же, что у героя. Смещение таза умножается на отношение высот таза."""
    base = arm.get("база", "hero")
    имя = f"{action_name}@{base}"
    if имя in bpy.data.actions:
        return bpy.data.actions[имя]
    src = bpy.data.actions.get(action_name) or load_actions()[action_name]
    покой = json.loads(src["покой"])
    k = arm.data.bones[P + "Hips"].head_local.z / src["таз"]
    a = src.copy()
    a.name = имя
    a.use_fake_user = True
    по_кости = {}
    for fc in _кривые(a):
        кость = fc.data_path.split('"')[1]
        по_кости.setdefault((кость, fc.data_path.rsplit(".", 1)[1]), {})[fc.array_index] = fc
    for (кость, вид), fcs in по_кости.items():
        b = arm.data.bones.get(кость)
        if b is None or кость not in покой:
            continue
        d = b.matrix_local.to_quaternion().inverted() @ Quaternion(покой[кость])   # покой цели⁻¹ · покой источника
        n = len(fcs[0].keyframe_points)
        if any(len(fc.keyframe_points) != n for fc in fcs.values()):
            raise RuntimeError(f"{action_name}: разное число ключей у {кость}.{вид}")
        co = []
        for i in sorted(fcs):
            buf = np.zeros(n * 2)
            fcs[i].keyframe_points.foreach_get("co", buf)
            co.append(buf.reshape(n, 2))
        if вид == "rotation_quaternion" and len(fcs) == 4:
            q = np.stack([c[:, 1] for c in co], axis=1)
            dq = np.tile(np.array(d), (n, 1))
            di = np.tile(np.array(d.inverted()), (n, 1))
            vals = _qmul(_qmul(dq, q), di)
        elif вид == "location" and len(fcs) == 3:
            v = np.stack([c[:, 1] for c in co], axis=1)
            vals = (np.array(d.to_matrix()) @ v.T).T * k
        else:
            continue
        for j, i in enumerate(sorted(fcs)):
            pts = fcs[i].keyframe_points
            дельта = vals[:, j] - co[j][:, 1]
            for attr in ("co", "handle_left", "handle_right"):
                buf = np.zeros(n * 2)
                pts.foreach_get(attr, buf)
                buf = buf.reshape(n, 2)
                buf[:, 1] += дельта
                pts.foreach_set(attr, buf.ravel())
            fcs[i].update()
    return a


def hips_offset(armature, action_name, frame):
    """Насколько движение уводит таз от своего первого кадра к кадру frame действия: Vector в осях
    объекта-скелета, в метрах сцены (с учётом масштаба объекта). Нужно для движений с ходом — push
    (2,7 м вперёд), shove_reaction (2,3 м), stairs_up (0,4 м вперёд и вверх): положение объекта в сцене
    подбирается так, чтобы персонаж оказался где надо."""
    a = action_for(armature, action_name)
    b = armature.data.bones[P + "Hips"]
    fcs = {fc.array_index: fc for fc in _кривые(a) if fc.data_path == f'pose.bones["{b.name}"].location'}
    f0 = a.frame_range[0]
    v = Vector([fcs[i].evaluate(f0 + frame - 1) - fcs[i].evaluate(f0) for i in range(3)])
    v = b.matrix_local.to_quaternion() @ v
    return Vector((v.x * armature.scale.x, v.y * armature.scale.y, v.z * armature.scale.z))


def play(armature, action_name, start_frame, speed=1.0, loop=True, blend=ПЕРЕХОД, end=None):
    """Поставить действие с кадра start_frame NLA-полосой; возвращает полосу.

    Каждое следующее действие ложится на дорожку выше и за blend кадров плавно перекрывает предыдущее
    (первое действие держит свой первый кадр и до начала). loop=True — повтор до кадра end (по умолчанию
    до конца сцены); loop=False — один раз, затем замирает на последнем кадре. speed — скорость проигрывания.
    Ходьбы записаны «на месте»: перемещение — ключами самого объекта-скелета."""
    a = action_for(armature, action_name)
    ad = armature.animation_data or armature.animation_data_create()
    первая = len(ad.nla_tracks) == 0
    tr = ad.nla_tracks.new()
    tr.name = f"{len(ad.nla_tracks):02d} {action_name}"
    st = tr.strips.new(action_name, int(round(start_frame)), a)
    if hasattr(st, "action_slot") and a.slots:
        st.action_slot = a.slots[0]
    st.blend_type = "REPLACE"
    st.use_auto_blend = False
    st.scale = 1.0 / speed
    длина = (st.action_frame_end - st.action_frame_start) * st.scale
    if loop:
        end = bpy.context.scene.frame_end if end is None else end
        st.repeat = min(1000.0, max(1.0, (end - start_frame) / длина))
    st.extrapolation = "HOLD" if первая else "HOLD_FORWARD"
    st.blend_in = 0 if первая else min(float(blend), длина * st.repeat)
    return st


def clear_actions(armature):
    """Снять все действия со скелета (поза покоя — T-поза)."""
    ad = armature.animation_data
    if ad:
        for tr in list(ad.nla_tracks):
            ad.nla_tracks.remove(tr)
        ad.action = None
    for pb in armature.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)


# ───────────────────────── контрольные листы ─────────────────────────

def _сцена():
    sc = kit.setup()
    sc.frame_end = 600
    sc.world.use_nodes = False
    sc.world.color = (0.42, 0.45, 0.50)
    for nm, rot, e in (("солнце", (0.9, 0.15, 0.6), 3.2), ("подсветка", (1.1, 0.0, -2.2), 1.2)):
        l = bpy.data.lights.new(nm, "SUN")
        l.energy = e
        o = bpy.data.objects.new(nm, l)
        sc.collection.objects.link(o)
        o.rotation_euler = rot
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
    пол = bpy.context.active_object
    m = bpy.data.materials.new("пол")
    m.diffuse_color = (0.5, 0.5, 0.52, 1)
    пол.data.materials.append(m)
    return sc


def _кадр(path, cam_loc, look, lens, frame, res=(1920, 1080)):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    cam = kit.camera("кам." + Path(path).stem, cam_loc, look, lens=lens)
    kit.render_frame(path, frame, cam)
    return path


def build_checks(log=print, только=None):
    """Контрольные листы в out/check/actors: sheet.png (все базы в шаге), poses.png (герой в шести
    действиях), team.png (команда за пультом) и те же листы со спины."""
    CHECK.mkdir(parents=True, exist_ok=True)
    только = только or ("sheet", "poses", "team")
    if "sheet" in только:
        _сцена()
        load_actions()
        c = kit.coll("актёры")
        ряд = [("hero", people.HERO), ("crowd_m", people.CROWD[2]), ("crowd_f", people.CROWD[5]),
               ("crowd_xl", people.CROWD[11]), ("crowd_teen", people.CROWD[13]), ("team_big", people.TEAM[0]),
               ("team_small", people.TEAM[5])]
        ряд = [(n, v) for n, v in ряд if (RIG / f"{people.БАЗА_ТЕЛА[v['тело']]}.fbx").exists()
               or (RIG / f"{people.БАЗА_ТЕЛА[v['тело']]}.blend").exists()]
        x = -(len(ряд) - 1) * 0.55
        for n, v in ряд:
            arm, mesh = make_actor(v, n, c)
            if v is people.TEAM[0]:
                arm.scale = (1, 1, 1)      # на листе все в одном масштабе
            arm.location.x = x
            x += 1.1
            play(arm, "walking", 0)
            log(f"лист: {n} на базе {arm['база']}, {len(mesh.data.vertices)} вершин")
        _кадр(CHECK / "sheet.png", (2.2, -12.5, 1.4), (0, 0, 0.92), 58, 12)
        _кадр(CHECK / "sheet_back.png", (-2.2, 12.5, 1.4), (0, 0, 0.92), 58, 12)
        bpy.ops.wm.save_as_mainfile(filepath=str(CHECK / "sheet.blend"))
    if "poses" in только:
        _сцена()
        load_actions()
        c = kit.coll("актёры")
        позы = [("walk_texting", 40), ("push", 60), ("shove_reaction", 14), ("disappointed", 45),
                ("look_around", 50), ("sitting", 10)]
        x = -(len(позы) - 1) * 0.6
        for действие, кадр in позы:
            arm, mesh = make_actor(people.HERO, "герой." + действие, c)
            сдвиг = hips_offset(arm, действие, кадр)        # push и shove_reaction уводят таз вперёд
            arm.location = (x - сдвиг.x, -сдвиг.y, 0)
            x += 1.2
            play(arm, действие, 100 - кадр, loop=False)
        _кадр(CHECK / "poses.png", (2.0, -12.0, 1.4), (0, 0, 0.92), 58, 100)
        _кадр(CHECK / "poses_back.png", (-2.0, 12.0, 1.4), (0, 0, 0.92), 58, 100)
        bpy.ops.wm.save_as_mainfile(filepath=str(CHECK / "poses.blend"))
    if "team" in только:
        _сцена()
        load_actions()
        c = kit.coll("актёры")
        места = [(0.0, 0.9, "button", 27), (-2.3, 0.0, "entering_code", 69), (-1.25, -0.5, "entering_code", 80),
                 (1.25, -0.5, "entering_code", 60), (2.3, 0.0, "button", 24), (3.3, -0.6, "entering_code", 100)]
        for i, (v, (px, py, действие, кадр)) in enumerate(zip(people.TEAM, места)):
            arm, mesh = make_actor(v, f"команда.{i}", c)
            arm.location = (px, py, 0)
            play(arm, действие, 100 - кадр, loop=False)
            log(f"команда {i}: тело {v['тело']} на базе {arm['база']}, действие {действие}")
        _кадр(CHECK / "team.png", (2.6, -10.5, 1.9), (0.4, 0, 1.15), 55, 100)
        _кадр(CHECK / "team_back.png", (-2.0, 10.5, 1.9), (0.4, 0, 1.15), 55, 100)
        bpy.ops.wm.save_as_mainfile(filepath=str(CHECK / "team.blend"))


def main():
    import traceback
    CHECK.mkdir(parents=True, exist_ok=True)
    logf = CHECK / "_actors.log"
    lines = []

    def log(*a):
        lines.append(" ".join(str(x) for x in a))
        logf.write_text("\n".join(lines), encoding="utf-8")
    try:
        kit.setup()
        fit_rigs(log)
        load_actions(log)
        build_checks(log)
        log("OK")
    except Exception:
        log("ERROR\n" + traceback.format_exc())
    (CHECK / "_actors.done").write_text("1")


if __name__ == "__main__":
    main()
