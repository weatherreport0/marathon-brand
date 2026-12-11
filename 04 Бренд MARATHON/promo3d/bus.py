"""Автобус ПАЗ-3204 для промо-ролика: кузов, салон, двери, свет.

    import bus
    root = bus.build("ПАЗ", crowded=True)
    bus.door_anim(root, 100, 160)
    bus.lights(root, on=True)

Локальные оси корня: +X вперёд по ходу, +Y левый борт, Z вверх.
Начало — на земле под серединой колёсной базы. Двери на правом борту (−Y).

Размеры (ПАЗ-3204): 7,60 × 2,41 × 2,84 м, база 3,80 м, две одностворчатые двери 0,65 м:
первая сразу за передним колесом, вторая в заднем свесе.
Двери поворотно-сдвижные внутрь: один край створки едет вдоль порога к стойке,
другой уходит от стойки в глубь колодца; открытая створка стоит вдоль перегородки.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import kit

# ---------------------------------------------------------------- размеры
L, W, H_BODY = 7.60, 2.41, 2.80
HW = W / 2
X_FRONT, X_REAR = 3.05, -4.55          # передний свес 1,15, задний 2,65
R_FRONT = 0.22                         # скругление передних углов кузова
RAKE, RAKE_Z0 = 0.22, 1.40             # завал лобового назад (м на метр высоты) и его начало
BOW = 0.06                             # выгиб передка в плане: на углах он на столько дальше назад
AXLE_F, AXLE_R = 1.90, -1.90
WHEEL_R = 0.42
Z_SKIRT = 0.30                         # низ юбки кузова
Z_FLOOR = 0.70                         # пол салона
Z_CEIL = 2.72
WALL = 0.05
Z_STEP1 = 0.36                         # единственная ступень: площадка колодца двери
WELL_D = 0.72                          # глубина колодца от борта
HUMP_TOP = 1.00                        # короба колёсных арок в салоне
HUMP_HALF = 0.58
Z_WIN0, Z_WIN1 = 1.38, 2.45            # боковые окна
Z_DOOR1 = 2.42                         # верх дверного проёма
DOOR_X = {"front": (0.60, 1.25), "rear": (-3.30, -2.65)}
DOOR_SIDE = {"front": -1.0, "rear": 1.0}   # направление от стойки с осью к свободному косяку
DOOR_M = 0.045                         # отступ линии хода заднего края створки от косяка
DOOR_YT = -HW + 0.012                  # линия хода переднего края (под притолокой)
DOOR_W = 0.60                          # плечо механизма
LEAF_T = 0.04
SEAT_H = 0.46                          # высота подушки над полом

WIN_RIGHT = [(-4.37, -3.42), (-2.53, -1.56), (-1.48, -0.51), (-0.43, 0.50), (1.35, 2.45)]
_wl = (1.74 + 4.37 - 5 * 0.08) / 6
WIN_LEFT = [(-4.37 + i * (_wl + 0.08), -4.37 + i * (_wl + 0.08) + _wl) for i in range(6)]
WIN_DRIVER = (1.87, 2.45)              # стойка 1,74–1,87 — под перегородку водителя
Z_DRV0 = 1.38
WS_Y, WS_Z = (0.03, 1.30), (1.49, 2.66)     # половина лобового (вырез заходит на скруглённый угол)
RW_Y, RW_Z = 0.85, (1.55, 2.35)              # заднее окно
# лицо (по фото): бампер, корпуса фар, панель решётки
MIRROR = {-1: (HW + 0.10, 1.95, 2.40), 1: (HW - 0.05, 1.72, 2.14)}   # борт: вынос по y, низ, верх головки
BUMP_Z = (0.41, 0.79)
POD_Z, POD_Y0 = (0.77, 1.03), 0.72
GRILLE_Z, GRILLE_Y = (0.80, 1.36), 0.70


def door_pivot(key):
    """Точка O механизма двери: (x, y) пересечения двух линий хода краёв створки."""
    x0, x1 = DOOR_X[key]
    s = DOOR_SIDE[key]
    return ((x0 if s > 0 else x1) + s * DOOR_M, DOOR_YT)


def _door_meta(key):
    x0, x1 = DOOR_X[key]
    s = DOOR_SIDE[key]
    ox, oy = door_pivot(key)
    return {"x0": x0, "x1": x1, "center": ((x0 + x1) / 2, -HW, Z_STEP1),
            "z0": Z_STEP1, "z1": Z_DOOR1, "clear_width": x1 - x0 - 0.09,
            "outside": ((x0 + x1) / 2 + s * 0.04, -HW - 0.75, 0.0),
            # места на площадке вне зоны, которую заметает створка (астроида с плечом DOOR_W от O)
            "steps": [(ox + s * 0.44, oy + 0.34, Z_STEP1), (ox + s * 0.30, oy + 0.56, Z_STEP1)],
            "inside": ((x0 + x1) / 2, -HW + WELL_D + 0.25, Z_FLOOR),
            "pivot": (ox, oy), "side": s, "arm": DOOR_W,
            "open_leaf_x": (ox + s * -0.012, ox + s * 0.07)}


DOORS = {k: _door_meta(k) for k in DOOR_X}
SEAT_ROWS_L = [1.45, 0.73, 0.01, -0.71, -1.43, -2.15, -2.87]   # двойные, левый борт
SEAT_ROWS_R = [1.85, 0.30, -0.42, -1.14, -1.86]                # одиночные, правый борт
SEAT_Y_L = (0.47, 0.91)
SEAT_Y_R = -0.905
BENCH_X = -4.03
BENCH_Y = [-0.90, -0.45, 0.0, 0.45, 0.90]
Z_SEAT = Z_FLOOR + SEAT_H


def _seat_list():
    out = []
    for x in SEAT_ROWS_L:
        for y in SEAT_Y_L:
            out.append({"pos": (x, y, Z_SEAT), "rot_z": 0.0, "window": y > 0.8, "side": "L"})
    for x in SEAT_ROWS_R:
        out.append({"pos": (x, SEAT_Y_R, Z_SEAT), "rot_z": 0.0, "window": True, "side": "R"})
    for y in BENCH_Y:
        out.append({"pos": (BENCH_X, y, Z_SEAT), "rot_z": 0.0, "window": abs(y) > 0.8, "side": "B"})
    return out


SEATS = _seat_list()
# Стоящие: проход между рядами (y от −0,60 до 0,15) и площадки у дверей; rot_z — куда смотрит
STANDING = (
    [{"pos": (1.55 - i * 0.42, -0.40 if i % 2 else -0.05, Z_FLOOR), "rot_z": math.radians(a)}
     for i, a in enumerate([-90, 180, -70, 160, -110, 20, -90, -80, 200, -60, 170, -100, 0])]
    + [{"pos": DOORS[k]["steps"][i], "rot_z": math.radians(-90), "step": k} for k in DOORS for i in (0, 1)]
    + [{"pos": DOORS[k]["inside"], "rot_z": math.radians(-90), "door": k} for k in DOORS]
)
WINDOW_SEAT_HERO = {"pos": (-0.42, SEAT_Y_R, Z_SEAT), "rot_z": 0.0, "window_side": "right",
                    "eye": (-0.44, SEAT_Y_R, Z_SEAT + 0.78)}
_xr = sum(DOOR_X["rear"]) / 2
_xf = sum(DOOR_X["front"]) / 2
CAMERAS = {
    # давка: из середины прохода назад, очень широкий объектив (fisheye добавит композитор)
    "fisheye_crowd": {"loc": (1.45, -0.20, 2.17), "look_at": (-2.9, -0.25, 1.62), "lens": 12.0},
    # изнутри на дверь сквозь стекло (герой снаружи у первой двери)
    "door_inside": {"loc": (_xf, -0.15, 2.07), "look_at": (_xf, -2.00, 1.60), "lens": 22.0},
    "door_inside_rear": {"loc": (_xr, -0.15, 2.07), "look_at": (_xr, -2.00, 1.60), "lens": 22.0},
    # герой у окна: с прохода на место у окна, за стеклом улица
    "hero_window": {"loc": (0.45, -0.25, 1.90), "look_at": (-0.45, -1.00, 1.85), "lens": 28.0},
    "hero_window_side": {"loc": (-0.42, 0.15, 1.90), "look_at": (-0.42, -1.20, 1.87), "lens": 35.0},
}


def meta(crowded=True):
    """Данные для расстановки людей (Задача 7)."""
    return {"crowded": crowded, "doors": DOORS, "seats": SEATS,
            "standing": STANDING if crowded else STANDING[::4],
            "seats_taken": len(SEATS) if crowded else 6,
            "hero_seat": WINDOW_SEAT_HERO, "cameras": CAMERAS}


# ---------------------------------------------------------------- геометрия: помощники
class Mesh:
    """Сборщик меша из простых деталей; у каждой детали свой материал и фаска."""

    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def slot(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _merge(self, tmp, mat, smooth=True):
        i = self.slot(mat)
        for f in tmp.faces:
            f.material_index = i
            f.smooth = smooth
        me = bpy.data.meshes.new("_tmp")
        tmp.to_mesh(me)
        tmp.free()
        self.bm.from_mesh(me)
        bpy.data.meshes.remove(me)

    def box(self, x0, x1, y0, y1, z0, z1, mat, bevel=0.0, seg=2, rot=None, pivot=None):
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0)
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        bmesh.ops.scale(tmp, vec=(sx, sy, sz), verts=tmp.verts)
        bmesh.ops.translate(tmp, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=tmp.verts)
        if bevel > 0:
            bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=min(bevel, 0.49 * min(sx, sy, sz)),
                            segments=seg, profile=0.5, affect="EDGES")
        if rot is not None:
            bmesh.ops.rotate(tmp, cent=pivot or ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
                             matrix=rot, verts=tmp.verts)
        self._merge(tmp, mat)

    def tube(self, p0, p1, r, mat, n=12, caps=True):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        tmp = bmesh.new()
        bmesh.ops.create_cone(tmp, cap_ends=caps, segments=n, radius1=r, radius2=r, depth=d.length)
        q = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.transform(tmp, matrix=Matrix.Translation((p0 + p1) / 2) @ q, verts=tmp.verts)
        self._merge(tmp, mat)

    def path(self, pts, r, mat, n=12):
        """Труба по ломаной; в изломах — шар-колено, чтобы не было щелей."""
        for a, b in zip(pts, pts[1:]):
            self.tube(a, b, r, mat, n)
        for p in pts[1:-1]:
            self.ball(p, r, mat, n)

    def ball(self, p, r, mat, n=12):
        tmp = bmesh.new()
        bmesh.ops.create_uvsphere(tmp, u_segments=n, v_segments=max(6, n // 2), radius=r)
        bmesh.ops.translate(tmp, vec=p, verts=tmp.verts)
        self._merge(tmp, mat)

    def disc(self, c, axis, r, depth, mat, n=24, bevel=0.0):
        """Цилиндр с центром c вдоль оси axis ('X' или 'Y')."""
        tmp = bmesh.new()
        bmesh.ops.create_cone(tmp, cap_ends=True, segments=n, radius1=r, radius2=r, depth=depth)
        if bevel > 0:
            rim = [e for e in tmp.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
            bmesh.ops.bevel(tmp, geom=rim, offset=bevel, segments=2, profile=0.5, affect="EDGES")
        rm = Matrix.Rotation(math.pi / 2, 4, "Y" if axis == "X" else "X")
        bmesh.ops.transform(tmp, matrix=Matrix.Translation(c) @ rm, verts=tmp.verts)
        self._merge(tmp, mat)

    def add_bm(self, tmp, mat):
        """Добавить готовый bmesh (он освобождается)."""
        self._merge(tmp, mat)

    def deform_front(self):
        _front_deform(self.bm)

    def obj(self, name, c, parent=None, sharp=35.0):
        me = bpy.data.meshes.new(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        _shade(me, sharp)
        o = bpy.data.objects.new(name, me)
        c.objects.link(o)
        if parent is not None:
            o.parent = parent
        return o


def _shade(me, sharp=35.0):
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(sharp))
    except Exception:
        pass
    me.update()


def _solid_box(x0, x1, y0, y1, z0, z1, vert_bevel=0.0, seg=4, front=0.0, rim=0.0):
    """Короб: front — радиус передних вертикальных углов, vert_bevel — задних углов и верха."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=bm.verts)

    def vertical(e):
        return abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-6

    if front > 0:
        es = [e for e in bm.edges if vertical(e) and e.verts[0].co.x > x1 - 1e-6]
        bmesh.ops.bevel(bm, geom=es, offset=front, segments=8, profile=0.5, affect="EDGES")
    if rim > 0:      # скруглить верхнюю и нижнюю кромки: вид литого пластика
        es = [e for e in bm.edges if not vertical(e)
              and (min(e.verts[0].co.z, e.verts[1].co.z) > z1 - 1e-6
                   or max(e.verts[0].co.z, e.verts[1].co.z) < z0 + 1e-6)
              and max(e.verts[0].co.x, e.verts[1].co.x) > x0 + 1e-6]
        bmesh.ops.bevel(bm, geom=es, offset=rim, segments=3, profile=0.5, affect="EDGES")
    if vert_bevel > 0:
        es = [e for e in bm.edges
              if (vertical(e) and e.verts[0].co.x < x0 + 1e-6 and e.verts[1].co.x < x0 + 1e-6)
              or min(e.verts[0].co.z, e.verts[1].co.z) > z1 - 1e-6]
        bmesh.ops.bevel(bm, geom=es, offset=vert_bevel, segments=seg, profile=0.5, affect="EDGES")
    return bm


def front_dx(y, z):
    """Сдвиг точки передка назад: выгиб в плане плюс завал лобового выше RAKE_Z0."""
    t = min(1.0, abs(y) / (HW - R_FRONT))
    return -BOW * t * t - RAKE * max(0.0, z - RAKE_Z0)


def _cut(bm, co, no):
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=co, plane_no=no)


def _front_deform(bm):
    """Передок: выгнуть в плане и завалить лобовое. Сначала режем сетку, чтобы было чему гнуться."""
    for y in (0.0, 0.2, 0.4, 0.6, 0.8, HW - R_FRONT):
        for s in ((1,) if y == 0 else (-1, 1)):
            _cut(bm, (0, s * y, 0), (0, 1, 0))
    _cut(bm, (0, 0, RAKE_Z0), (0, 0, 1))
    for v in bm.verts:
        # плавный спад на 15 см за началом скругления: иначе на углах крыши остаются «уши»
        w = min(1.0, max(0.0, (v.co.x - (X_FRONT - R_FRONT - 0.15)) / 0.15 + 1e-3))
        if w > 0:
            v.co.x += w * front_dx(v.co.y, v.co.z)
    bm.normal_update()


def _bm_obj(bm, name, c):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    c.objects.link(o)
    return o


# ---------------------------------------------------------------- материалы
def _mat(name, color=None, rough=0.5, metal=0.0, emit=None, strength=0.0, alpha=1.0, coat=0.0, spec=None):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")
    if color is not None:
        b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Alpha"].default_value = alpha
    if spec is not None:
        b.inputs["Specular IOR Level"].default_value = spec
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.08
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = strength
    return m


def _sock(sockets, ident):
    for s in sockets:
        if s.identifier == ident:
            return s
    raise KeyError(ident)


def _mix(nt, fac, a, b, x=0, y=0, blend="MIX"):
    """Смешение цветов узлом Mix; входы берём по идентификатору (интерфейс русский)."""
    n = kit.node(nt, "ShaderNodeMix", x, y)
    n.data_type = "RGBA"
    n.blend_type = blend
    for ident, v in (("Factor_Float", fac), ("A_Color", a), ("B_Color", b)):
        s = _sock(n.inputs, ident)
        if hasattr(v, "is_linked"):
            nt.links.new(v, s)
        elif isinstance(v, (int, float)):
            s.default_value = v
        else:
            s.default_value = (*v, 1.0)
    return _sock(n.outputs, "Result_Color")


def _math(nt, op, a, b=None, x=0, y=0, clamp=False):
    n = kit.node(nt, "ShaderNodeMath", x, y)
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if hasattr(v, "is_linked"):
            nt.links.new(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


def _noise(nt, vec, scale, detail=2.0, rough=0.5, x=0, y=0):
    n = kit.node(nt, "ShaderNodeTexNoise", x, y)
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs[0]


def _ramp(nt, val, p0, p1, x=0, y=0):
    """Линейная ступенька: 0 при p0, 1 при p1."""
    n = kit.node(nt, "ShaderNodeMapRange", x, y)
    n.inputs[1].default_value, n.inputs[2].default_value = p0, p1
    n.inputs[3].default_value, n.inputs[4].default_value = 0.0, 1.0
    n.clamp = True
    nt.links.new(val, n.inputs[0])
    return n.outputs[0]


def _scaled(nt, vec, scale, x=0, y=0):
    n = kit.node(nt, "ShaderNodeMapping", x, y)
    n.inputs["Scale"].default_value = scale
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs[0]


def _polyhaven_box(name, asset, scale):
    """Фактура Poly Haven в объектных координатах с коробочной проекцией (UV не нужны)."""
    m = kit.polyhaven_material(name, asset, scale)
    nt = m.node_tree
    coord = kit.first(nt, "ShaderNodeTexCoord")
    mapping = kit.first(nt, "ShaderNodeMapping")
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    for n in nt.nodes:
        if n.bl_idname == "ShaderNodeTexImage":
            n.projection = "BOX"
            n.projection_blend = 0.2
    return m


def _mat_fabric():
    name = "ПАЗ_Обивка"
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = _polyhaven_box(name, "quatrefoil_jacquard_fabric", 5.0)
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    src = b.inputs["Base Color"].links[0].from_socket
    bw = kit.node(nt, "ShaderNodeRGBToBW", -350, 500)
    nt.links.new(src, bw.inputs[0])
    cr = kit.node(nt, "ShaderNodeValToRGB", -200, 500)
    e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.05, (0.012, 0.022, 0.06, 1)
    e[1].position, e[1].color = 0.75, (0.16, 0.25, 0.40, 1)
    nt.links.new(bw.outputs[0], cr.inputs[0])
    nt.links.new(cr.outputs[0], b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.4
    return m


def _mat_floor():
    """Мокрая резина: фактура rubber_tiles, лужицы и снежная слякоть с обуви."""
    name = "ПАЗ_Пол"
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = _polyhaven_box(name, "rubber_tiles", 2.2)
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    coord = kit.first(nt, "ShaderNodeTexCoord").outputs["Object"]
    col = b.inputs["Base Color"].links[0].from_socket
    rgh = b.inputs["Roughness"].links[0].from_socket
    dark = _mix(nt, 1.0, col, (0.16, 0.16, 0.17), -200, 700, blend="MULTIPLY")
    wet = _ramp(nt, _noise(nt, coord, 2.3, 3.0, 0.6, -700, 900), 0.42, 0.60, -500, 900)
    big = _noise(nt, coord, 3.6, 4.0, 0.65, -700, 1150)
    fine = _noise(nt, coord, 38.0, 2.0, 0.6, -700, 1400)
    slush = _ramp(nt, _math(nt, "ADD", big, _math(nt, "MULTIPLY", fine, 0.22, -500, 1400), -350, 1250),
                  0.71, 0.80, -200, 1250)
    c1 = _mix(nt, wet, dark, (0.035, 0.036, 0.04), 0, 800)
    c2 = _mix(nt, slush, c1, (0.62, 0.64, 0.67), 200, 800)
    nt.links.new(c2, b.inputs["Base Color"])
    r1 = _mix(nt, wet, rgh, (0.06, 0.06, 0.06), 0, 500)
    r2 = _mix(nt, slush, r1, (0.55, 0.55, 0.55), 200, 500)
    nt.links.new(r2, b.inputs["Roughness"])
    return m


def _mat_glass(name, fog, wiped=1.0):
    """Запотевшее стекло: маска конденсата, протёртые пятна, подтёки.

    Узел «Запотевание» (Value) — сила конденсата 0…1; set_fog() меняет её.
    Горизонталь маски — x+y: у бортовых стёкол постоянен y, у лобового и заднего — x.
    """
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    coord = kit.node(nt, "ShaderNodeTexCoord", -1700, 0).outputs["Object"]
    sep = kit.node(nt, "ShaderNodeSeparateXYZ", -1500, 0)
    nt.links.new(coord, sep.inputs[0])
    u = _math(nt, "ADD", sep.outputs[0], sep.outputs[1], -1350, 100)
    comb = kit.node(nt, "ShaderNodeCombineXYZ", -1200, 0)
    nt.links.new(u, comb.inputs[0])
    nt.links.new(sep.outputs[2], comb.inputs[2])
    uv = comb.outputs[0]
    val = kit.node(nt, "ShaderNodeValue", -1200, -400)
    val.name = val.label = "Запотевание"
    val.outputs[0].default_value = fog
    # следы ладони и рукава: дуговые полосы внутри крупных пятен (не сплошные дыры)
    patch = _ramp(nt, _noise(nt, _scaled(nt, uv, (0.9, 1.0, 1.7), -1000, 300), 1.5, 1.0, 0.4, -800, 300),
                  0.57, 0.70, -600, 300)
    wv = kit.node(nt, "ShaderNodeTexWave", -800, 520)
    wv.wave_type, wv.bands_direction = "BANDS", "Z"
    wv.inputs["Scale"].default_value = 2.6
    wv.inputs["Distortion"].default_value = 7.0
    wv.inputs["Detail"].default_value = 1.0
    wv.inputs["Detail Scale"].default_value = 0.6
    nt.links.new(_scaled(nt, uv, (0.5, 1.0, 1.0), -1000, 520), wv.inputs["Vector"])
    strokes = _math(nt, "ADD", _math(nt, "MULTIPLY", _ramp(nt, wv.outputs[0], 0.2, 0.8, -600, 520), 0.5,
                                     -450, 520), 0.5, -300, 520)
    wipe = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", patch, strokes, -300, 350), wiped, -150, 350)
    # подтёки: узкие вертикальные дорожки, внизу чаще
    drip = _ramp(nt, _noise(nt, _scaled(nt, uv, (46.0, 1.0, 1.1), -1000, 0), 1.0, 1.0, 0.4, -800, 0),
                 0.66, 0.71, -600, 0)
    low = _ramp(nt, sep.outputs[2], Z_WIN1 + 0.1, Z_WIN0 - 0.2, -800, -200)
    drip = _math(nt, "MULTIPLY", drip,
                 _math(nt, "ADD", _math(nt, "MULTIPLY", low, 0.6, -600, -200), 0.25, -450, -200), -300, 0)
    # отдельные капли
    vo = kit.node(nt, "ShaderNodeTexVoronoi", -800, -850)
    vo.inputs["Scale"].default_value = 55.0
    nt.links.new(uv, vo.inputs["Vector"])
    drops = _math(nt, "MULTIPLY", _ramp(nt, vo.outputs[0], 0.10, 0.03, -600, -850), 0.55, -450, -850)
    # мелкая неровность конденсата
    grain = _noise(nt, uv, 9.0, 3.0, 0.6, -800, -600)
    base = _math(nt, "MULTIPLY", val.outputs[0],
                 _math(nt, "ADD", _math(nt, "MULTIPLY", grain, 0.5, -600, -600), 0.72, -450, -600), -300, -500)
    clear = _math(nt, "MAXIMUM", _math(nt, "MAXIMUM", wipe, drip, -150, 150), drops, 0, 100)
    mask = _math(nt, "MULTIPLY", base,
                 _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", clear, 0.8, 150, 150), 300, 150),
                 450, 0, clamp=True)
    # протёртое стекло остаётся слегка мутным: видны огни улицы, а не чёрная дыра
    nt.links.new(_mix(nt, mask, (0.10, 0.11, 0.12), (0.36, 0.38, 0.40), 600, 250), b.inputs["Base Color"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", mask, 0.50, 600, 0), 0.06, 750, 0),
                 b.inputs["Roughness"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", mask, 0.44, 600, -200), 0.13, 750, -200),
                 b.inputs["Alpha"])
    b.inputs["Specular IOR Level"].default_value = 0.8
    for attr, v in (("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
        try:
            setattr(m, attr, v)
        except Exception:
            pass
    return m


DOOR_FOG = 0.6      # стёкла дверей запотевают слабее: сквозь них в S3 видно лицо героя


def set_fog(root, value, door=None):
    """Сила запотевания окон этого автобуса (0 — чистые, 1 — сплошной конденсат).

    door — отдельное значение для стёкол дверей (по умолчанию value × 0,6).
    """
    for title, v in (("Стекло", value), ("Стекло_двери", value * DOOR_FOG if door is None else door)):
        m = bpy.data.materials.get(f"ПАЗ_{title}_{root['bus_name']}")
        if m:
            m.node_tree.nodes["Запотевание"].outputs[0].default_value = v


ORANGE = (1.0, 0.14, 0.0)       # под тёплым ночным фонарём чисто оранжевый (днём чуть желтее фото)
PAINT_KNEE = 0.75               # яркость (по красному), выше которой краска мягко «упирается»


def _paint(name, color, gloss=0.07, rough=0.28):
    """Оранжевая краска кузова, которая не выцветает в лососевый.

    В AgX насыщенный оранжевый остаётся оранжевым только до яркости ~0,9: ярче (передок под фонарём
    в 7 кВт, свет фар в дымке) он уходит в розовый. Поэтому освещённый диффузный цвет снимается узлом
    «Shader to RGB» и мягко ограничивается: c · K·tanh(r/K) / r — тени и полутона не меняются,
    а пересвет становится плотным оранжевым. Блики даёт отдельный слой лака поверх (не ограничивается).
    """
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.bl_idname != "ShaderNodeOutputMaterial":
            nt.nodes.remove(n)
    out = kit.first(nt, "ShaderNodeOutputMaterial")
    b = kit.node(nt, "ShaderNodeBsdfPrincipled", -900, 0)
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = 0.55
    b.inputs["Specular IOR Level"].default_value = 0.0
    rgb = kit.node(nt, "ShaderNodeShaderToRGB", -650, 0)
    nt.links.new(b.outputs[0], rgb.inputs[0])
    sep = kit.node(nt, "ShaderNodeSeparateColor", -450, 120)
    nt.links.new(rgb.outputs["Color"], sep.inputs[0])
    r = _math(nt, "MAXIMUM", sep.outputs[0], 1e-4, -300, 120)
    k = _math(nt, "DIVIDE", _math(nt, "MULTIPLY", _math(nt, "TANH", _math(nt, "DIVIDE", r, PAINT_KNEE, -150, 160),
                                                         None, 0, 160), PAINT_KNEE, 150, 160), r, 300, 120)
    sc = kit.node(nt, "ShaderNodeVectorMath", 450, 0)
    sc.operation = "SCALE"
    nt.links.new(rgb.outputs["Color"], sc.inputs[0])
    nt.links.new(k, sc.inputs["Scale"])
    em = kit.node(nt, "ShaderNodeEmission", 650, 0)
    nt.links.new(sc.outputs[0], em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    gl = kit.node(nt, "ShaderNodeBsdfGlossy", 650, -200)
    gl.inputs["Color"].default_value = (gloss, gloss, gloss, 1.0)
    gl.inputs["Roughness"].default_value = rough
    add = kit.node(nt, "ShaderNodeAddShader", 850, 0)
    nt.links.new(em.outputs[0], add.inputs[0])
    nt.links.new(gl.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    return m


def _mats(name, crowded):
    fog = 0.95 if crowded else 0.50
    return {
        "orange": _paint("ПАЗ_Оранжевый", ORANGE),
        "black": _mat("ПАЗ_Чёрный", (0.004, 0.004, 0.005), 0.75, spec=0.15),
        "orange_d": _paint("ПАЗ_Оранжевый_тёмный", (ORANGE[0] * 0.55, ORANGE[1] * 0.5, ORANGE[2] * 0.5), gloss=0.12),
        "dark": _mat("ПАЗ_Тёмный", (0.018, 0.018, 0.02), 0.45),
        "rubber": _mat("ПАЗ_Резина", (0.012, 0.012, 0.013), 0.8),
        "rim": _mat("ПАЗ_Диск", (0.42, 0.43, 0.45), 0.42, metal=0.8),
        "lining": _mat("ПАЗ_Обшивка", (0.17, 0.165, 0.16), 0.55),
        "ceiling": _mat("ПАЗ_Потолок", (0.27, 0.26, 0.245), 0.6),
        "plastic": _mat("ПАЗ_Пластик", (0.07, 0.075, 0.085), 0.5),
        "shell": _mat("ПАЗ_Каркас_сиденья", (0.085, 0.085, 0.09), 0.5),
        "rail": _mat("ПАЗ_Поручень", (0.80, 0.40, 0.008), 0.35),
        "metal": _mat("ПАЗ_Металл", (0.55, 0.56, 0.58), 0.35, metal=1.0),
        "chrome": _mat("ПАЗ_Хром", (0.9, 0.9, 0.9), 0.08, metal=1.0),
        "mirror": _mat("ПАЗ_Зеркало", (0.95, 0.95, 0.95), 0.02, metal=1.0),
        "plate": _mat("ПАЗ_Номер", (0.85, 0.85, 0.83), 0.5),
        "valid": _mat("ПАЗ_Валидатор", (0.75, 0.42, 0.02), 0.4),
        "fabric": _mat_fabric(),
        "floor": _mat_floor(),
        "glass": _mat_glass(f"ПАЗ_Стекло_{name}", fog),
        "glass_ws": _mat_glass(f"ПАЗ_Стекло_лоб_{name}", fog * 0.18),
        "glass_door": _mat_glass(f"ПАЗ_Стекло_двери_{name}", fog * DOOR_FOG),
        # светящиеся — свои у каждого автобуса, чтобы lights() управлял ими раздельно
        "head": _mat(f"ПАЗ_Фара_{name}", (0.9, 0.9, 0.85), 0.1, emit=(1.0, 0.93, 0.78)),
        "tail": _mat(f"ПАЗ_Габарит_{name}", (0.35, 0.01, 0.01), 0.25, emit=(1.0, 0.03, 0.02)),
        "stop": _mat(f"ПАЗ_Стоп_{name}", (0.45, 0.01, 0.01), 0.25, emit=(1.0, 0.02, 0.01)),
        "turn": _mat(f"ПАЗ_Поворотник_{name}", (0.75, 0.30, 0.02), 0.25, emit=(1.0, 0.45, 0.03)),
        "marker": _mat(f"ПАЗ_Огонь_крыши_{name}", (0.8, 0.45, 0.05), 0.3, emit=(1.0, 0.55, 0.08)),
        "lamp": _mat(f"ПАЗ_Лампа_салона_{name}", (0.9, 0.85, 0.75), 0.4, emit=(1.0, 0.66, 0.36)),
        "screen": _mat(f"ПАЗ_Экран_{name}", (0.02, 0.03, 0.05), 0.2, emit=(0.55, 0.75, 1.0)),
        "sign": _mat(f"ПАЗ_Табло_{name}", (0.3, 0.15, 0.01), 0.4, emit=(1.0, 0.50, 0.05)),
    }


# ---------------------------------------------------------------- кузов
HUMPS = [(AXLE_F, 0.48), (AXLE_R, 0.68)]     # (ось, выступ короба арки от борта)


def ground_z(x, y):
    """Высота опоры в салоне: пол или короб колёсной арки."""
    for ax, depth in HUMPS:
        if abs(x - ax) < HUMP_HALF + 0.02 and abs(y) > HW - depth - 0.02:
            return HUMP_TOP
    return Z_FLOOR


def _boolean(target, ops):
    for o, op in ops:
        md = target.modifiers.new("b", "BOOLEAN")
        md.object, md.operation, md.solver = o, op, "EXACT"
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(target.evaluated_get(dg))
    target.modifiers.clear()
    old = target.data
    target.data = me
    bpy.data.meshes.remove(old)
    for o, _ in ops:
        me_o = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(me_o)


def _body(c, root, M):
    hull = _solid_box(X_REAR, X_FRONT, -HW, HW, Z_SKIRT, H_BODY, 0.14, front=R_FRONT)
    cav = _solid_box(X_REAR + WALL, X_FRONT - WALL, -HW + WALL, HW - WALL, Z_FLOOR, Z_CEIL, 0.10,
                     front=R_FRONT - WALL)
    _front_deform(hull)
    _front_deform(cav)
    hull_bvh, cav_bvh = BVHTree.FromBMesh(hull), BVHTree.FromBMesh(cav)
    body = _bm_obj(hull, "Кузов", c)
    hull.free()
    cav_o = _bm_obj(cav, "_полость", c)
    cav.free()

    humps = Mesh()
    for ax, depth in HUMPS:
        for s in (-1, 1):
            y0, y1 = sorted((s * (HW - 0.03), s * (HW - depth)))
            humps.box(ax - HUMP_HALF, ax + HUMP_HALF, y0, y1, Z_FLOOR - 0.02, HUMP_TOP, None)
    humps_o = humps.obj("_короба", c)

    a = Mesh()      # окна, двери с площадкой колодца, колёсные ниши (не пересекаются между собой)
    for x0, x1 in WIN_RIGHT:
        a.box(x0, x1, -HW - 0.1, -HW + 0.08, Z_WIN0, Z_WIN1, None)
    for x0, x1 in WIN_LEFT:
        a.box(x0, x1, HW - 0.08, HW + 0.1, Z_WIN0, Z_WIN1, None)
    a.box(*WIN_DRIVER, HW - 0.08, HW + 0.1, Z_DRV0, Z_WIN1, None)
    for s in (-1, 1):
        y0, y1 = sorted((s * WS_Y[0], s * WS_Y[1]))
        wsc = Mesh()
        wsc.box(X_FRONT - R_FRONT - 0.02, X_FRONT + 0.5, y0, y1, *WS_Z, None)
        for v in wsc.bm.verts:
            v.co.x -= BOW + RAKE * (v.co.z - RAKE_Z0)
        a.add_bm(wsc.bm, None)
    a.box(X_REAR - 0.1, X_REAR + 0.08, -RW_Y, RW_Y, *RW_Z, None)
    for x0, x1 in DOOR_X.values():
        a.box(x0, x1, -HW - 0.1, -HW + WELL_D, Z_STEP1, Z_DOOR1, None)
    for ax, depth in HUMPS:
        cut = depth - 0.08
        for s in (-1, 1):
            a.disc((ax, s * (HW - cut / 2 + 0.05), WHEEL_R), "Y", 0.50, cut + 0.1, None, n=28)
    a_o = a.obj("_вырезы", c)
    _boolean(body, [(cav_o, "DIFFERENCE"), (humps_o, "UNION"), (a_o, "DIFFERENCE")])

    me = body.data
    me.materials.clear()
    order = ["orange", "dark", "rubber", "lining", "ceiling", "floor", "plastic"]
    for k in order:
        me.materials.append(M[k])
    idx = {k: i for i, k in enumerate(order)}
    for p in me.polygons:
        ce, n = p.center, p.normal
        k = "rubber"
        if hull_bvh.find_nearest(ce)[3] < 2e-3:
            k = "dark" if ce.z < Z_SKIRT + 1e-3 else "orange"
        elif any(abs(ce.x - ax) < 0.51 and ce.z < WHEEL_R + 0.51 and abs(ce.y) > HW - (d - 0.08) - 1e-3
                 for ax, d in HUMPS):
            k = "plastic"
        elif cav_bvh.find_nearest(ce)[3] < 2e-3:
            k = "floor" if n.z > 0.5 else ("ceiling" if ce.z > Z_CEIL - 0.12 else "lining")
        elif any(abs(ce.x - ax) < HUMP_HALF + 1e-3 and abs(ce.y) > HW - d - 1e-3
                 and Z_FLOOR - 0.03 < ce.z < HUMP_TOP + 1e-3 for ax, d in HUMPS):
            k = "floor"
        elif (any(x0 - 1e-3 < ce.x < x1 + 1e-3 for x0, x1 in DOOR_X.values())
              and -HW + WALL < ce.y < -HW + WELL_D + 1e-3 and ce.z < Z_FLOOR + 1e-3):
            k = "floor" if n.z > 0.5 else "plastic"
        p.material_index = idx[k]
    _shade(me)
    body.parent = root
    return body


# ---------------------------------------------------------------- лобовое стекло
WS_BULGE = 0.045          # стрела выпуклости каждой половины наружу
WS_T = 0.065              # ширина резиновой окантовки
WS_R = (0.30, 0.10, 0.18, 0.10)   # радиусы проёма в резине: верх-наружный, верх у стойки, низ-наружный, низ у стойки


def _ws_range():
    """Проём половины лобового в развёртке: u — вдоль обшивки от оси автобуса, z — высота."""
    a = HW - R_FRONT
    return WS_Y[0], a + R_FRONT * math.pi / 2 + 0.02, WS_Z[0], WS_Z[1]


def ws_bulge(u, z):
    u0, u1, z0, z1 = _ws_range()
    p = max(-1.0, min(1.0, (u - (u0 + u1) / 2) / ((u1 - u0) / 2)))
    q = max(-1.0, min(1.0, (z - (z0 + z1) / 2) / ((z1 - z0) / 2)))
    return WS_BULGE * (1 - p * p) * (1 - q * q)


def ws_point(u, z, s, off=0.02, lift=0.0):
    """Точка лобового: off — глубина под обшивкой, lift — подъём над стеклом; s — борт (−1 правый)."""
    a = HW - R_FRONT
    d = ws_bulge(u, z) + lift - off
    if u <= a:
        x, y = X_FRONT + d, u
    elif u <= a + R_FRONT * math.pi / 2:
        ph = (u - a) / R_FRONT
        x, y = X_FRONT - R_FRONT + (R_FRONT + d) * math.cos(ph), a + (R_FRONT + d) * math.sin(ph)
    else:
        x, y = X_FRONT - R_FRONT - (u - a - R_FRONT * math.pi / 2), a + R_FRONT + d
    return (x + front_dx(min(y, HW), z), s * y, z)


def _rounded(rect, radii):
    """Проверка «внутри скруглённого прямоугольника» в развёртке; radii как WS_R."""
    u0, u1, z0, z1 = rect
    corners = ((1, 1, radii[0]), (0, 1, radii[1]), (1, 0, radii[2]), (0, 0, radii[3]))

    def inside(u, z):
        if not (u0 < u < u1 and z0 < z < z1):
            return False
        for cu, cz, r in corners:
            du = u - (u1 - r) if cu else (u0 + r) - u
            dz = z - (z1 - r) if cz else (z0 + r) - z
            if du > 0 and dz > 0 and du * du + dz * dz > r * r:
                return False
        return True
    return inside


def _ws_ring(g, mat, inner, outer, off):
    """Кольцо между двумя контурами на поверхности лобового, для обеих половин."""
    u0, u1, z0, z1 = _ws_range()
    cu, cz = (u0 + u1) / 2, (z0 + z1) / 2
    angs = sorted(set([math.tau * i / 160 for i in range(160)]
                      + [math.atan2(zz - cz, uu - cu) % math.tau for uu in (u0, u1) for zz in (z0, z1)]))

    def reach(fn, du, dz):
        lo, hi = 0.0, 3.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if fn(cu + du * mid, cz + dz * mid):
                lo = mid
            else:
                hi = mid
        return lo

    bm = bmesh.new()
    for s in (-1, 1):
        ring = []
        for th in angs:
            du, dz = math.cos(th), math.sin(th)
            ti, to = reach(inner, du, dz), reach(outer, du, dz)
            ring.append((bm.verts.new(ws_point(cu + du * ti, cz + dz * ti, s, off)),
                         bm.verts.new(ws_point(cu + du * to, cz + dz * to, s, off))))
        for i in range(len(ring)):
            (a0, b0), (a1, b1) = ring[i], ring[(i + 1) % len(ring)]
            bm.faces.new((a0, b0, b1, a1))
    g.add_bm(bm, mat)


def _windshield(g, M):
    """Выпуклые половины лобового, толстая резиновая окантовка со скруглениями
    и оранжевые уголки кузова между прямым вырезом и скруглённой резиной."""
    u0, u1, z0, z1 = _ws_range()
    e, nu, nz = 0.012, 28, 18
    bm = bmesh.new()
    for s in (-1, 1):
        grid = [[bm.verts.new(ws_point(u0 - e + (u1 - u0 + 2 * e) * i / nu, z0 - e + (z1 - z0 + 2 * e) * j / nz, s))
                 for j in range(nz + 1)] for i in range(nu + 1)]
        for i in range(nu):
            for j in range(nz):
                bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
    g.add_bm(bm, M["glass_ws"])
    t = WS_T
    hole = _rounded((u0, u1, z0, z1), (0, 0, 0, 0))
    rubber_out = _rounded((u0, u1, z0, z1), tuple(r + t for r in WS_R))
    rubber_in = _rounded((u0 + 0.03, u1 - t, z0 + t, z1 - t), WS_R)
    _ws_ring(g, M["orange"], rubber_out, hole, 0.002)
    _ws_ring(g, M["rubber"], rubber_in, rubber_out, 0.012)


def _glass(c, root, M):
    g = Mesh()
    e, y_in, y_out = 0.012, HW - 0.026, HW - 0.018
    for x0, x1 in WIN_RIGHT:
        g.box(x0 - e, x1 + e, -y_out, -y_in, Z_WIN0 - e, Z_WIN1 + e, M["glass"])
    for x0, x1 in WIN_LEFT:
        g.box(x0 - e, x1 + e, y_in, y_out, Z_WIN0 - e, Z_WIN1 + e, M["glass"])
    g.box(WIN_DRIVER[0] - e, WIN_DRIVER[1] + e, y_in, y_out, Z_DRV0 - e, Z_WIN1 + e, M["glass_ws"])
    g.box(X_REAR + 0.018, X_REAR + 0.026, -RW_Y - e, RW_Y + e, RW_Z[0] - e, RW_Z[1] + e, M["glass"])
    _windshield(g, M)
    return g.obj("Стёкла", c, root)


def _text_mesh(text, size, c):
    cu = bpy.data.curves.new("_текст", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude = text, size, "CENTER", "CENTER", 0.003
    o = bpy.data.objects.new("_текст", cu)
    c.objects.link(o)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.curves.remove(cu)
    return me


def _exterior(c, root, M, route):
    m = Mesh()
    xa, xb = X_REAR + 0.15, X_FRONT - R_FRONT - 0.36
    fr, rr = DOOR_X["front"], DOOR_X["rear"]
    arches = [(AXLE_R - 0.52, AXLE_R + 0.52), (AXLE_F - 0.52, AXLE_F + 0.52)]

    def strip(s, x0, x1, z0, z1):
        if x1 - x0 > 0.01:
            y0, y1 = sorted((s * (HW - 0.002), s * (HW + 0.004)))
            m.box(x0, x1, y0, y1, z0, z1, M["black"])

    def strips(s, z0, z1, breaks):
        x = xa
        for b0, b1 in sorted(breaks):
            strip(s, x, b0, z0, z1)
            x = b1
        strip(s, x, xb, z0, z1)

    # чёрная оконная полоса: рамки и стойки окон; тонкий молдинг ниже и тёмная юбка по низу борта
    zb0, zb1 = Z_WIN0 - 0.06, Z_WIN1 + 0.05
    for s, wins, doors in ((1, WIN_LEFT + [WIN_DRIVER], []), (-1, WIN_RIGHT, [rr, fr])):
        dd = [(d0 - 0.012, d1 + 0.012) for d0, d1 in doors]
        strips(s, zb0, Z_WIN0, dd)
        strips(s, Z_WIN1, zb1, dd)
        strips(s, Z_WIN0, Z_WIN1, list(wins) + dd)
        for d0, d1 in dd:
            strip(s, d0, d1, Z_DOOR1 + 0.012, zb1)
            strip(s, d0 - 0.09, d0, Z_STEP1 + 0.02, zb0)       # чёрные стойки рамы двери
            strip(s, d1, d1 + 0.09, Z_STEP1 + 0.02, zb0)
        strips(s, 0.74, 0.77, arches + dd)
        strips(s, Z_SKIRT, 0.40, arches + dd)
    # люки и два янтарных габарита на переднем крае крыши
    for x0 in (0.8, -2.4):
        m.box(x0, x0 + 0.8, -0.35, 0.35, H_BODY - 0.01, H_BODY + 0.04, M["ceiling"], bevel=0.02)
    xf = X_FRONT
    xt = xf + front_dx(0.75, H_BODY) - 0.20
    for s in (-1, 1):
        y0, y1 = sorted((s * 0.72, s * 0.80))
        m.box(xt - 0.025, xt + 0.025, y0 + 0.01, y1 - 0.01, H_BODY - 0.005, H_BODY + 0.025, M["marker"], bevel=0.008)

    # --- литые накладки передка: бампер и корпуса фар огибают углы; это оболочки поверх обшивки
    def shell(solid, cut_middle=None):
        _front_deform(solid)
        part = _bm_obj(solid, "_накладка", c)
        solid.free()
        core = _solid_box(xf - 0.6, xf - 0.03, -HW + 0.03, HW - 0.03, 0.1, 1.5, front=R_FRONT - 0.03)
        _front_deform(core)
        ops = [(_bm_obj(core, "_сердцевина", c), "DIFFERENCE")]
        core.free()
        if cut_middle:
            mid = Mesh()
            mid.box(xf - 1.0, xf + 1.0, -cut_middle, cut_middle, 0.0, 2.0, None)
            ops.append((mid.obj("_середина", c), "DIFFERENCE"))
        _boolean(part, ops)
        out = bmesh.new()
        out.from_mesh(part.data)
        me_p = part.data
        bpy.data.objects.remove(part, do_unlink=True)
        bpy.data.meshes.remove(me_p)
        return out

    bmp = Mesh()
    bmp.add_bm(shell(_solid_box(xf - 0.25, xf + 0.08, -HW - 0.015, HW + 0.015, BUMP_Z[0], BUMP_Z[1],
                                front=R_FRONT + 0.06, rim=0.04)), M["orange"])
    bmp.add_bm(shell(_solid_box(xf - 0.25, xf + 0.02, -HW - 0.004, HW + 0.004, Z_SKIRT, BUMP_Z[0] + 0.02,
                                front=R_FRONT + 0.01)), M["dark"])
    bmp.add_bm(shell(_solid_box(xf - 0.22, xf + 0.05, -HW - 0.015, HW + 0.015, POD_Z[0], POD_Z[1],
                                front=R_FRONT + 0.05, rim=0.07), cut_middle=POD_Y0), M["orange"])
    bmp.obj("Бампер_передний", c, root)

    f = Mesh()      # мелкие детали передка: гнутся вместе с ним
    # бампер: пустая табличка, круглые гнёзда противотуманок и заглушки, щели в нижней губе
    zb = (BUMP_Z[0] + BUMP_Z[1]) / 2
    f.box(xf + 0.078, xf + 0.088, -0.26, 0.26, zb - 0.035, zb + 0.10, M["plate"], bevel=0.003)
    for y in (-0.80, -0.47, 0.47, 0.80):      # гнёзда в цвет кузова, с тенью по контуру
        f.disc((xf + 0.079, y, zb + 0.04), "X", 0.050, 0.006, M["orange_d"], n=18)
        f.disc((xf + 0.082, y, zb + 0.04), "X", 0.041, 0.010, M["orange"], n=18, bevel=0.004)
    for s in (-1, 1):
        y0, y1 = sorted((s * 0.14, s * 0.62))
        f.box(xf + 0.070, xf + 0.083, y0, y1, BUMP_Z[0] + 0.045, BUMP_Z[0] + 0.075, M["rubber"])
    # выступающая панель решётки с фасками: два утопленных прямоугольника, кружок без знака, три щели
    f.box(xf - 0.02, xf + 0.03, -GRILLE_Y, GRILLE_Y, GRILLE_Z[0], GRILLE_Z[1], M["orange"], bevel=0.02, seg=3)
    for s in (-1, 1):
        y0, y1 = sorted((s * 0.09, s * (GRILLE_Y - 0.10)))
        f.box(xf + 0.024, xf + 0.033, y0, y1, GRILLE_Z[0] + 0.24, GRILLE_Z[0] + 0.40, M["orange_d"], bevel=0.003)
    f.disc((xf + 0.030, 0.0, GRILLE_Z[0] + 0.32), "X", 0.055, 0.010, M["orange_d"], n=20, bevel=0.003)
    for dz in (0.04, 0.105, 0.17):
        f.box(xf + 0.024, xf + 0.033, -GRILLE_Y + 0.06, GRILLE_Y - 0.06, GRILLE_Z[0] + dz,
              GRILLE_Z[0] + dz + 0.028, M["rubber"])
    # фары в корпусах: крупная снаружи, меньшая ближе к центру, маленький поворотник у самого угла
    zl = (POD_Z[0] + POD_Z[1]) / 2
    for s in (-1, 1):
        for y, r in ((0.785, 0.062), (0.955, 0.048)):
            f.disc((xf + 0.052, s * y, zl), "X", r + 0.010, 0.010, M["chrome"], n=20, bevel=0.003)
            f.disc((xf + 0.057, s * y, zl), "X", r, 0.016, M["head"], n=20, bevel=0.004)
        f.disc((xf + 0.050, s * 1.07, zl), "X", 0.024, 0.012, M["turn"], n=14, bevel=0.003)
    # чёрная центральная стойка лобового (накладка поверх оранжевой перемычки)
    f.box(xf - 0.004, xf + 0.005, -WS_Y[0] - 0.006, WS_Y[0] + 0.006, WS_Z[0] - 0.02, WS_Z[1] + 0.02, M["black"])
    # маршрут — карточка внутри за стеклом у правого борта
    f.box(xf - 0.075, xf - 0.055, -0.97, -0.63, 1.74, 1.96, M["rubber"])
    f.deform_front()
    f.obj("Перед", c, root)

    # два длинных дворника лежат по выпуклому стеклу: оси внизу, щётки сходятся к центральной стойке
    for yp, yt, zt in ((-0.55, -0.10, 2.05), (0.71, 0.12, 2.05)):
        sg = -1 if yp < 0 else 1
        pts = [ws_point(abs(yp + (yt - yp) * i / 12), 1.50 + (zt - 1.50) * i / 12, sg, lift=0.020) for i in range(13)]
        m.path(pts, 0.009, M["rubber"], n=6)
        m.ball(pts[0], 0.011, M["rubber"], n=10)
        m.ball(pts[-1], 0.009, M["rubber"], n=6)
    # зеркала: крупные чёрные головки сбоку на уровне середины лобового
    xp = xf + front_dx(HW, 2.10)                 # передняя кромка стойки на высоте зеркала
    ys, z0, z1 = MIRROR[-1]
    m.path([(xf + front_dx(HW, 2.74) - 0.26, -HW + 0.035, 2.74), (xp - 0.02, -HW - 0.08, 2.74),
            (xp + 0.13, -ys, 2.64), (xp + 0.15, -ys, z1 - 0.01)], 0.012, M["plastic"], n=8)   # правое — сверху
    ys, z0, z1 = MIRROR[1]
    m.path([(xf + front_dx(HW, 1.44) - 0.30, HW - 0.02, 1.44), (xp + 0.02, HW + 0.10, 1.47),
            (xp + 0.15, ys + 0.10, 1.56), (xp + 0.15, ys, z0 + 0.01)], 0.012, M["plastic"], n=8)  # левое — снизу
    for s in (-1, 1):
        ys, z0, z1 = MIRROR[s]
        y0, y1 = sorted((s * (ys - 0.10), s * (ys + 0.10)))
        m.box(xp + 0.125, xp + 0.180, y0, y1, z0, z1, M["plastic"], bevel=0.025, seg=3)
        m.box(xp + 0.120, xp + 0.130, y0 + 0.02, y1 - 0.02, z0 + 0.02, z1 - 0.02, M["mirror"])
    # корма: бампер, фонари, табличка
    xr = X_REAR
    m.box(xr - 0.07, xr + 0.03, -1.17, 1.17, 0.30, 0.60, M["dark"], bevel=0.03)
    for s in (-1, 1):
        y0, y1 = sorted((s * 0.86, s * 1.04))
        m.box(xr - 0.014, xr + 0.004, y0, y1, 0.86, 1.03, M["tail"], bevel=0.004)
        m.box(xr - 0.014, xr + 0.004, y0, y1, 1.045, 1.25, M["stop"], bevel=0.004)
        m.box(xr - 0.014, xr + 0.004, y0, y1, 1.265, 1.40, M["turn"], bevel=0.004)
        y0, y1 = sorted((s * 0.80, s * 0.95))
        m.box(xr - 0.010, xr + 0.004, y0, y1, 2.52, 2.57, M["tail"], bevel=0.003)
    m.box(xr - 0.010, xr + 0.004, -0.26, 0.26, 0.70, 0.82, M["plate"], bevel=0.003)
    ext = m.obj("Кузов_детали", c, root)

    # номер маршрута на табло
    me = _text_mesh(route, 0.12, c)
    me.transform(Matrix(((0, 0, 1, xf - 0.048), (1, 0, 0, -0.80), (0, 1, 0, 1.85), (0, 0, 0, 1))))
    for v in me.vertices:
        v.co.x += front_dx(v.co.y, v.co.z)
    me.materials.append(M["sign"])
    t = bpy.data.objects.new("Табло_номер", me)
    c.objects.link(t)
    t.parent = root

    # колёса
    w = Mesh()
    for ax, dual in ((AXLE_F, False), (AXLE_R, True)):
        for s in (-1, 1):
            ys = [HW - 0.04 - 0.13] if not dual else [HW - 0.04 - 0.125, HW - 0.04 - 0.125 - 0.27]
            for y in ys:
                w.disc((ax, s * y, WHEEL_R), "Y", WHEEL_R, 0.25, M["rubber"], n=28, bevel=0.035)
            yo = s * (HW - 0.04)
            w.disc((ax, yo - s * 0.008, WHEEL_R), "Y", 0.27, 0.03, M["rim"], n=24, bevel=0.006)
            w.disc((ax, yo - s * (0.0 if not dual else 0.03), WHEEL_R), "Y", 0.11, 0.07, M["rim"], n=12,
                   bevel=0.012)
        w.tube((ax, -HW + 0.3, WHEEL_R), (ax, HW - 0.3, WHEEL_R), 0.06, M["plastic"], n=8)
    w.obj("Колёса", c, root)
    return ext


# ---------------------------------------------------------------- салон
RAIL_Z = 2.58
RAIL_Y_L, RAIL_Y_R = 0.20, -0.63
PART_X = 1.805                        # перегородка водителя
STANCH_L = [PART_X, 0.37, -1.07, -2.51]
STANCH_DOOR = [DOOR_X["front"][0] - 0.045, DOOR_X["front"][1] + 0.045,
               DOOR_X["rear"][1] + 0.045, DOOR_X["rear"][0] - 0.045]
STANCH_R = STANCH_DOOR + [-1.00]
RAIL_X0 = -3.55
TILT = math.radians(-8.0)             # наклон спинки назад


def _seat(m, x, y, M, w=0.43):
    h = w / 2
    zs = Z_SEAT
    m.box(x - 0.22, x + 0.20, y - h + 0.01, y + h - 0.01, zs - 0.13, zs - 0.06, M["shell"], bevel=0.015)
    m.box(x - 0.21, x + 0.21, y - h, y + h, zs - 0.10, zs, M["fabric"], bevel=0.03, seg=3)
    r = Matrix.Rotation(TILT, 4, "Y")
    piv = Vector((x - 0.25, y, zs))
    m.box(x - 0.315, x - 0.265, y - h, y + h, zs - 0.08, zs + 0.60, M["shell"], bevel=0.02, rot=r, pivot=piv)
    m.box(x - 0.29, x - 0.215, y - h + 0.012, y + h - 0.012, zs - 0.01, zs + 0.58, M["fabric"], bevel=0.03,
          seg=3, rot=r, pivot=piv)

    def rp(px, py, pz):
        return piv + r.to_3x3() @ (Vector((px, py, pz)) - piv)

    # ручка на спинке
    m.path([rp(x - 0.29, y - h + 0.07, zs + 0.58), rp(x - 0.29, y - h + 0.07, zs + 0.66),
            rp(x - 0.29, y + h - 0.07, zs + 0.66), rp(x - 0.29, y + h - 0.07, zs + 0.58)],
           0.013, M["rail"], n=8)
    # ножки с пятками
    for dy in (-0.13, 0.13):
        gz = ground_z(x - 0.05, y + dy)
        m.tube((x - 0.05, y + dy, gz), (x - 0.05, y + dy, zs - 0.10), 0.018, M["metal"], n=8)
        m.box(x - 0.11, x + 0.01, y + dy - 0.035, y + dy + 0.035, gz, gz + 0.012, M["metal"], bevel=0.003)


def _interior(c, root, M):
    s = Mesh()
    for st in SEATS:
        _seat(s, st["pos"][0], st["pos"][1], M)
    _seat(s, 2.24, 0.62, M)                      # водитель
    s.obj("Сиденья", c, root)

    r = Mesh()
    top = Z_CEIL + 0.01
    r.path([(RAIL_X0, RAIL_Y_L, top), (RAIL_X0, RAIL_Y_L, RAIL_Z), (PART_X, RAIL_Y_L, RAIL_Z)], 0.016, M["rail"])
    r.path([(RAIL_X0, RAIL_Y_R, top), (RAIL_X0, RAIL_Y_R, RAIL_Z), (STANCH_DOOR[1], RAIL_Y_R, RAIL_Z)],
           0.016, M["rail"])
    for y in (RAIL_Y_L, RAIL_Y_R):
        r.tube((RAIL_X0, y, Z_CEIL - 0.012), (RAIL_X0, y, top), 0.034, M["metal"], n=12)
    for xs, y in [(x, RAIL_Y_L) for x in STANCH_L] + [(x, RAIL_Y_R) for x in STANCH_R]:
        gz = ground_z(xs, y)
        r.tube((xs, y, gz), (xs, y, top), 0.017, M["rail"])
        r.tube((xs, y, gz), (xs, y, gz + 0.012), 0.036, M["metal"])
        r.tube((xs, y, Z_CEIL - 0.012), (xs, y, top), 0.036, M["metal"])
        r.tube((xs, y, RAIL_Z - 0.035), (xs, y, RAIL_Z + 0.035), 0.023, M["metal"])
        x0 = xs - 0.035
        x1 = xs + (0.0 if xs in (PART_X, STANCH_DOOR[1]) else 0.035)
        r.tube((x0, y, RAIL_Z), (x1, y, RAIL_Z), 0.023, M["metal"])
    # валидаторы на стойках у дверей (со стороны прохода)
    for xs in (STANCH_DOOR[0], STANCH_DOOR[2]):
        y = RAIL_Y_R
        r.tube((xs, y, 1.90), (xs, y, 2.02), 0.024, M["plastic"])
        r.box(xs - 0.045, xs + 0.045, y + 0.018, y + 0.085, 1.85, 2.07, M["valid"], bevel=0.012)
        r.box(xs - 0.034, xs + 0.034, y + 0.082, y + 0.089, 1.95, 2.04, M["screen"])
        r.disc((xs, y + 0.086, 1.90), "Y", 0.022, 0.006, M["plastic"], n=12)
    # поручни в колодцах дверей: наклонная труба на двух кронштейнах от перегородки
    # (только у свободного косяка: у стойки с осью встаёт открытая створка)
    for xp, xb in ((STANCH_DOOR[0], DOOR_X["front"][0] + 0.03), (STANCH_DOOR[2], DOOR_X["rear"][1] - 0.03)):
        r.path([(xp, -1.02, 1.25), (xb, -1.02, 1.25), (xb, -0.74, 1.65), (xp, -0.74, 1.65)], 0.016, M["rail"])
    # рама над стеклом перегородки водителя
    r.tube((PART_X, RAIL_Y_L, 2.31), (PART_X, HW - WALL + 0.01, 2.31), 0.014, M["rail"])
    r.obj("Поручни", c, root)

    p = Mesh()
    # перегородки у дверей (на хомутах к стойкам), над полом зазор 2 см
    for xs in STANCH_DOOR:
        z0 = max(ground_z(xs, -1.0), ground_z(xs - 0.03, -1.0), ground_z(xs + 0.03, -1.0)) + 0.02
        p.box(xs - 0.010, xs + 0.010, -HW + WALL + 0.004, RAIL_Y_R - 0.03, z0, 1.70, M["lining"], bevel=0.006)
        for z in (z0 + 0.12, 1.58):
            p.box(xs - 0.014, xs + 0.014, RAIL_Y_R - 0.045, RAIL_Y_R + 0.004, z, z + 0.035, M["metal"])
    # перегородка водителя: глухой низ, стекло сверху
    p.box(PART_X - 0.012, PART_X + 0.012, RAIL_Y_L + 0.03, 0.725, Z_FLOOR + 0.02, 1.70, M["lining"])
    p.box(PART_X - 0.012, PART_X + 0.012, 0.725, HW - WALL - 0.004, HUMP_TOP + 0.02, 1.70, M["lining"])
    p.box(PART_X - 0.004, PART_X + 0.004, RAIL_Y_L + 0.03, HW - WALL - 0.004, 1.69, 2.31, M["glass_ws"])
    for z in (1.0, 1.55, 2.1):
        p.box(PART_X - 0.014, PART_X + 0.014, RAIL_Y_L - 0.004, RAIL_Y_L + 0.045, z, z + 0.035, M["metal"])
    # кабина: панель приборов (повторяет скругление передка), капот двигателя, руль
    p.add_bm(_solid_box(2.56, X_FRONT - 0.16, -0.38, HW - 0.08, Z_FLOOR, 1.38, front=R_FRONT - 0.10),
             M["plastic"])
    p.box(2.08, 2.62, -0.70, 0.22, Z_FLOOR, 1.15, M["shell"], bevel=0.05)
    a, b = Vector((2.66, 0.62, 1.30)), Vector((2.52, 0.62, 1.52))
    p.tube(a, b, 0.022, M["plastic"], n=8)
    ax = (b - a).normalized()
    u = ax.cross(Vector((0, 1, 0))).normalized()
    v = ax.cross(u)
    ring = [b + 0.20 * (math.cos(t) * u + math.sin(t) * v) for t in [i * math.tau / 14 for i in range(15)]]
    p.path(ring, 0.014, M["plastic"], n=8)
    p.ball(ring[0], 0.014, M["plastic"], n=8)
    for t in (0.0, 2.1, 4.2):
        p.tube(b, b + 0.20 * (math.cos(t) * u + math.sin(t) * v), 0.011, M["plastic"], n=6)
    # кожухи приводов дверей над проёмами
    for x0, x1 in DOOR_X.values():
        p.box(x0 - 0.08, x1 + 0.08, -HW + WALL - 0.005, -0.97, 2.45, 2.64, M["plastic"], bevel=0.02)
    # жёлтые кромки ступеней
    for x0, x1 in DOOR_X.values():
        for yy, zz in ((-HW + 0.055, Z_STEP1), (-HW + WELL_D, Z_FLOOR)):
            p.box(x0 + 0.004, x1 - 0.004, yy, yy + 0.04, zz - 0.004, zz + 0.003, M["rail"])
    # потолочные лампы
    for x in (-3.5, -2.3, -1.1, 0.1, 1.3):
        p.box(x - 0.32, x + 0.32, -0.30, -0.13, Z_CEIL - 0.03, Z_CEIL + 0.01, M["plastic"], bevel=0.008)
        p.box(x - 0.30, x + 0.30, -0.285, -0.145, Z_CEIL - 0.036, Z_CEIL - 0.02, M["lamp"], bevel=0.004)
    p.obj("Салон", c, root)


def _lamps(c, root):
    def lamp(name, kind, loc, energy, color, role, size=0.1, rot=None, spot=None):
        d = bpy.data.lights.new(name, kind)
        d.energy, d.color = energy, color
        d.shadow_soft_size = size
        d.shadow_maximum_resolution = 0.01     # тени не переполняют пул теней Eevee (иначе мерцание)
        if role in ("tail", "stop"):
            d.use_shadow = False               # габариты и стопы 4–30 Вт: тень не нужна
        if kind == "SPOT":
            d.spot_size, d.spot_blend = math.radians(spot), 0.5
            d.volume_factor = 0.35         # луч фар в дымке слабее: иначе дымка белит передок в розовый
        o = bpy.data.objects.new(name, d)
        c.objects.link(o)
        o.parent, o.location = root, loc
        if rot:
            o.rotation_euler = rot
        o["role"], o["energy"] = role, energy
        return o

    for i, x in enumerate((-3.5, -2.3, -1.1, 0.1, 1.3)):
        lamp(f"Свет_салона_{i}", "POINT", (x, -0.215, Z_CEIL - 0.10), 34.0, (1.0, 0.66, 0.36), "salon", 0.18)
    for s in (-1, 1):
        lamp(f"Свет_фары_{s}", "SPOT", (X_FRONT + 0.14, s * 0.85, 0.90), 900.0, (1.0, 0.92, 0.78), "head",
             0.06, rot=(math.radians(84), 0, math.radians(-90)), spot=75)
        lamp(f"Свет_габарита_{s}", "POINT", (X_REAR - 0.12, s * 0.95, 0.95), 4.0, (1.0, 0.05, 0.03), "tail", 0.05)
        lamp(f"Свет_стопа_{s}", "POINT", (X_REAR - 0.15, s * 0.95, 1.15), 30.0, (1.0, 0.04, 0.02), "stop", 0.06)


EMIT = {"head": 14.0, "tail": 3.0, "stop": 14.0, "turn": 0.0, "marker": 2.5, "lamp": 5.0, "screen": 2.5,
        "sign": 5.0}
_EMIT_NAMES = {"head": "Фара", "tail": "Габарит", "stop": "Стоп", "turn": "Поворотник",
               "marker": "Огонь_крыши", "lamp": "Лампа_салона", "screen": "Экран", "sign": "Табло"}


def lights(root, on=True, stop=False, salon=None):
    """Фары, габариты, табло и свет салона; stop=True зажигает стоп-огни (S4)."""
    name = root["bus_name"]
    salon = on if salon is None else salon
    state = {"head": on, "tail": on, "marker": on, "sign": on, "turn": False,
             "stop": stop, "lamp": salon, "screen": salon, "salon": salon}
    for k, title in _EMIT_NAMES.items():
        m = bpy.data.materials.get(f"ПАЗ_{title}_{name}")
        if m:
            b = kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")
            b.inputs["Emission Strength"].default_value = EMIT[k] if state[k] else 0.0
    for o in root.children:
        if o.type == "LIGHT" and "role" in o:
            o.data.energy = o["energy"] if state.get(o["role"], on) else 0.0


# ---------------------------------------------------------------- двери
DOOR_SECONDS = 0.75


def _leaf(c, root, M, key):
    x0, x1 = DOOR_X[key]
    g, s = 0.010, 0.006                  # зазор тела створки и толщина уплотнителя: до косяка 4 мм
    xa, xb = x0 + g, x1 - g
    z0, z1 = Z_STEP1 + 0.016, Z_DOOR1 - 0.008
    yo, ym, yi = -HW, -HW + LEAF_T / 2, -HW + LEAF_T
    zg0, zg1 = 0.56, z1 - 0.09            # стекло почти во всю створку, чёрная рама
    xm = (xa + xb) / 2
    m = Mesh()
    for (ya, yb, mat) in ((yo, ym, M["dark"]), (ym, yi, M["lining"])):
        m.box(xm - 0.02, xm + 0.02, ya, yb, zg0, zg1, mat)      # средний брус: вид двух створок
        m.box(xa, xa + 0.07, ya, yb, z0, z1, mat)
        m.box(xb - 0.07, xb, ya, yb, z0, z1, mat)
        m.box(xa + 0.07, xb - 0.07, ya, yb, z0, zg0, mat)
        m.box(xa + 0.07, xb - 0.07, ya, yb, zg1, z1, mat)
    m.box(xa + 0.06, xb - 0.06, ym - 0.004, ym + 0.004, zg0 - 0.01, zg1 + 0.01, M["glass_door"])
    # резиновые уплотнители по кромкам
    m.box(xa - s, xa, yo + 0.004, yi - 0.004, z0, z1, M["rubber"])
    m.box(xb, xb + s, yo + 0.004, yi - 0.004, z0, z1, M["rubber"])
    m.box(xa - s, xb + s, yo + 0.004, yi - 0.004, z1, z1 + s, M["rubber"])
    m.box(xa - s, xb + s, yo + 0.004, yi - 0.004, z0 - s, z0, M["rubber"])
    # внутренняя ручка поперёк стекла
    yh = yi + 0.03
    m.path([(xa + 0.035, yi - 0.005, 1.40), (xa + 0.035, yh, 1.40), (xb - 0.035, yh, 1.40),
            (xb - 0.035, yi - 0.005, 1.40)], 0.012, M["rail"], n=8)
    o = m.obj(f"Дверь_{key}", c, root)
    o["door"] = key
    return o


def door_pose(s, key):
    """Положение створки для доли открытия s (0 — закрыта, 1 — открыта): (location, rot_z).

    Механизм поворотно-сдвижной двери (прямило Скотта — Рассела): точка A створки едет
    по линии порога y = DOOR_YT к точке O, точка B уходит от O в глубь колодца по линии,
    перпендикулярной борту; AB = DOOR_W. Открытая створка стоит перпендикулярно борту
    в 3 см от стенки колодца, наружу за обшивку не выступает.
    """
    t = min(1.0, max(0.0, s))
    th = (math.pi / 2) * t * t * (3 - 2 * t)
    ox, oy = door_pivot(key)
    phi = -DOOR_SIDE[key] * th
    cs, sn = math.cos(phi), math.sin(phi)
    loc = (ox - (cs * ox - sn * oy), oy + DOOR_W * math.sin(th) - (sn * ox + cs * oy), 0.0)
    return loc, phi


def _leaves(root, door="all"):
    return [o for o in root.children if "door" in o and door in ("all", o["door"])]


def set_doors(root, s, door="all"):
    """Поставить створки в положение s без ключей."""
    for o in _leaves(root, door):
        loc, phi = door_pose(s, o["door"])
        o.location = loc
        o.rotation_euler = (0.0, 0.0, phi)


def door_anim(root, frame_open, frame_close=None, door="all", seconds=DOOR_SECONDS):
    """Ключи дверей: с frame_open створки открываются, с frame_close закрываются.

    Движение длится seconds (по умолчанию 0,75 с = 18 кадров при 24 к/с); ключ на каждый кадр,
    потому что створка одновременно поворачивается и смещается.
    Возвращает (кадр конца открытия, кадр конца закрытия).
    """
    n = max(2, round(seconds * bpy.context.scene.render.fps))
    for o in _leaves(root, door):
        k = o["door"]

        def key(f, s):
            loc, phi = door_pose(s, k)
            o.location = loc
            o.rotation_euler = (0.0, 0.0, phi)
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_euler", frame=f)

        key(frame_open - 1, 0.0)
        for i in range(n + 1):
            key(frame_open + i, i / n)
        if frame_close is not None:
            key(frame_close - 1, 1.0)
            for i in range(n + 1):
                key(frame_close + i, 1.0 - i / n)
    return frame_open + n, (frame_close + n if frame_close is not None else None)


def _world_bvh(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(o.matrix_world)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    pts = [v.co.copy() for v in bm.verts]
    bm.free()
    return tree, pts


def check_doors(root, steps=5):
    """Пересечения створок со всем автобусом в steps положениях (0…1).

    Возвращает список строк: положение, число пересекающихся пар треугольников
    и наименьший зазор от вершин створки до остальных деталей (и обратно).
    """
    bpy.context.view_layer.update()
    leaves = _leaves(root)
    others = [o for o in root.children if o.type == "MESH" and o not in leaves]
    static = {o.name: _world_bvh(o) for o in others}
    out = []
    for i in range(steps):
        s = i / (steps - 1)
        set_doors(root, s)
        bpy.context.view_layer.update()
        for lf in leaves:
            tree, pts = _world_bvh(lf)
            hits, gap, near = 0, 9.0, ""
            for name, (t2, p2) in static.items():
                hits += len(tree.overlap(t2))
                for p in pts:
                    r = t2.find_nearest(p, 0.3)
                    if r[0] is not None and r[3] < gap:
                        gap, near = r[3], name
                for p in p2:
                    r = tree.find_nearest(p, 0.3)
                    if r[0] is not None and r[3] < gap:
                        gap = r[3]
                        near = name
            out.append(f"s={s:.2f} {lf['door']:5} пересечений={hits} зазор={gap * 1000:.1f} мм ({near})")
    set_doors(root, 0.0)
    return out


# ---------------------------------------------------------------- сборка
def build(name="ПАЗ", crowded=True, route="45"):
    """Автобус в коллекции name; возвращает корневой Empty.

    crowded меняет только запотевание окон и то, что вернёт meta(): люди добавляются отдельно.
    """
    c = kit.coll(name)
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.5
    c.objects.link(root)
    root["bus_name"], root["crowded"] = name, crowded
    M = _mats(name, crowded)
    _body(c, root, M)
    _glass(c, root, M)
    _exterior(c, root, M, route)
    _interior(c, root, M)
    for k in DOOR_X:
        _leaf(c, root, M, k)
    _lamps(c, root)
    for o in root.children:
        o.name = f"{name}_{o.name}"
    set_fog(root, 0.95 if crowded else 0.50)
    lights(root, True)
    return root
