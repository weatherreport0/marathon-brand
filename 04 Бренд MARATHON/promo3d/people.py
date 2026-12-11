"""Люди промо-ролика: low-poly фигуры в зимней одежде, герой, пассажиры крупного плана, команда.

Запуск (сборка people.blend, контрольные кадры, FBX для Mixamo):
    blender-launcher.exe -b --python people.py

Из других модулей:
    import people
    obj = people.make("жен", people.CROWD[3], "прохожая")   # один меш, T-поза, лицом в −Y, стопы на Z=0
    people.set_expression(hero, 1, frame=120)                # 0 нейтр., 1 расстроен, 2 улыбка
    people.skin_like(obj, rigged_mesh, armature)             # перенос весов со скелета Mixamo на вариант
    people.rematerial(imported_obj)                          # вернуть материалы по именам слотов после Mixamo

Система координат фигуры: X — влево-вправо, −Y — вперёд (лицо), Z — вверх. Размеры в метрах.
UV всех тканей — в метрах (u вокруг детали, v вдоль), поэтому фактуры одного масштаба на всех деталях.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # noqa: E402

FACES = kit.TEX / "faces"
UPLOAD = HERE / "mixamo" / "upload"
CHECK = kit.OUT / "check" / "people"
ШАГ_ШВА = 0.12          # высота стёганой полосы пуховика, м (совпадает с маской швов в материале)
СДВИГ_РУКАВА = 7.0      # сдвиг u у рукавов: молния рисуется только там, где |u| мало (перёд корпуса)
ПУСТОЙ_UV = (0.012, 0.012)  # прозрачный угол текстуры лица: туда уходит UV кожи вне лица


# ───────────────────────── сборщик меша ─────────────────────────

class Кольцо:
    """Сечение детали: точки по кругу, центр и оси плоскости сечения."""

    def __init__(self, pts, c, ea, eb, off, v=None):
        self.pts, self.c, self.ea, self.eb, self.off, self.v = pts, c, ea, eb, off, v

    def периметр(self):
        n = len(self.pts)
        return sum((self.pts[i] - self.pts[(i + 1) % n]).length for i in range(n))

    def радиус(self):
        return sum((p - self.c).length for p in self.pts) / len(self.pts)


ОСИ = {  # ось детали → (ea, eb): eb смотрит на шов UV, ea поперёк
    "Z": (Vector((1, 0, 0)), Vector((0, 1, 0))),    # шов сзади, u=0 спереди
    "X": (Vector((0, 1, 0)), Vector((0, 0, -1))),   # рукава: шов снизу
    "Y": (Vector((1, 0, 0)), Vector((0, 0, -1))),   # обувь, капюшон: шов снизу
}


def кольцо(c, rx, ry, n=8, axis="Z", e=2.0, off=0.5, k=0.0, v=None):
    """Суперэллипс: rx вдоль ea, ry вдоль eb. e=2 — эллипс, больше — «коробка».
    k — скос: точки сзади (вдоль eb) опускаются по оси детали на k·b (шапки, причёски)."""
    ea, eb = ОСИ[axis]
    ось = ea.cross(eb)
    c = Vector(c)
    pts = []
    for j in range(n):
        th = 2 * math.pi * (j + off) / n
        s, co = math.sin(th), math.cos(th)
        a = rx * math.copysign(abs(s) ** (2 / e), s)
        b = ry * math.copysign(abs(co) ** (2 / e), co)
        pts.append(c + ea * a + eb * b + ось * (k * b))
    return Кольцо(pts, c, ea, eb, off, v)


class Лепка:
    """Копит детали в одном bmesh: слоты материалов по именам, UV в метрах."""

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []

    def слот(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _грань(self, vs, uvs, si):
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = si
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv].uv = uv
        return f

    def труба(self, rings, mat, u0=0.0, v0=0.0, caps=(True, True)):
        """Натянуть поверхность на кольца. Возвращает список граней."""
        si = self.слот(mat)
        n = len(rings[0].pts)
        vv, acc = [], v0
        for i, r in enumerate(rings):
            if i:
                p = rings[i - 1]
                acc += math.hypot((r.c - p.c).length, r.радиус() - p.радиус())
            vv.append(r.v if r.v is not None else acc)
        verts = [[self.bm.verts.new(p) for p in r.pts] for r in rings]
        per = [r.периметр() for r in rings]
        faces = []
        for i in range(len(rings) - 1):
            for j in range(n):
                j2 = (j + 1) % n
                ua = ((j + rings[i].off) / n - 0.5)
                ub = ((j + 1 + rings[i].off) / n - 0.5)
                f = self._грань(
                    [verts[i][j], verts[i][j2], verts[i + 1][j2], verts[i + 1][j]],
                    [(ua * per[i] + u0, vv[i]), (ub * per[i] + u0, vv[i]),
                     (ub * per[i + 1] + u0, vv[i + 1]), (ua * per[i + 1] + u0, vv[i + 1])], si)
                if f:
                    faces.append(f)
        for flag, idx in ((caps[0], 0), (caps[1], -1)):
            if flag:
                r = rings[idx]
                uvs = [((p - r.c).dot(r.ea) + u0, (p - r.c).dot(r.eb) + vv[idx]) for p in r.pts]
                f = self._грань(verts[idx], uvs, si)
                if f:
                    faces.append(f)
        return faces

    def лента(self, path, side, hw, ht, mat, closed=False, nside=4, scale=None, e=2.0):
        """Протянуть сечение вдоль ломаной. side — куда смотрит «ширина» (ht), hw — толщина поперёк.
        nside=4 — прямоугольник (ремни), больше — овал (шарф, пальцы). scale — множитель по точкам."""
        si = self.слот(mat)
        path = [Vector(p) for p in path]
        m = len(path)
        side = Vector(side).normalized()
        frames = []
        for i, p in enumerate(path):
            a = path[(i - 1) % m] if (closed or i > 0) else p
            b = path[(i + 1) % m] if (closed or i < m - 1) else p
            t = (b - a).normalized()
            sd = side - t * side.dot(t)
            sd = sd.normalized() if sd.length > 1e-6 else t.orthogonal().normalized()
            rad = t.cross(sd).normalized()
            k = scale[i] if scale else 1.0
            pts = []
            for j in range(nside):
                th = 2 * math.pi * (j + 0.5) / nside
                s, co = math.sin(th), math.cos(th)
                if nside == 4:
                    a2, b2 = math.copysign(ht, s), math.copysign(hw, co)
                else:
                    a2 = ht * math.copysign(abs(s) ** (2 / e), s)
                    b2 = hw * math.copysign(abs(co) ** (2 / e), co)
                pts.append(p + sd * (a2 * k) + rad * (b2 * k))
            frames.append(pts)
        verts = [[self.bm.verts.new(p) for p in fr] for fr in frames]
        per = sum((frames[0][j] - frames[0][(j + 1) % nside]).length for j in range(nside))
        vv, acc = [0.0], 0.0
        for i in range(1, m + 1):
            acc += (path[i % m] - path[i - 1]).length
            vv.append(acc)
        faces = []
        for i in range(m if closed else m - 1):
            i2 = (i + 1) % m
            for j in range(nside):
                j2 = (j + 1) % nside
                ua, ub = j / nside * per, (j + 1) / nside * per
                f = self._грань([verts[i][j], verts[i][j2], verts[i2][j2], verts[i2][j]],
                                [(ua, vv[i]), (ub, vv[i]), (ub, vv[i + 1]), (ua, vv[i + 1])], si)
                if f:
                    faces.append(f)
        if not closed:
            for idx in (0, -1):
                fr = frames[idx]
                f = self._грань(verts[idx], [((q - path[idx]).x, (q - path[idx]).z) for q in fr], si)
                if f:
                    faces.append(f)
        return faces

    def грани(self, pts, faces, mat, uv=None):
        """Произвольная мелкая деталь (нос, пуговица)."""
        si = self.слот(mat)
        vs = [self.bm.verts.new(p) for p in pts]
        out = []
        for f in faces:
            uvs = [uv or (pts[i][0], pts[i][2]) for i in f]
            out.append(self._грань([vs[i] for i in f], uvs, si))
        return out

    def объект(self, name, c=None):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))   # гладкое затенение, как на PS2;
        try:                                                               # острыми остаются только крутые рёбра
            me.set_sharp_from_angle(angle=math.radians(50))
        except AttributeError:
            pass
        for mname in self.mats:
            me.materials.append(МАТ[mname]())
        ob = bpy.data.objects.new(name, me)
        (c or bpy.context.scene.collection).objects.link(ob)
        return ob


def эллипс_путь(c, a, b, n):
    """Замкнутая ломаная по эллипсу: c + a·cos + b·sin."""
    c, a, b = Vector(c), Vector(a), Vector(b)
    return [c + a * math.cos(2 * math.pi * i / n) + b * math.sin(2 * math.pi * i / n) for i in range(n)]


def интерп(table, t, smooth=False):
    """Таблица [(t, v1, v2, ...)] → значения в точке t (линейно или сглаженно)."""
    if t <= table[0][0]:
        return table[0][1:]
    if t >= table[-1][0]:
        return table[-1][1:]
    for i in range(len(table) - 1):
        a, b = table[i], table[i + 1]
        if a[0] <= t <= b[0]:
            f = (t - a[0]) / (b[0] - a[0])
            if not smooth:
                return tuple(x + (y - x) * f for x, y in zip(a[1:], b[1:]))
            p0 = table[max(i - 1, 0)]
            p3 = table[min(i + 2, len(table) - 1)]
            out = []
            for k in range(1, len(a)):  # Катмулл — Ром
                y0, y1, y2, y3 = p0[k], a[k], b[k], p3[k]
                out.append(0.5 * ((2 * y1) + (-y0 + y2) * f + (2 * y0 - 5 * y1 + 4 * y2 - y3) * f * f
                                  + (-y0 + 3 * y1 - 3 * y2 + y3) * f ** 3))
            return tuple(out)
    return table[-1][1:]


def tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


# ───────────────────────── цвета ─────────────────────────

def lin(c):
    """sRGB (0–1) → линейный цвет."""
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def _hex(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


ЦВЕТ = {k: _hex(v) for k, v in {  # sRGB; приглушённая зимняя гамма и несколько акцентов
    "чёрный": "1c1c1f", "графит": "34363b", "серый": "6d7076", "светло-серый": "a9aaad",
    "тёмно-синий": "1f2c4d", "синий": "2f4a7c", "бордо": "6b1a26", "горчичный": "b98a22",
    "хаки": "565a3a", "бежевый": "b9a383", "молочный": "d9d2c4", "коричневый": "5a3d2a",
    "рыжий": "9a5a2c", "бирюзовый": "1f6f75", "пыльно-розовый": "b9808a", "сливовый": "4a2a44",
    "красный": "d2201c", "белый": "e6e4df", "песочный": "c9a36a", "тёмно-зелёный": "24402f",
}.items()}
КОЖА = {"светлая": _hex("e3b596"), "смуглая": _hex("c98f6c"), "бледная": _hex("ecc7ad"), "румяная": _hex("dba188")}
ВОЛОСЫ = {"тёмные": _hex("2a1e19"), "каштан": _hex("5a3a24"), "русые": _hex("8a6a44"), "светлые": _hex("c9a86a"),
          "седые": _hex("a9a6a0"), "рыжие": _hex("8f4a22"), "чёрные": _hex("151312")}
ВСЕ_ЦВЕТА = ЦВЕТ | КОЖА | ВОЛОСЫ


# ───────────────────────── узлы материалов ─────────────────────────

МАТ = {}  # имя материала → функция, которая его строит (или возвращает готовый)


def _сокет(x):
    return isinstance(x, bpy.types.NodeSocket)


def _вход(nt, sock, x):
    if _сокет(x):
        nt.links.new(x, sock)
    elif x is not None:
        if isinstance(x, tuple) and len(x) == 3 and len(sock.default_value) == 4:
            x = (*x, 1.0)
        sock.default_value = x


def _math(nt, op, a, b=None, c=None, clamp=False):
    n = kit.node(nt, "ShaderNodeMath")
    n.operation, n.use_clamp = op, clamp
    for i, x in enumerate((a, b, c)):
        _вход(nt, n.inputs[i], x)
    return n.outputs[0]


def _mix(nt, fac, a, b, blend="MIX"):
    n = kit.node(nt, "ShaderNodeMix")
    n.data_type, n.blend_type = "RGBA", blend
    _вход(nt, n.inputs[0], fac)
    _вход(nt, n.inputs[6], a)
    _вход(nt, n.inputs[7], b)
    return n.outputs[2]


def _диапазон(nt, x, a0, a1, b0, b1, smooth=True):
    n = kit.node(nt, "ShaderNodeMapRange")
    n.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
    for i, v in enumerate((x, a0, a1, b0, b1)):
        _вход(nt, n.inputs[i], v)
    return n.outputs[0]


def _uv(nt):
    tc = kit.node(nt, "ShaderNodeTexCoord", -1400, 0)
    sep = kit.node(nt, "ShaderNodeSeparateXYZ", -1200, 0)
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    return tc.outputs["UV"], sep.outputs[0], sep.outputs[1]


def _масштаб(nt, vec, sx, sy):
    n = kit.node(nt, "ShaderNodeMapping")
    n.inputs["Scale"].default_value = (sx, sy, 1.0)
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs[0]


def _шум(nt, vec, scale, detail=2.0, rough=0.55):
    n = kit.node(nt, "ShaderNodeTexNoise")
    nt.links.new(vec, n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    return n.outputs[0]


def _рельеф(nt, bsdf, height, strength=0.5, dist=0.004, normal=None):
    n = kit.node(nt, "ShaderNodeBump")
    n.inputs["Strength"].default_value = strength
    n.inputs["Distance"].default_value = dist
    nt.links.new(height, n.inputs["Height"])
    if normal is not None:
        nt.links.new(normal, n.inputs["Normal"])
    nt.links.new(n.outputs[0], bsdf.inputs["Normal"])
    return n.outputs[0]


def _новый(name, col, rough=0.6):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = kit.first(nt, "ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)   # этот цвет уходит в FBX и виден в Mixamo
    bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*col, 1.0)
    return m, nt, bsdf


def _т(col, k, add=0.0):
    """Оттенок цвета: умножить и подсветлить (для складок, швов, ворса)."""
    return tuple(min(1.0, x * k + add) for x in col) + (1.0,)


def _тени(nt, uv, c, col, сила=1.0, вытяжка=(2.5, 11.0)):
    """Запечённая светотень, как на текстурах PS2: крупные складки и неровная потёртость."""
    ск = _шум(nt, _масштаб(nt, uv, *вытяжка), 1.0, 2.0, 0.5)
    c = _mix(nt, _диапазон(nt, ск, 0.36, 0.62, 0.50 * сила, 0.0), c, _т(col, 0.30))
    c = _mix(nt, _диапазон(nt, ск, 0.60, 0.80, 0.0, 0.20 * сила), c, _т(col, 1.5, 0.04))
    return c, ск


def _детали(nt, u, v, c, col, молния=False, карманы=False, лямки=False, пуговицы=False):
    """Нарисованные детали переда корпуса (u≈0 — середина груди, v — высота от подола):
    молния с планкой, прорезные карманы, пуговицы, лямки рюкзака. Всё с тенью-подложкой."""
    au = _math(nt, "ABSOLUTE", u)
    чёрн = (0.0, 0.0, 0.0, 1.0)
    if молния:
        c = _mix(nt, _диапазон(nt, au, 0.012, 0.035, 0.35, 0.0), c, чёрн)             # тень у планки
        зубцы = _диапазон(nt, au, 0.0030, 0.0042, 1, 0)
        полоски = _math(nt, "GREATER_THAN", _math(nt, "FRACT", _math(nt, "MULTIPLY", v, 380.0)), 0.5)
        c = _mix(nt, зубцы, c, _mix(nt, полоски, (0.04, 0.04, 0.045, 1.0), (0.20, 0.20, 0.22, 1.0)))
    if пуговицы:
        край = _диапазон(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", u, 0.028)), 0.0015, 0.004, 0.75, 0.0)
        c = _mix(nt, край, c, чёрн)                                                  # запах пальто
        c = _mix(nt, _диапазон(nt, _math(nt, "SUBTRACT", u, 0.028), 0.0, 0.03, 0.30, 0.0), c, чёрн)
        dv = _math(nt, "PINGPONG", _math(nt, "ADD", v, 0.02), 0.075)
        r = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "POWER", u, 2.0), _math(nt, "POWER", _math(nt, "SUBTRACT", dv, 0.075), 2.0)))
        выше = _math(nt, "GREATER_THAN", v, 0.30)
        c = _mix(nt, _math(nt, "MULTIPLY", _диапазон(nt, r, 0.013, 0.022, 0.45, 0.0), выше), c, чёрн)
        c = _mix(nt, _math(nt, "MULTIPLY", _диапазон(nt, r, 0.011, 0.013, 1, 0), выше), c, (0.015, 0.014, 0.014, 1.0))
        c = _mix(nt, _math(nt, "MULTIPLY", _диапазон(nt, r, 0.003, 0.007, 0.5, 0), выше), c, (0.16, 0.15, 0.14, 1.0))
    if карманы:
        линия = _math(nt, "ADD", 0.20, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", au, 0.085), 0.9))
        dz = _math(nt, "SUBTRACT", v, линия)
        в_зоне = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", au, 0.085), _math(nt, "LESS_THAN", au, 0.165))
        c = _mix(nt, _math(nt, "MULTIPLY", в_зоне, _диапазон(nt, _math(nt, "ABSOLUTE", _math(nt, "ADD", dz, 0.012)), 0.0, 0.022, 0.40, 0.0)), c, чёрн)
        c = _mix(nt, _math(nt, "MULTIPLY", в_зоне, _диапазон(nt, _math(nt, "ABSOLUTE", dz), 0.002, 0.0045, 0.9, 0.0)), c, чёрн)
    if лямки:
        ось = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", au, 0.098))
        выше = _math(nt, "GREATER_THAN", v, 0.10)
        c = _mix(nt, _math(nt, "MULTIPLY", выше, _диапазон(nt, ось, 0.020, 0.040, 0.45, 0.0)), c, чёрн)   # тень от лямки
        лента = _math(nt, "MULTIPLY", выше, _диапазон(nt, ось, 0.019, 0.021, 1, 0))
        ткань = _mix(nt, _math(nt, "GREATER_THAN", _math(nt, "FRACT", _math(nt, "MULTIPLY", v, 160.0)), 0.5),
                     (0.018, 0.018, 0.02, 1.0), (0.04, 0.04, 0.045, 1.0))
        ткань = _mix(nt, _диапазон(nt, ось, 0.013, 0.016, 0.0, 0.6), ткань, (0.09, 0.09, 0.10, 1.0))      # строчка по краю
        c = _mix(nt, лента, c, ткань)
    return c


def _пуховик(name, col, **дет):
    """Гладкий объёмный пуховик: стёжка, тени под валиками и морщины у швов нарисованы."""
    m, nt, b = _новый(name, col, 0.42)
    uv, u, v = _uv(nt)
    d = _math(nt, "PINGPONG", v, ШАГ_ШВА / 2)                 # расстояние до ближайшего шва
    доля = _math(nt, "FRACT", _math(nt, "DIVIDE", v, ШАГ_ШВА))   # 0 у нижнего шва валика, 1 у верхнего
    шов = _диапазон(nt, d, 0.0, 0.004, 1, 0)
    пух = _диапазон(nt, d, 0.0, ШАГ_ШВА / 2, 0, 1)
    складки = _шум(nt, _масштаб(nt, uv, 60.0, 9.0), 1.0, 3.0, 0.6)   # морщины от стёжки
    у_шва = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, пух), складки)
    _рельеф(nt, b, _math(nt, "ADD", пух, _math(nt, "MULTIPLY", у_шва, 0.4)), 0.35, 0.010)
    c = _mix(nt, _диапазон(nt, доля, 0.0, 0.55, 0.62, 0.0), _т(col, 1), _т(col, 0.22))      # тень в низу валика
    c = _mix(nt, _диапазон(nt, доля, 0.50, 0.85, 0.0, 0.30), c, _т(col, 1.6, 0.05))         # свет на верху валика
    c = _mix(nt, _диапазон(nt, доля, 0.90, 1.0, 0.0, 0.5), c, _т(col, 0.3))
    c = _mix(nt, _math(nt, "MULTIPLY", у_шва, 0.55), c, _т(col, 0.35))
    c = _mix(nt, шов, c, _т(col, 0.12))
    c, ск = _тени(nt, uv, c, col, 0.6)
    c = _детали(nt, u, v, c, col, молния=True, карманы=True, **дет)
    nt.links.new(c, b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.3
    return m


def _нейлон(name, col, **дет):
    """Гладкая куртка или рюкзак: мятость и складки нарисованы."""
    m, nt, b = _новый(name, col, 0.45)
    uv, u, v = _uv(nt)
    мятость = _шум(nt, uv, 11.0, 3.0, 0.6)
    _рельеф(nt, b, мятость, 0.3, 0.005)
    c = _mix(nt, _диапазон(nt, мятость, 0.35, 0.7, 0.0, 0.35), _т(col, 1), _т(col, 0.5))
    c, ск = _тени(nt, uv, c, col, 0.9)
    шов = _диапазон(nt, _math(nt, "PINGPONG", _math(nt, "ADD", v, 0.11), 0.17), 0.0, 0.003, 0.7, 0.0)   # отстрочки
    c = _mix(nt, шов, c, _т(col, 0.3))
    c = _детали(nt, u, v, c, col, молния=True, карманы=True, **дет)
    nt.links.new(c, b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.25
    return m


def _шерсть(name, col, **дет):
    """Пальтовая ткань: диагональный рубчик, ворс, складки."""
    m, nt, b = _новый(name, col, 0.92)
    uv, u, v = _uv(nt)
    диаг = _math(nt, "PINGPONG", _math(nt, "ADD", u, v), 0.0035)
    рубчик = _диапазон(nt, диаг, 0.0, 0.0035, 0, 1)
    ворс = _шум(nt, uv, 420.0, 2.0, 0.7)
    _рельеф(nt, b, _math(nt, "ADD", _math(nt, "MULTIPLY", рубчик, 0.6), ворс), 0.4, 0.002)
    c = _mix(nt, _math(nt, "MULTIPLY", рубчик, 0.3), _т(col, 1), _т(col, 1.5, 0.02))
    c = _mix(nt, _диапазон(nt, ворс, 0.5, 0.8, 0.0, 0.25), c, _т(col, 1.8, 0.04))
    c, ск = _тени(nt, uv, c, col, 1.0)
    if дет:
        c = _детали(nt, u, v, c, col, **дет)
    nt.links.new(c, b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.6
    b.inputs["Sheen Roughness"].default_value = 0.6
    return m


def _свечение(nt, b, цвет, сила):
    """Ровное мягкое свечение и подсветка по краю силуэта (команда в небе)."""
    lw = kit.node(nt, "ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    край = _диапазон(nt, lw.outputs["Facing"], 0.35, 1.0, 0.0, 1.0)
    _вход(nt, b.inputs["Emission Color"], цвет)
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", край, сила * 3.0), сила * 0.22), b.inputs["Emission Strength"])


def _флис(name, col, свет=0.0, **дет):
    """Мягкий флис (худи). свет>0 — свечение для команды."""
    m, nt, b = _новый(name, col, 0.85)
    uv, u, v = _uv(nt)
    ворс = _шум(nt, uv, 260.0, 3.0, 0.7)
    _рельеф(nt, b, ворс, 0.35, 0.003)
    c, ск = _тени(nt, uv, _т(col, 1), col, 0.8 if not свет else 0.35)
    if дет:
        c = _детали(nt, u, v, c, col, **дет)
    nt.links.new(c, b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.5
    if свет:
        _свечение(nt, b, c, свет)
    return m


def _мех(name, col):
    m, nt, b = _новый(name, col, 0.95)
    uv, u, v = _uv(nt)
    пряди = _шум(nt, _масштаб(nt, uv, 260.0, 60.0), 1.0, 3.0, 0.75)
    клочки = _шум(nt, uv, 45.0, 2.0)
    h = _math(nt, "ADD", пряди, клочки)
    _рельеф(nt, b, h, 0.9, 0.012)
    c = _mix(nt, _диапазон(nt, h, 0.6, 1.4, 0.0, 1.0), _т(col, 0.35), _т(col, 1.5, 0.05))
    nt.links.new(c, b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.8
    return m


def _гладкий(name, col, rough=0.5, metal=0.0, emit=0.0, край=0.0):
    m, nt, b = _новый(name, col, rough)
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*col, 1.0)
        b.inputs["Emission Strength"].default_value = emit
    if край:
        _свечение(nt, b, (*col, 1.0), край)
    return m


def _пакет(name, col):
    m, nt, b = _новый(name, col, 0.3)
    uv, u, v = _uv(nt)
    мятый = kit.node(nt, "ShaderNodeTexVoronoi")
    мятый.inputs["Scale"].default_value = 22.0
    nt.links.new(uv, мятый.inputs["Vector"])
    _рельеф(nt, b, мятый.outputs[0], 0.7, 0.01)
    c = _mix(nt, _диапазон(nt, мятый.outputs[0], 0.0, 0.5, 0.25, 0.0), _т(col, 1), _т(col, 0.5))
    nt.links.new(c, b.inputs["Base Color"])
    return m


def _волосы(name, col, свет=0.0, рваный=False):
    m, nt, b = _новый(name, col, 0.5)
    uv, u, v = _uv(nt)
    пряди = _шум(nt, _масштаб(nt, uv, 190.0, 4.0), 1.0, 3.0, 0.65)
    _рельеф(nt, b, пряди, 0.4, 0.004)
    c = _mix(nt, _диапазон(nt, пряди, 0.32, 0.70, 0.0, 1.0), _т(col, 0.35), _т(col, 1.7, 0.03))
    c = _mix(nt, _диапазон(nt, _шум(nt, uv, 9.0, 2.0), 0.4, 0.7, 0.0, 0.35), c, _т(col, 0.3))
    nt.links.new(c, b.inputs["Base Color"])
    nt.links.new(_диапазон(nt, пряди, 0.3, 0.8, 0.35, 0.65), b.inputs["Roughness"])
    if свет:
        _свечение(nt, b, c, свет)
    if рваный:     # рваный нижний край пластины: v=0 внизу, пряди вдоль v
        крупно = _шум(nt, _масштаб(nt, uv, 38.0, 0.0), 1.0, 1.0, 0.5)      # пряди разной длины
        мелко = _шум(nt, _масштаб(nt, uv, 420.0, 0.0), 1.0, 2.0, 0.6)     # волоски по краю
        край = _math(nt, "ADD", _math(nt, "MULTIPLY", крупно, 1.0), _math(nt, "MULTIPLY", мелко, 0.35))
        порог = _math(nt, "SUBTRACT", v, _math(nt, "MULTIPLY", край, 0.5))
        альфа = _math(nt, "MULTIPLY", _диапазон(nt, порог, -0.05, 0.06, 0, 1), _диапазон(nt, v, 0.72, 0.97, 1, 0))   # верх тает
        nt.links.new(альфа, b.inputs["Alpha"])
        try:
            m.surface_render_method = "DITHERED"
        except AttributeError:
            pass
    return m


_ЯРК = {}  # средняя яркость фактуры Poly Haven (чтобы красить её в любой цвет)


def _яркость(img):
    if img.name not in _ЯРК:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        rgb = px.reshape(-1, 4)[::97, :3] ** 2.2
        _ЯРК[img.name] = float((rgb * (0.2126, 0.7152, 0.0722)).sum(1).mean())
    return _ЯРК[img.name]


def _поли(name, asset, scale, col=None, контраст=1.3, рубчик=0.0):
    """Фактура Poly Haven, перекрашенная в col (яркость фактуры сохраняет рисунок ткани).
    рубчик>0 — крупная вязаная резинка поверх (период в метрах)."""
    m = kit.polyhaven_material(name, asset, scale)
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    tex = b.inputs["Base Color"].links[0].from_node
    c = tex.outputs["Color"]
    if col is not None:
        bw = kit.node(nt, "ShaderNodeRGBToBW")
        nt.links.new(c, bw.inputs[0])
        k = _math(nt, "POWER", _math(nt, "DIVIDE", bw.outputs[0], _яркость(tex.image)), контраст)
        c = _mix(nt, 1.0, (*col, 1.0), k, "MULTIPLY")
        b.inputs["Base Color"].default_value = (*col, 1.0)
        m.diffuse_color = (*col, 1.0)
    if рубчик:
        uv, u, v = _uv(nt)
        d = _math(nt, "DIVIDE", _math(nt, "PINGPONG", u, рубчик / 2), рубчик / 2)      # 0 в ложбинке, 1 на валике
        петли = _math(nt, "PINGPONG", _math(nt, "ADD", v, _math(nt, "MULTIPLY", d, рубчик * 0.4)), рубчик * 0.22)
        петля = _диапазон(nt, петли, 0.0, рубчик * 0.22, 0.25, 0.0)
        nm = b.inputs["Normal"].links[0].from_socket if b.inputs["Normal"].links else None
        _рельеф(nt, b, d, 0.25, рубчик * 0.3, nm)
        c = _mix(nt, _диапазон(nt, d, 0.0, 0.55, 0.72, 0.0), c, (0.0, 0.0, 0.0, 1.0))   # тень в ложбинке
        c = _mix(nt, _диапазон(nt, d, 0.6, 1.0, 0.0, 0.22), c, (1.0, 1.0, 1.0, 1.0))    # свет на валике
        c = _mix(nt, петля, c, (0.0, 0.0, 0.0, 1.0))
    nt.links.new(c, b.inputs["Base Color"])
    b.inputs["Sheen Weight"].default_value = 0.4
    return m


def _кожа(name, col, лицо=None, ncol=1):
    """Кожа. лицо — PNG с чертами (прозрачный фон); ncol>1 — атлас мимики с переключателем «мимика»."""
    m, nt, b = _новый(name, col, 0.55)
    if лицо is not None:
        uv, u, v = _uv(nt)
        vec = uv
        if ncol > 1:
            val = kit.node(nt, "ShaderNodeValue", -1400, -300)
            val.name = val.label = "мимика"       # ключуется: 0 нейтр., 1 расстроен, 2 улыбка
            i = _math(nt, "MINIMUM", _math(nt, "ROUND", val.outputs[0]), ncol - 1.0)
            uu = _math(nt, "DIVIDE", _math(nt, "ADD", u, i), float(ncol))
            comb = kit.node(nt, "ShaderNodeCombineXYZ")
            nt.links.new(uu, comb.inputs[0])
            nt.links.new(v, comb.inputs[1])
            vec = comb.outputs[0]
        t = kit.node(nt, "ShaderNodeTexImage")
        t.image = kit.image(лицо)
        t.extension = "EXTEND"
        nt.links.new(vec, t.inputs["Vector"])
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    return m


def _готовый(name, строит):
    """Материал people с этим именем или новый. Заглушку с тем же именем (из FBX после Mixamo) отодвигает."""
    m = bpy.data.materials.get(name)
    if m is not None and m.get("people"):
        return m
    if m is not None:
        m.name = name + ".fbx"
    m = строит()
    m.name = name
    m["people"] = 1
    return m


def мат(тип, цвет="чёрный", **kw):
    """Зарегистрировать материал и вернуть его имя (имя = имя слота, постоянное).
    лямки=True — на перёд корпуса дорисованы лямки рюкзака (имя с хвостом «.лямки»)."""
    лямки = bool(kw.get("лямки"))
    name = f"{тип}.{цвет}" + (".лямки" if лямки else "")
    if name in МАТ:
        return name
    col = lin(ВСЕ_ЦВЕТА.get(цвет, (0.5, 0.5, 0.5)))
    свет = kw.get("свет", 0.5)
    строит = {
        "пуховик": lambda: _пуховик(name, col, лямки=лямки),
        "нейлон": lambda: _нейлон(name, col, лямки=лямки),
        "ранец": lambda: _шерсть(name, col),
        "пальто": lambda: _шерсть(name, col, пуговицы=True, лямки=лямки),
        "парка": lambda: _шерсть(name, col, молния=True, карманы=True, лямки=лямки),
        "худи": lambda: _флис(name, col, молния=True, карманы=True, лямки=лямки),
        "мех": lambda: _мех(name, col),
        "вязка": lambda: _поли(name, "knitted_fleece", 9.0, col, 1.0, рубчик=0.020),
        "трикотаж": lambda: _поли(name, "knitted_fleece", 9.0, col, 1.0),
        "джинсы": lambda: _поли(name, "denim_fabric", 2.2, None if цвет == "деним" else col, 1.2),
        "брюки": lambda: _шерсть(name, col),
        "кожа_изд": lambda: _поли(name, "fabric_leather_01", 2.5, col, 1.2),
        "подошва": lambda: _гладкий(name, col, 0.8),
        "пластик": lambda: _гладкий(name, col, 0.35),
        "экран": lambda: _гладкий(name, col, 0.2, emit=2.5),
        "пакет": lambda: _пакет(name, col),
        "волосы": lambda: _волосы(name, col),
        "пряди": lambda: _волосы(name, col, рваный=True),
        "кожа": lambda: _кожа(name, col),
        "ком": lambda: _флис(name, col, свет=свет),
        "ком_гладь": lambda: _гладкий(name, col, 0.6, край=свет),
        "ком_волосы": lambda: _волосы(name, col, свет=свет),
    }[тип]
    МАТ[name] = lambda: _готовый(name, строит)
    return name


def мат_лица(лицо, волосы=None):
    """Материал кожи с развёрткой головы (волосы по линии роста нарисованы цветом волосы);
    у героя — атлас из трёх выражений."""
    волосы = волосы or ЛИЦА[лицо]["волосы"]
    name = f"кожа.{лицо}.{волосы}"
    if name not in МАТ:
        ncol = 3 if ЛИЦА[лицо].get("мимика") else 1
        МАТ[name] = lambda: _готовый(name, lambda: _кожа(name, lin(КОЖА["светлая"]), текстура_лица(лицо, волосы), ncol))
    return name


# ───────────────────────── лица (текстуры) ─────────────────────────
# Исходники — фронтальные портреты вымышленных людей (сгенерированы, tex/faces/src/).
# Текстура головы — развёртка вокруг: u — угол от лица (0,5 — нос, края — затылок), v — высота от низа шеи
# (T0) до макушки. Портрет ложится на переднюю часть (глаза на высоте 0,555 и на ±0,40 полуширины, рот
# на 0,247 — под эти точки вылеплена голова) и мягко переходит в дорисованные бока и затылок: тон кожи,
# запечённая светотень (виски, за ухом, под челюстью, шея), румянец, волосы по линии роста.
# В левом нижнем углу — заплатка уха. Нижние строки — ровная кожа: туда уходит UV кистей.
# метки = (x левого глаза, x правого, y глаз, y рта) в долях исходной картинки (панели), от левого верхнего угла.

ГЛАЗ_X, ГЛАЗ_T, РОТ_T = 0.40, 0.555, 0.247
T0 = -0.35                 # нижний край развёртки в долях высоты головы (шея)
ХОЛСТ = 1024
ПУСТОЙ_UV = (0.5, 0.004)   # ровная кожа без теней
ЛИЦА = {
    "м1": dict(файл="m1", волосы="русые", метки=(0.3151, 0.6966, 0.3491, 0.7543)),
    "м2": dict(файл="m2", волосы="тёмные", метки=(0.3189, 0.6755, 0.3619, 0.744)),
    "м3": dict(файл="m3", волосы="тёмные", метки=(0.3051, 0.6954, 0.33, 0.745)),
    "м4": dict(файл="m4", волосы="седые", метки=(0.2979, 0.7058, 0.3459, 0.775)),
    "м5": dict(файл="m5", волосы="чёрные", метки=(0.3274, 0.6779, 0.3611, 0.768)),
    "ж1": dict(файл="f1", волосы="каштан", метки=(0.2747, 0.7294, 0.3802, 0.7926)),
    "ж2": dict(файл="f2", волосы="тёмные", метки=(0.3274, 0.6803, 0.3643, 0.7551)),
    "ж3": dict(файл="f3", волосы="каштан", метки=(0.3091, 0.7006, 0.3786, 0.7814)),
    "ж4": dict(файл="f4", волосы="седые", метки=(0.3075, 0.695, 0.3683, 0.7822)),
    "п1": dict(файл="t1", волосы="русые", метки=(0.2987, 0.7042, 0.3874, 0.795)),
    "п2": dict(файл="t2", волосы="русые", метки=(0.3107, 0.6982, 0.3643, 0.781)),
    "герой": dict(файл="hero", волосы="каштан", мимика=True,
                  метки=[(0.2545, 0.7534, 0.4285, 0.7085), (0.2625, 0.75, 0.4295, 0.7095), (0.2574, 0.7563, 0.4295, 0.705)]),
}


def _шум2(h, w, cy, cx, rng):
    """Плавный шум h×w из случайной решётки cy×cx."""
    g = rng.random((cy + 2, cx + 2)).astype(np.float32)
    ys, xs = np.linspace(0, cy, h, dtype=np.float32), np.linspace(0, cx, w, dtype=np.float32)
    yi, xi = ys.astype(int), xs.astype(int)
    fy, fx = (ys - yi)[:, None], (xs - xi)[None, :]
    return (g[yi][:, xi] * (1 - fy) * (1 - fx) + g[yi + 1][:, xi] * fy * (1 - fx)
            + g[yi][:, xi + 1] * (1 - fy) * fx + g[yi + 1][:, xi + 1] * fy * fx)


def _сглаж(x, a, b):
    k = np.clip((x - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def _панель_лица(src, метки, x0, x1, волос):
    """Развёртка головы из портрета (панель x0..x1 исходника): лицо спереди, дорисованные бока, затылок, шея."""
    N = ХОЛСТ
    h, w = src.shape[:2]
    xl, xr, ye, ym = метки
    js, is_ = np.mgrid[0:N, 0:N].astype(np.float32)
    fi = ((is_ + 0.5) / N - 0.5) * 360.0
    t = T0 + (js + 0.5) / N * (1 - T0)
    sn, c = np.sin(np.radians(fi)), np.cos(np.radians(fi))
    af = np.abs(fi)
    tt = np.clip(t, 0, 1)
    rxs = np.array([интерп(ГОЛОВА, float(q), smooth=True)[0] for q in tt[:, 0]], dtype=np.float32)[:, None]
    xn = rxs * np.sign(sn) * np.abs(sn) ** (2 / 2.35)
    t2 = tt + np.where(tt < 0.30, (1 - c) / 2 * (0.30 - tt) / 0.30 * 0.10, 0.0)   # тот же подъём челюсти, что в сетке
    sx = (xl + xr) / 2 + xn * (xr - xl) / (2 * ГЛАЗ_X)
    sy = ye + (ГЛАЗ_T - t2) * (ym - ye) / (ГЛАЗ_T - РОТ_T)
    px = np.clip((x0 + sx * (x1 - x0)) * w - 0.5, x0 * w + 1, x1 * w - 2)
    py = np.clip((1 - sy) * h - 0.5, 0, h - 1.001)          # в Blender строка 0 — нижняя
    ix, iy = np.floor(px).astype(int), np.floor(py).astype(int)
    fx, fy = (px - ix)[..., None], (py - iy)[..., None]
    ix1, iy1 = np.minimum(ix + 1, w - 1), np.minimum(iy + 1, h - 1)
    img = (src[iy, ix] * (1 - fx) * (1 - fy) + src[iy, ix1] * fx * (1 - fy)
           + src[iy1, ix] * (1 - fx) * fy + src[iy1, ix1] * fx * fy)[..., :3]
    перед = af < 40
    щёки = перед & (np.abs(xn) > 0.38) & (np.abs(xn) < 0.62) & (t > 0.30) & (t < 0.42)
    лоб = перед & (np.abs(xn) < 0.45) & (t > 0.68) & (t < 0.76)
    кожа = np.median(img[щёки | лоб], axis=0)
    щека = np.median(img[щёки], axis=0)
    rng = np.random.default_rng(11)
    # бока и затылок: тон кожи, поры, румянец щеки, светотень
    бок = кожа * (1 + (_шум2(N, N, 40, 40, rng) - 0.5)[..., None] * 0.07)
    румянец = np.exp(-(((af - 62) / 24) ** 2 + ((t - 0.38) / 0.11) ** 2))[..., None] * 0.7
    бок = бок * (1 - румянец) + щека * румянец
    S = 1 - 0.20 * (1 - c) / 2
    S *= 1 - 0.12 * np.exp(-(((af - 72) / 15) ** 2 + ((t - 0.61) / 0.09) ** 2))      # висок
    S *= 1 - 0.30 * np.exp(-(((af - 104) / 13) ** 2 + ((t - 0.45) / 0.10) ** 2))     # тень за ухом
    S *= 1 - 0.25 * np.exp(-((t - 0.14) / 0.12) ** 2) * (1 - c) / 2                  # под затылком
    wl = _сглаж(c, 0.20, 0.64) * _сглаж(t, -0.03, 0.02)                              # где лежит портрет
    out3 = бок * S[..., None] * (1 - wl[..., None]) + img * wl[..., None]
    # тень под челюстью и на шее
    верх = 0.045 + 0.07 * (1 - c) / 2
    тень = np.where(t >= 0, 0.60 + 0.40 * _сглаж(t, 0.0, верх), 0.60 + 0.40 * _сглаж(-t, 0.0, 0.15))
    out3 = out3 * тень[..., None]
    # волосы по линии роста: лоб, виски, за ушами, затылок; край рваный
    if волос is not None:
        линия = np.interp(af, [0, 38, 72, 92, 112, 180], [0.80, 0.80, 0.68, 0.50, 0.24, 0.20]).astype(np.float32)
        зачёс = np.where(af < 75, 0.030 * np.sin(np.radians(fi) * 1.2) * _сглаж(75 - af, 0, 25), 0.0)   # набок
        линия = (линия + зачёс + (_шум2(1, N, 1, 9, rng) - 0.5) * 0.05 + (_шум2(1, N, 1, 45, rng) - 0.5) * 0.035
                 + (_шум2(N, N, 50, 260, rng) - 0.5) * 0.045)
        пряди = _шум2(N, N, 6, 300, rng)
        ah = (_сглаж(t - линия, -0.030, 0.035) * (0.70 + 0.30 * _сглаж(t - линия, 0.0, 0.07)))[..., None]
        цвет = np.array(волос, dtype=np.float32) * (0.50 + 0.95 * пряди[..., None])
        out3 = out3 * (1 - ah) + цвет * ah
    # заплатка уха в углу: светлый завиток, тёмная раковина
    ey, ex = int(N * 0.12), int(N * 0.08)
    eu = (is_[:ey, :ex] + 0.5) / ex * 2 - 1
    ev = (js[:ey, :ex] + 0.5) / ey * 2 - 1
    r = np.hypot(eu, ev)
    ухо = (кожа * 0.55 + щека * 0.45) * (0.50 + 0.55 * _сглаж(r, 0.10, 0.72))[..., None] * (1 - 0.18 * _сглаж(r, 0.85, 1.05))[..., None]
    out3[:ey, :ex] = ухо
    out = np.ones((N, N, 4), dtype=np.float32)
    out[..., :3] = np.clip(out3, 0, 1)
    return out


def текстура_лица(лицо, волосы=None, заново=False):
    """PNG развёртки головы в tex/faces/ (у героя — три выражения в ряд). волосы — цвет нарисованных волос."""
    p = ЛИЦА[лицо]
    волосы = волосы or p["волосы"]
    path = FACES / f"{лицо}_{волосы}.png"
    src_path = FACES / "src" / f"{p['файл']}.png"
    if path.exists() and not заново and path.stat().st_mtime >= max(src_path.stat().st_mtime, Path(__file__).stat().st_mtime):
        return path
    im = bpy.data.images.load(str(src_path))
    w, h = im.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    bpy.data.images.remove(im)
    src = buf.reshape(h, w, 4)
    метки = p["метки"] if p.get("мимика") else [p["метки"]]
    n = len(метки)
    arr = np.concatenate([_панель_лица(src, mk, k / n, (k + 1) / n, ВОЛОСЫ[волосы]) for k, mk in enumerate(метки)], axis=1)
    out = bpy.data.images.new(f"_лицо_{лицо}", arr.shape[1], arr.shape[0], alpha=False)
    out.pixels.foreach_set(arr.ravel())
    out.filepath_raw = str(path)
    out.file_format = "PNG"
    out.save()
    bpy.data.images.remove(out)
    return path


def set_expression(obj, выражение, frame=None):
    """Мимика героя: 0 нейтральное, 1 расстроен, 2 улыбка. frame — поставить ключ (ступенькой)."""
    for slot in obj.material_slots:
        m = slot.material
        n = m and m.node_tree and m.node_tree.nodes.get("мимика")
        if n:
            n.outputs[0].default_value = float(выражение)
            if frame is not None:
                n.outputs[0].keyframe_insert("default_value", frame=frame)
                ad = m.node_tree.animation_data
                if ad and ad.action:
                    for fc in getattr(ad.action, "fcurves", []):
                        for kp in fc.keyframe_points:
                            kp.interpolation = "CONSTANT"


# ───────────────────────── тела ─────────────────────────
# Все размеры в метрах. плечо — полуширина до плечевого сустава; таз/талия/грудь — (полуширина, полуглубина);
# голова — (полуширина, полуглубина, высота); рука — радиусы плеча, предплечья, запястья;
# нога — радиусы бедра, колена, икры, щиколотки; шаг — смещение ноги от оси; стопа — длина ботинка.

ТЕЛА = {
    "муж": dict(H=1.80, плечо=0.200, таз=(0.165, 0.115), талия=(0.150, 0.105), грудь=(0.180, 0.120), шея=0.058,
                голова=(0.088, 0.104, 0.252), рука=(0.052, 0.044, 0.034), нога=(0.086, 0.060, 0.058, 0.044),
                шаг=0.094, стопа=0.31),
    "жен": dict(H=1.66, плечо=0.168, таз=(0.172, 0.118), талия=(0.128, 0.092), грудь=(0.152, 0.118), шея=0.048,
                голова=(0.083, 0.098, 0.238), рука=(0.042, 0.036, 0.028), нога=(0.084, 0.054, 0.052, 0.038),
                шаг=0.088, стопа=0.27),
    "круп": dict(H=1.86, плечо=0.228, таз=(0.215, 0.165), талия=(0.228, 0.198), грудь=(0.222, 0.172), шея=0.070,
                 голова=(0.094, 0.110, 0.258), рука=(0.066, 0.054, 0.040), нога=(0.108, 0.072, 0.068, 0.050),
                 шаг=0.118, стопа=0.33),
    "подр": dict(H=1.58, плечо=0.158, таз=(0.138, 0.098), талия=(0.120, 0.086), грудь=(0.138, 0.098), шея=0.045,
                 голова=(0.084, 0.099, 0.240), рука=(0.038, 0.033, 0.027), нога=(0.070, 0.048, 0.046, 0.036),
                 шаг=0.076, стопа=0.27),
    "герой": dict(H=1.77, плечо=0.186, таз=(0.150, 0.105), талия=(0.136, 0.096), грудь=(0.164, 0.112), шея=0.054,
                  голова=(0.090, 0.106, 0.258), рука=(0.047, 0.040, 0.031), нога=(0.078, 0.055, 0.053, 0.041),
                  шаг=0.086, стопа=0.31),
    "ком": dict(H=1.72, плечо=0.178, таз=(0.152, 0.106), талия=(0.134, 0.094), грудь=(0.158, 0.110), шея=0.052,
                голова=(0.090, 0.105, 0.255), рука=(0.045, 0.039, 0.030), нога=(0.078, 0.054, 0.052, 0.040),
                шаг=0.086, стопа=0.29),
    "ком_б": dict(H=1.84, плечо=0.208, таз=(0.172, 0.120), талия=(0.160, 0.112), грудь=(0.190, 0.126), шея=0.060,
                  голова=(0.092, 0.108, 0.258), рука=(0.054, 0.046, 0.035), нога=(0.090, 0.062, 0.060, 0.045),
                  шаг=0.098, стопа=0.31),
}

ГОЛОВА = [  # (доля высоты, rx, ry, сдвиг назад) в долях полуширины и полуглубины головы
    (0.00, 0.34, 0.30, -0.50), (0.05, 0.52, 0.50, -0.34), (0.12, 0.68, 0.66, -0.20), (0.22, 0.80, 0.80, -0.10),
    (0.34, 0.88, 0.90, -0.03), (0.46, 0.94, 0.96, 0.00), (0.58, 0.98, 1.00, 0.02), (0.70, 1.00, 1.02, 0.03),
    (0.82, 0.96, 0.98, 0.04), (0.91, 0.82, 0.84, 0.05), (0.97, 0.55, 0.58, 0.05), (1.00, 0.22, 0.24, 0.05),
]
# Сетка головы: кольца по высоте (гуще у губ, носа, глаз, бровей) и столбцы по углу от лица (гуще спереди).
КОЛЬЦА_ГОЛОВЫ = {
    False: (0, 0.05, 0.10, 0.175, 0.222, 0.247, 0.272, 0.31, 0.355, 0.40, 0.46, 0.52, 0.555, 0.585, 0.615, 0.67,
            0.76, 0.87, 0.95, 1.0),
    True: (0, 0.04, 0.09, 0.135, 0.175, 0.20, 0.222, 0.247, 0.272, 0.30, 0.335, 0.36, 0.385, 0.41, 0.46, 0.51,
           0.535, 0.555, 0.575, 0.595, 0.615, 0.65, 0.71, 0.79, 0.88, 0.95, 1.0),
}
УГЛЫ_ГОЛОВЫ = {False: (0, 8, 16, 25, 36, 50, 68, 92, 122, 152), True: (0, 6, 12, 19, 27, 36, 47, 60, 76, 96, 122, 152)}

ПРИЧЁСКИ = {  # кольца (доля высоты головы, rx, ry, сдвиг назад, скос)
    "короткие": [(0.46, 0.92, 0.50, 0.56, 0), (0.62, 1.05, 0.82, 0.28, 0), (0.80, 1.05, 1.025, 0.055, 0),
                 (0.93, 0.88, 0.92, 0.05, 0), (1.03, 0.40, 0.44, 0.05, 0)],
    "длинные": [(-0.30, 0.80, 0.30, 0.90, 0), (0.08, 1.02, 0.46, 0.74, 0), (0.45, 1.10, 0.64, 0.50, 0),
                (0.62, 1.10, 0.84, 0.28, 0), (0.80, 1.08, 1.035, 0.055, 0), (0.93, 0.90, 0.94, 0.05, 0),
                (1.035, 0.42, 0.46, 0.05, 0)],
    "каре": [(0.08, 1.12, 0.62, 0.52, 0), (0.45, 1.15, 0.74, 0.44, 0), (0.62, 1.12, 0.86, 0.28, 0),
             (0.80, 1.10, 1.035, 0.055, 0), (0.93, 0.90, 0.94, 0.05, 0), (1.035, 0.42, 0.46, 0.05, 0)],
    "объём": [(0.36, 1.14, 0.74, 0.50, 0), (0.62, 1.34, 1.04, 0.30, 0), (0.86, 1.36, 1.32, 0.07, 0),
              (1.10, 1.08, 1.08, 0.07, 0), (1.24, 0.48, 0.48, 0.07, 0)],
    "ёжик": [(0.50, 0.92, 0.50, 0.54, 0), (0.64, 1.03, 0.82, 0.26, 0), (0.82, 1.035, 1.005, 0.045, 0),
             (0.96, 0.84, 0.90, 0.04, 0), (1.06, 0.48, 0.52, 0.03, 0)],
}
ПРИЧЁСКИ["до_плеч"] = [(-0.45, 0.95, 0.23, 1.66, 0), (-0.20, 1.12, 0.35, 1.66, 0), (0.02, 1.16, 0.38, 1.52, 0),
                        (0.14, 1.22, 0.80, 0.70, 0), (0.32, 1.25, 0.82, 0.56, 0), (0.48, 1.22, 0.80, 0.50, 0),
                        (0.62, 1.16, 0.88, 0.28, 0), (0.80, 1.10, 1.035, 0.055, 0), (0.93, 0.90, 0.94, 0.05, 0),
                        (1.035, 0.42, 0.46, 0.05, 0)]
ПРИЧЁСКИ["пучок"] = ПРИЧЁСКИ["короткие"]
ПРИЧЁСКИ["хвост"] = ПРИЧЁСКИ["короткие"]

ШАПКИ = {  # кольца (доля высоты головы, rx, ry, сдвиг назад, скос: минус — затылок ниже)
    "бини": [(0.62, 1.13, 1.13, 0.03, -0.30), (0.76, 1.17, 1.17, 0.03, -0.28), (0.77, 1.11, 1.11, 0.03, -0.28),
             (0.93, 1.05, 1.07, 0.04, -0.18), (1.07, 0.80, 0.84, 0.06, -0.08), (1.15, 0.38, 0.40, 0.07, 0)],
    "высокая": [(0.62, 1.13, 1.13, 0.03, -0.30), (0.78, 1.18, 1.18, 0.03, -0.28), (0.79, 1.11, 1.11, 0.03, -0.28),
                (0.98, 1.07, 1.09, 0.06, -0.15), (1.16, 0.86, 0.90, 0.13, 0.0), (1.27, 0.46, 0.48, 0.21, 0.15)],
    "ушанка": [(0.62, 1.20, 1.19, 0.03, -0.26), (0.84, 1.24, 1.23, 0.03, -0.12), (1.04, 1.16, 1.17, 0.03, 0),
               (1.10, 0.75, 0.75, 0.03, 0)],
    "кепка": [(0.66, 1.09, 1.10, 0.03, -0.20), (0.84, 1.10, 1.11, 0.03, -0.12), (1.00, 0.98, 1.00, 0.04, -0.04),
              (1.08, 0.55, 0.58, 0.05, 0)],
}
ТОЛЩИНА = {"пуховик": 0.050, "куртка": 0.022, "пальто": 0.028, "парка": 0.040, "худи": 0.020}
ТКАНЬ = {"пуховик": "пуховик", "куртка": "нейлон", "пальто": "пальто", "парка": "парка", "худи": "худи"}
ШТАНЫ = {"джинсы": ("джинсы", 0.012), "брюки": ("брюки", 0.020), "колготки": ("трикотаж", 0.004)}


def _г(x, c, w):
    return math.exp(-((x - c) / w) ** 2)


def _черты(xn, t):
    """Рельеф лица: на сколько метров точка (xn — доля полуширины, t — доля высоты) выступает вперёд."""
    d = 0.0
    if 0.33 < t < 0.67:   # нос: спинка от переносицы к кончику, крылья
        h = интерп([(0.33, 0.0), (0.355, 0.012), (0.40, 0.027), (0.46, 0.019), (0.54, 0.011), (0.615, 0.005), (0.67, 0.0)], t)[0]
        w = интерп([(0.33, 0.21), (0.40, 0.19), (0.46, 0.13), (0.615, 0.11)], t)[0]
        d += h * _г(xn, 0, w)
        d += 0.006 * _г(t, 0.385, 0.03) * (_г(xn, 0.17, 0.07) + _г(xn, -0.17, 0.07))
    глаза = _г(xn, ГЛАЗ_X, 0.17) + _г(xn, -ГЛАЗ_X, 0.17)
    d += 0.0050 * _г(t, 0.615, 0.030) * (_г(xn, 0.42, 0.32) + _г(xn, -0.42, 0.32))   # надбровья
    d -= 0.0080 * _г(t, ГЛАЗ_T, 0.036) * глаза                                         # глазные впадины
    d += 0.0030 * _г(t, ГЛАЗ_T, 0.018) * (_г(xn, ГЛАЗ_X, 0.10) + _г(xn, -ГЛАЗ_X, 0.10))  # яблоко под веком
    d += 0.0040 * _г(t, 0.43, 0.07) * (_г(xn, 0.62, 0.20) + _г(xn, -0.62, 0.20))     # скулы
    d += 0.0060 * _г(t, 0.25, 0.06) * _г(xn, 0, 0.32)                                 # область рта
    d += 0.0030 * _г(t, 0.272, 0.016) * _г(xn, 0, 0.20)                               # верхняя губа
    d += 0.0036 * _г(t, 0.222, 0.018) * _г(xn, 0, 0.17)                               # нижняя губа
    d -= 0.0030 * _г(t, РОТ_T, 0.008) * _г(xn, 0, 0.24)                               # линия рта
    d -= 0.0030 * _г(t, 0.175, 0.020) * _г(xn, 0, 0.20)                               # ямка под губой
    d += 0.0060 * _г(t, 0.09, 0.05) * _г(xn, 0, 0.28)                                 # подбородок
    return d


def _точка_головы(a, t, g, лицо=True, k=1.0):
    """Точка поверхности головы: a — угол от лица в градусах (плюс — к +X), t — доля высоты.
    g = (hw, hd, hh, y0, z0); k — отступ наружу (пряди, уши)."""
    hw, hd, hh, y0, z0 = g
    tt = min(max(t, 0.0), 1.0)
    rx, ry, cy = интерп(ГОЛОВА, tt, smooth=True)
    e = 2.35
    s, c = math.sin(math.radians(a)), math.cos(math.radians(a))
    x = rx * hw * math.copysign(abs(s) ** (2 / e), s) * k
    y = y0 + cy * hd - ry * hd * math.copysign(abs(c) ** (2 / e), c) * k
    z = z0 + t * hh
    if tt < 0.30:      # линия челюсти поднимается к затылку
        z += (1 - c) / 2 * (0.30 - tt) / 0.30 * 0.10 * hh
    if лицо and c > 0:
        y -= _черты(x / hw, tt) * (hh / 0.25) * min(1.0, c / 0.45)
    return Vector((x, y, z))


def _сетка(L, mat, rows, углы, ts):
    """Замкнутая по кругу сетка с UV развёртки головы (u — угол, v — высота)."""
    si = L.слот(mat)
    n = len(углы)
    uv = lambda a, t: (0.5 + a / 360.0, (max(t, T0 + 0.19) - T0) / (1 - T0))
    vs = [[L.bm.verts.new(p) for p in row] for row in rows]
    for i in range(len(rows) - 1):
        for j in range(n):
            j2 = (j + 1) % n
            a0, a1 = углы[j], (углы[j + 1] if j + 1 < n else -180)
            L._грань([vs[i][j], vs[i][j2], vs[i + 1][j2], vs[i + 1][j]],
                     [uv(a0, ts[i]), uv(a1, ts[i]), uv(a1, ts[i + 1]), uv(a0, ts[i + 1])], si)
    for idx in (0, -1):
        L._грань(vs[idx], [uv(a, ts[idx]) for a in углы], si)


def _голова(L, mat, g, подробно, лицо, sh, z_низ):
    """Голова сеткой (гладкий череп плюс рельеф лица) и шея, уходящая в ворот."""
    hw, hd, hh, y0, z0 = g
    half = УГЛЫ_ГОЛОВЫ[подробно]
    углы = [180] + list(reversed(half[1:])) + [0] + [-a for a in half[1:]]
    ts = (-0.012,) + tuple(КОЛЬЦА_ГОЛОВЫ[подробно])
    rows = [[_точка_головы(a, max(t, 0.0), g, лицо, 0.25 if t < 0 else 1.0) - Vector((0, 0, 0.004 if t < 0 else 0))
             for a in углы] for t in ts]
    _сетка(L, mat, rows, углы, ts)
    # шея: шире у основания, верх спрятан в голове; спереди подходит под подбородок
    t_низ = (z_низ - z0) / hh
    шея = [(t_низ, 1.14, 0.014), (t_низ * 0.45, 1.02, 0.006), (0.0, 1.0, -0.004), (0.10, 1.02, -0.010), (0.30, 0.95, 0.004)]
    rows = [[Vector((sh * k * math.sin(math.radians(a)), yc - sh * k * 1.06 * math.cos(math.radians(a)), z0 + t * hh))
             for a in углы] for t, k, yc in шея]
    _сетка(L, mat, rows, углы, [q[0] for q in шея])


def _шар(L, c, r, mat, n=6, u0=0.0):
    c = Vector(c)
    rings = [кольцо(c + Vector((0, 0, r * dz)), r * k, r * k, n) for dz, k in
             ((-0.95, 0.35), (-0.5, 0.88), (0.2, 1.0), (0.75, 0.68), (0.98, 0.25))]
    return L.труба(rings, mat, u0=u0)


def make(kind, variant, name, c=None, симметрично=False):
    """Одетый персонаж одним мешем: T-поза, руки горизонтально, лицом в −Y, стопы на Z=0.

    kind — ключ ТЕЛА, variant — словарь из CROWD / DETAILED / HERO / TEAM.
    Тело простое, как у персонажей PS2: гладкие оболочки одежды, детали нарисованы в материалах;
    грани уходят в голову (рельеф лица под текстуру).
    симметрично=True — без сумки через плечо и свисающего конца шарфа (для загрузки в Mixamo)."""
    t, v = ТЕЛА[kind], variant
    H = t["H"]
    D = bool(v.get("детально"))
    ком = v.get("команда")
    nT, nL = (12, 8)
    L = Лепка()
    рюкзак = next((x.split(":")[1] for x in v.get("ноша", ()) if x.startswith("рюкзак")), None)

    def M(тип, цвет, **kw):
        if ком:
            return мат({"кожа": "ком_гладь", "волосы": "ком_волосы"}.get(тип, "ком"), цвет, свет=ком)
        return мат(тип, цвет, **kw)

    hw, hd, hh = (x * 1.08 for x in t["голова"])
    z_подб = H - hh
    z_шея = z_подб - 0.004
    z_пл = z_шея - 0.036 * H
    z_гр = z_пл - 0.085 * H
    z_кол, z_пах, z_таз, z_тал = (H * f for f in (0.275, 0.455, 0.510, 0.600))
    px, (tx, ty), (wx, wy), (gx, gy), sh = t["плечо"], t["таз"], t["талия"], t["грудь"], t["шея"]
    сеч = [(z_пах - 0.02, tx * 0.80, ty * 0.85, 0.0), (z_таз, tx, ty, 0.005), (z_тал, wx, wy, 0.0),
           (z_гр, gx, gy, -0.005), (z_пл - 0.015, px * 0.97, gy * 0.90, 0.0),
           (z_пл + 0.04, px * 0.62, gy * 0.72, 0.005), (z_шея, sh * 1.35, sh * 1.3, 0.01)]

    # ── корпус: одна гладкая оболочка верхней одежды ──
    тип_в, цв_в, длина = v["верх"]
    th = ТОЛЩИНА[тип_в]
    м_верх = M(ТКАНЬ[тип_в], цв_в, лямки=bool(рюкзак))
    м_рукав = M(ТКАНЬ[тип_в], цв_в)
    z_h = длина * H
    if тип_в == "пуховик":      # подол на шве стёжки
        z_h = (z_пл + 0.012) - max(2, round((z_пл + 0.012 - z_h) / ШАГ_ШВА)) * ШАГ_ШВА

    def корп(z, d):
        if z < z_таз:   # ниже таза одежда слегка расходится
            rx, ry, cy = tx * (1 + 0.22 * (z_таз - z)), ty * (1 + 0.25 * (z_таз - z)), 0.005
        else:
            rx, ry, cy = интерп(сеч, z)
        return кольцо((0, cy, z), rx + d, ry + d, nT, e=2.3, v=z - z_h)

    пух = тип_в == "пуховик"
    rings = [корп(z_h, th * (0.8 if пух or тип_в == "худи" else 1.0))]
    if пух or тип_в == "худи":
        rings.append(корп(z_h + 0.05, th * (1.12 if пух else 1.3)))
    for z in (z_таз, z_тал, z_гр, z_пл - 0.015, z_пл + 0.04):
        if z > rings[-1].c.z + 0.05:
            rings.append(корп(z, th * (1.1 if пух else 1.0)))
    шарф = v.get("шарф")
    if шарф:      # под шарфом ворот низкий и узкий
        z_в, r_в = z_шея + 0.010, sh + 0.030
    else:
        z_в, r_в = z_шея + (0.048 if пух else 0.034), sh + th * 0.7 + 0.012
    vв = z_в - z_h
    rings.append(кольцо((0, 0.01, z_шея - 0.008), sh + th + 0.02, sh + th + 0.02, nT, e=2.3, v=vв - 0.03))
    rings.append(кольцо((0, 0.012, z_в), r_в, r_в + 0.002, nT, e=2.3, v=vв))
    rings.append(кольцо((0, 0.012, z_в), r_в - 0.013, r_в - 0.011, nT, e=2.3, v=vв + 0.013))
    rings.append(кольцо((0, 0.012, z_в - 0.045), sh + 0.006, sh + 0.008, nT, e=2.3, v=vв + 0.06))
    L.труба(rings, м_верх)
    перёд = lambda z: (интерп(сеч, max(z, z_таз))[2] - (интерп(сеч, max(z, z_таз))[1] + th)
                       * math.cos(math.pi / nT) ** (2 / 2.3))
    спина = gy + th

    # ── рукава и кисти (варежкой, большой палец отдельно) ──
    ru, rf, rw = (x * 1.18 for x in t["рука"])
    zj = z_пл - 0.02
    La = 0.285 * H
    ths = max(0.012, th * 0.70)
    лок = 0.155 * H
    hs = H / 1.75 * 1.15
    тип_рук = v.get("руки")
    м_кожа = (мат_лица(v["лицо"], v["волосы"][1] if v.get("волосы") else None) if v.get("лицо")
              else M("кожа", v.get("кожа", "светлая")))
    кожа_грани = []
    for s in (-1, 1):
        def рк(d, r):
            return кольцо((s * (px + d), 0, zj), r, r, nL, axis="X", v=d)
        rings = [рк(-0.06, ru * 0.5), рк(0.012, ru + ths * 1.15), рк(лок - 0.035, (ru + rf) / 2 + ths * 1.02),
                 рк(лок + 0.035, (ru + rf) / 2 + ths), рк(La - 0.05, rw + ths * 1.05)]
        rings += ([рк(La - 0.04, rw + ths * 0.5), рк(La, rw + ths * 0.5)] if (пух or тип_в == "худи")
                  else [рк(La, rw + ths * 0.8)])
        L.труба(rings, м_рукав, u0=СДВИГ_РУКАВА)
        xw = px + La
        kk = 1.18 if тип_рук else 1.0
        м_рук = M(*тип_рук) if тип_рук else м_кожа

        def кс(d, ry, rz):
            return кольцо((s * (xw + d * hs), 0, zj), ry * hs * kk, rz * hs * kk, nL, axis="X", e=2.4)
        f = L.труба([кс(-0.04, 0.024, 0.021), кс(0.015, 0.035, 0.021), кс(0.065, 0.046, 0.019),
                     кс(0.12, 0.042, 0.016), кс(0.165, 0.026, 0.011)], м_рук, u0=СДВИГ_РУКАВА)
        f += L.лента([(s * (xw + 0.02 * hs), -0.028 * hs * kk, zj - 0.004),
                      (s * (xw + 0.068 * hs), -0.066 * hs * kk, zj - 0.008),
                      (s * (xw + 0.098 * hs), -0.082 * hs * kk, zj - 0.011)], (0, 0, 1),
                     0.0125 * hs * kk, 0.0125 * hs * kk, м_рук, nside=6, scale=[1.0, 0.95, 0.7])
        if not тип_рук:
            кожа_грани += f

    # ── ноги, таз, обувь блоками ──
    тип_н, цв_н = v["низ"]
    ткань_н, tt = ШТАНЫ[тип_н]
    м_низ = M(ткань_н, цв_н)
    rt, rk, rc, ra = (x * k for x, k in zip(t["нога"], (1.06, 1.15, 1.18, 1.15)))
    шаг = t["шаг"]
    L.труба([кольцо((0, 0, z_пах - 0.015), tx * 0.45, ty * 0.6, nT), кольцо((0, 0.003, z_пах + 0.04), tx * 0.98 + tt, ty + tt, nT),
             кольцо((0, 0.005, z_таз), tx + tt, ty + tt, nT), кольцо((0, 0, z_тал), wx + tt, wy + tt, nT)], м_низ)
    цв_об, выс = v.get("обувь", ("чёрный", 0.16))
    м_об = M("кожа_изд", цв_об)
    м_под = M("подошва", v.get("подошва", "чёрный"))
    fl = t["стопа"] * 1.04
    fw = fl * 0.195
    for s in (-1, 1):
        xl = lambda z: s * шаг * (0.92 + 0.08 * min(1, z / z_пах))
        шир = 1.35 if тип_н == "брюки" else 1.0
        L.труба([кольцо((xl(z_пах), 0, z_пах + 0.11), rt * 0.6, rt * 0.6, nL),
                 кольцо((xl(z_пах), 0, z_пах + 0.03), rt + tt, rt + tt, nL),
                 кольцо((xl(z_кол), -0.004, z_кол + 0.035), rk + tt * шир + 0.004, rk + tt * шир + 0.004, nL),
                 кольцо((xl(z_кол), -0.004, z_кол - 0.035), rk + tt * шир, rk + tt * шир, nL),
                 кольцо((xl(0.19 * H), 0.006, 0.19 * H), rc + tt * шир, rc + tt * шир, nL),
                 кольцо((xl(0.07), 0.004, 0.065), ra + tt * шир + 0.006, ra + tt * шир + 0.006, nL)], м_низ)
        x = xl(0.0)
        под = 0.03
        верх = [(0.29, 0.60, 0.060), (0.22, 0.95, 0.105), (-0.02, 1.0, 0.118), (-0.34, 1.05, 0.094), (-0.66, 0.92, 0.066),
                (-0.72, 0.60, 0.048)]
        L.труба([кольцо((x, y * fl, под * 0.5 + h / 2), fw * k, h / 2, 6, axis="Y", e=3.2) for y, k, h in верх], м_об)
        L.труба([кольцо((x, y * fl * 1.02, под / 2), fw * k * 1.07, под / 2, 6, axis="Y", e=4.0)
                 for y, k, h in (верх[0], верх[1], верх[3], верх[4], верх[5])], м_под)
        L.труба([кольцо((x, 0.022, 0.06), ra + 0.024, ra + 0.03, nL, e=2.3),
                 кольцо((x, 0.016, выс), ra + 0.03 + (0.012 if выс > 0.25 else 0), ra + 0.032 + (0.012 if выс > 0.25 else 0), nL, e=2.3),
                 кольцо((x, 0.016, выс + 0.004), ra + 0.012, ra + 0.012, nL, e=2.3)], м_об)

    # ── голова с шеей (одна развёртка), вылепленные уши ──
    y0 = -0.010
    tz = lambda f: z_подб + f * hh
    есть_лицо = bool(v.get("лицо"))
    g = (hw, hd, hh, y0, z_подб)
    _голова(L, м_кожа, g, D, есть_лицо, sh, z_шея - 0.06)

    def лоб(f):   # y передней поверхности головы на высоте f
        rx, ry, cy = интерп(ГОЛОВА, f, smooth=True)
        return y0 + cy * hd - ry * hd
    шапка = v.get("шапка")
    уши_закрыты = (шапка and шапка[0] in ("бини", "помпон", "высокая_помпон", "ушанка", "капюшон")) or (
        v.get("волосы") and v["волосы"][0] in ("длинные", "каре", "объём", "до_плеч"))
    if есть_лицо and not уши_закрыты:
        for s in (-1, 1):   # ухо: основание, раковина, завиток, внутренний край, слуховая ямка
            P = _точка_головы(s * 97, 0.465, g, False)
            ke = hh / 0.27

            def ух(dx, dy, dz, ry, rz):
                return кольцо((P.x + s * dx * ke, P.y + dy * ke, P.z + dz * ke), ry * ke, rz * ke, 10, axis="X", e=2.2)
            fs = L.труба([ух(-0.008, 0.002, 0.0, 0.009, 0.018), ух(0.004, 0.007, 0.001, 0.015, 0.028),
                          ух(0.011, 0.014, 0.004, 0.017, 0.033), ух(0.0115, 0.013, 0.004, 0.012, 0.026),
                          ух(0.004, 0.008, 0.001, 0.007, 0.015)], м_кожа)
            for f in fs:
                for loop in f.loops:
                    co = loop.vert.co
                    loop[L.uv].uv = (0.04 + (co.y - P.y - 0.008 * ke) / (0.022 * ke) * 0.036,
                                     0.06 + (co.z - P.z - 0.002 * ke) / (0.038 * ke) * 0.054)
    for f in кожа_грани:
        if f:
            for loop in f.loops:
                loop[L.uv].uv = ПУСТОЙ_UV

    # ── волосы (оболочка и пряди-пластины), шапка, капюшон ──
    def по_голове(table, mat, e=2.4, u0=СДВИГ_РУКАВА):
        return L.труба([кольцо((0, y0 + cy * hd, tz(f)), rx * hw, ry * hd, 10, e=e, k=k)
                        for f, rx, ry, cy, k in table], mat, u0=u0)
    волосы = v.get("волосы")
    под_шапкой = bool(шапка)
    if волосы:
        м_вол = M("волосы", волосы[1])
        if not (под_шапкой and волосы[0] in ("короткие", "ёжик", "пучок", "объём")):
            table = ПРИЧЁСКИ[волосы[0]]
            if под_шапкой:
                table = [r for r in table if r[0] <= 0.63]
            по_голове(table, м_вол)
            if волосы[0] == "пучок":
                r = 0.075 if ком else 0.055
                _шар(L, (0, y0 + hd * 0.60, tz(1.0) + r * 0.6), r, м_вол, u0=СДВИГ_РУКАВА)
            if волосы[0] == "хвост":
                kx = 1.5 if ком else 1.0
                L.лента([(0, y0 + hd * 0.95, tz(0.78)), (0, y0 + hd * 1.55, tz(0.62)), (0, y0 + hd * 1.65, tz(0.05)),
                         (0, y0 + hd * 1.45, tz(-0.45))], (1, 0, 0), 0.03 * kx, 0.04 * kx, м_вол, nside=6,
                        scale=[0.8, 1.15, 1.0, 0.4])
        # Пластин-прядей надо лбом нет: линия роста с зачёсом нарисована на коже, край причёски даёт оболочка.
    if шапка and шапка[0] != "капюшон":
        тип_ш = шапка[0]
        м_ш = M("мех" if тип_ш == "ушанка" else ("нейлон" if тип_ш == "кепка" else "вязка"), шапка[1])
        форма = {"помпон": "бини", "высокая_помпон": "высокая"}.get(тип_ш, тип_ш)
        по_голове(ШАПКИ[форма], м_ш, e=3.0 if тип_ш == "ушанка" else 2.4)
        if "помпон" in тип_ш:
            f, rx, ry, cy, k = ШАПКИ[форма][-1]
            _шар(L, (0, y0 + cy * hd + (0.02 if форма == "высокая" else 0), tz(f) + 0.035), 0.055,
                 M("вязка", шапка[2] if len(шапка) > 2 else шапка[1]), u0=СДВИГ_РУКАВА)
        if тип_ш == "ушанка":
            for s in (-1, 1):
                L.труба([кольцо((s * hw * 1.13, 0.014, tz(0.16)), 0.016, 0.040, 6, e=3.0),
                         кольцо((s * hw * 1.17, 0.014, tz(0.30)), 0.022, 0.055, 6, e=3.0),
                         кольцо((s * hw * 1.16, 0.014, tz(0.68)), 0.022, 0.060, 6, e=3.0)], м_ш, u0=СДВИГ_РУКАВА)
        if тип_ш == "кепка":
            yк, zк = лоб(0.72), tz(0.725)
            L.труба([кольцо((0, yк + 0.03, zк), hw * 0.95, 0.008, 6, axis="Y", e=2.5),
                     кольцо((0, yк - 0.06, zк - 0.012), hw * 0.92, 0.006, 6, axis="Y", e=2.5),
                     кольцо((0, yк - 0.115, zк - 0.022), hw * 0.55, 0.005, 6, axis="Y", e=2.5)], м_ш, u0=СДВИГ_РУКАВА)
    hz = hh / 2
    if шапка and шапка[0] == "капюшон":
        zc = tz(0.50)
        кап = [(1.34, 0.30, 0.34), (1.14, 0.90, 0.92), (0.45, 1.30, 1.24), (-0.66, 1.32, 1.26), (-0.67, 1.14, 1.09),
               (-0.02, 1.08, 1.05)]
        L.труба([кольцо((0, y0 + y * hd, zc - (0.03 if y < 1 else 0)), rx * hw, rz * hz, 10, axis="Y", e=2.3)
                 for y, rx, rz in кап], м_рукав, u0=СДВИГ_РУКАВА)
        if len(шапка) > 1 and шапка[1]:
            L.лента(эллипс_путь((0, y0 - 0.66 * hd, zc - 0.03), (1.30 * hw, 0, 0), (0, 0, 1.24 * hz), 12),
                    (0, 1, 0), 0.028, 0.032, M("мех", шапка[1]), closed=True, nside=5)
    elif v.get("капюшон_сзади"):
        yb = спина * 0.8
        kx = 1.25 if ком else 1.0
        L.труба([кольцо((0, yb - 0.01, z_пл + 0.0), 0.10 * kx, 0.04 * kx, 8, e=2.5),
                 кольцо((0, yb + 0.012, z_шея + 0.02), 0.135 * kx, 0.075 * kx, 8, e=2.5),
                 кольцо((0, yb + 0.012, z_шея + 0.07), 0.115 * kx, 0.065 * kx, 8, e=2.5),
                 кольцо((0, yb + 0.0, z_шея + 0.085), 0.06, 0.03, 8, e=2.5)], м_рукав, u0=СДВИГ_РУКАВА)
        if v["капюшон_сзади"] is not True:
            L.лента(эллипс_путь((0, yb + 0.012, z_шея + 0.078), (0.12, 0, 0), (0, 0.07, 0), 10), (0, 0, 1),
                    0.022, 0.022, M("мех", v["капюшон_сзади"]), closed=True, nside=5)

    # ── шарф: одно кольцо поверх низкого ворота, вязка нарисована ──
    if шарф:
        м_шарф = M("вязка", шарф[0])
        толст = 1.18 if (len(шарф) > 1 and шарф[1]) else 1.0
        L.лента(эллипс_путь((0, 0.008, z_шея + 0.014), (sh + 0.058, 0, 0), (0, sh + 0.064, 0.016), 10), (0, 0, 1),
                0.047 * толст, 0.044 * толст, м_шарф, closed=True, nside=6)
        if len(шарф) > 2 and шарф[2] and not симметрично:
            yf = перёд(z_гр + 0.03) - 0.016
            L.лента([(0.05, -(sh + 0.06), z_шея + 0.03), (0.062, yf, z_гр + 0.07), (0.066, перёд(z_гр - 0.1) - 0.016, z_гр - 0.13)],
                    (1, 0, 0), 0.011, 0.048, м_шарф, nside=4)

    # ── ноша: рюкзак одним блоком (лямки нарисованы на куртке), сумка через плечо ──
    for вещь in v.get("ноша", ()):
        что, цв = вещь.split(":")
        if что == "рюкзак":
            yb = спина + 0.07
            kx = px / 0.2
            L.труба([кольцо((0, yb - 0.01, z_тал - 0.045), 0.10 * kx, 0.05, 8, e=3.5),
                     кольцо((0, yb + 0.012, z_тал - 0.01), 0.155 * kx, 0.095, 8, e=3.5),
                     кольцо((0, yb + 0.016, z_гр + 0.04), 0.155 * kx, 0.10, 8, e=3.5),
                     кольцо((0, yb - 0.005, z_пл + 0.0), 0.135 * kx, 0.07, 8, e=3.5),
                     кольцо((0, yb - 0.02, z_пл + 0.035), 0.08 * kx, 0.04, 8, e=3.5)], M("ранец", цв), u0=СДВИГ_РУКАВА)
        elif что == "сумка" and not симметрично:
            м_с = M("кожа_изд", цв)
            xb = tx + th + 0.05
            L.труба([кольцо((xb, -0.01, z_таз - 0.14), 0.03, 0.115, 8, e=4.0), кольцо((xb, -0.01, z_таз - 0.12), 0.05, 0.14, 8, e=4.0),
                     кольцо((xb, -0.01, z_таз + 0.05), 0.05, 0.14, 8, e=4.0), кольцо((xb, -0.01, z_таз + 0.075), 0.03, 0.12, 8, e=4.0)],
                    м_с, u0=СДВИГ_РУКАВА)
            A = Vector((-px * 0.5, 0.005, z_пл + 0.062 + th * 0.9))
            B = Vector((xb - 0.01, 0.0, z_таз + 0.05))
            a = (A - B) / 2 * 1.02
            b = Vector((0, спина + 0.022, 0))
            L.лента(эллипс_путь((A + B) / 2, a, b, 14), a.cross(b), 0.006, 0.02, м_с, closed=True, nside=4)

    ob = L.объект(name, c)
    ob["тело"] = kind
    ob["треугольники"] = tris(ob)
    ob["треугольники_головы"] = len(УГЛЫ_ГОЛОВЫ[D]) * 2 * (len(КОЛЬЦА_ГОЛОВЫ[D]) - 1) * 2
    ob["z_головы"] = z_подб + hh * 0.48
    return ob


# ───────────────────────── варианты ─────────────────────────

ЦВЕТ.update({k: _hex(h) for k, h in {  # светлые тона команды
    "ком-белый": "f1eee8", "ком-тёплый": "f2e2c6", "ком-голубой": "d3e2f3", "ком-персик": "f3d6c6",
    "ком-сирень": "e1d8f0", "ком-мята": "d6ebe6", "ком-кожа": "ece6de", "ком-волосы": "9aa3b4",
}.items()})
ВСЕ_ЦВЕТА.update(ЦВЕТ)


def _в(тело, верх, низ, **kw):
    return dict(тело=тело, верх=верх, низ=низ, **kw)


CROWD = [
    _в("муж", ("пуховик", "тёмно-синий", 0.50), ("джинсы", "деним"), обувь=("коричневый", 0.17), шапка=("бини", "серый"),
       ноша=["рюкзак:чёрный"], лицо="м1", руки=("вязка", "графит")),
    _в("муж", ("куртка", "чёрный", 0.50), ("брюки", "графит"), шапка=("ушанка", "коричневый"), шарф=("бордо", False),
       лицо="м3", руки=("кожа_изд", "чёрный")),
    _в("муж", ("парка", "хаки", 0.40), ("джинсы", "чёрный"), обувь=("песочный", 0.17), шапка=("капюшон", "бежевый"),
       ноша=["сумка:коричневый"], лицо="м2"),
    _в("муж", ("пальто", "графит", 0.36), ("брюки", "чёрный"), волосы=("короткие", "седые"), шарф=("серый", False, True),
       лицо="м4", руки=("кожа_изд", "коричневый")),
    _в("муж", ("пуховик", "горчичный", 0.50), ("джинсы", "тёмно-синий"), шапка=("бини", "чёрный"), ноша=["рюкзак:серый"],
       лицо="м5"),
    _в("жен", ("пуховик", "бордо", 0.33), ("колготки", "чёрный"), обувь=("чёрный", 0.36), шапка=("помпон", "молочный"),
       волосы=("длинные", "каштан"), чёлка="длинная", шарф=("молочный", True), ноша=["сумка:чёрный"], лицо="ж1",
       руки=("вязка", "молочный")),
    _в("жен", ("пальто", "бежевый", 0.34), ("колготки", "графит"), обувь=("коричневый", 0.36), волосы=("до_плеч", "тёмные"),
       лицо="ж2", руки=("кожа_изд", "коричневый")),
    _в("жен", ("парка", "тёмно-зелёный", 0.40), ("джинсы", "деним"), обувь=("песочный", 0.2), шапка=("капюшон", "молочный"),
       ноша=["рюкзак:бежевый"], лицо="ж3"),
    _в("жен", ("куртка", "бирюзовый", 0.50), ("джинсы", "чёрный"), шапка=("бини", "светло-серый"),
       волосы=("длинные", "светлые"), чёлка=True, шарф=("светло-серый", True), лицо="п2", руки=("вязка", "светло-серый")),
    _в("жен", ("пуховик", "молочный", 0.42), ("джинсы", "синий"), обувь=("бежевый", 0.22), шапка=("помпон", "пыльно-розовый"),
       волосы=("длинные", "русые"), лицо="ж1", руки=("вязка", "пыльно-розовый")),
    _в("круп", ("пуховик", "чёрный", 0.46), ("брюки", "графит"), шапка=("бини", "тёмно-синий"), лицо="м3",
       в_руке="пакет", руки=("кожа_изд", "чёрный")),
    _в("круп", ("парка", "тёмно-синий", 0.42), ("джинсы", "чёрный"), шапка=("ушанка", "чёрный"), шарф=("серый", False),
       ноша=["сумка:чёрный"], лицо="м4", капюшон_сзади="бежевый"),
    _в("круп", ("пальто", "сливовый", 0.32), ("колготки", "чёрный"), обувь=("чёрный", 0.34), шапка=("бини", "бордо"),
       волосы=("каре", "рыжие"), шарф=("горчичный", True, True), лицо="ж4", в_руке="пакет", руки=("вязка", "бордо")),
    _в("подр", ("пуховик", "синий", 0.50), ("джинсы", "деним"), обувь=("чёрный", 0.16), подошва="белый",
       шапка=("помпон", "горчичный"), ноша=["рюкзак:бордо"], лицо="п1"),
    _в("подр", ("куртка", "хаки", 0.50), ("джинсы", "чёрный"), обувь=("графит", 0.16), подошва="белый",
       шапка=("капюшон", None), ноша=["рюкзак:чёрный"], лицо="п1"),
    _в("подр", ("пуховик", "пыльно-розовый", 0.44), ("джинсы", "светло-серый"), обувь=("молочный", 0.24),
       шапка=("помпон", "белый"), волосы=("длинные", "тёмные"), чёлка=True, ноша=["рюкзак:молочный"], лицо="п2",
       руки=("вязка", "белый")),
    _в("муж", ("куртка", "коричневый", 0.50), ("джинсы", "синий"), волосы=("ёжик", "тёмные"), шарф=("графит", True),
       капюшон_сзади=True, лицо="м2", в_руке="телефон"),
    _в("жен", ("пуховик", "графит", 0.31), ("колготки", "чёрный"), обувь=("чёрный", 0.36), шапка=("капюшон", "серый"),
       ноша=["сумка:бордо"], лицо="ж3", руки=("кожа_изд", "чёрный")),
]

# Герой: светлый пуховик среди тёмной толпы, высокая красная шапка с помпоном и красный рюкзак.
HERO = _в("герой", ("пуховик", "светло-серый", 0.50), ("джинсы", "чёрный"), обувь=("песочный", 0.18),
          шапка=("высокая_помпон", "красный"), волосы=("короткие", "каштан"), чёлка=True, ноша=["рюкзак:красный"],
          лицо="герой", детально=True, в_руке="телефон")

# Пассажиры крупного плана: подробная голова (больше колец и столбцов в сетке лица).
DETAILED = [
    _в("муж", ("пальто", "графит", 0.38), ("брюки", "чёрный"), шапка=("бини", "тёмно-синий"), шарф=("бордо", True),
       лицо="м3", детально=True),
    _в("жен", ("пуховик", "бежевый", 0.36), ("колготки", "чёрный"), обувь=("коричневый", 0.36),
       шапка=("помпон", "бордо", "молочный"), волосы=("длинные", "каштан"), чёлка="длинная", шарф=("молочный", True),
       лицо="ж1", детально=True),
    _в("круп", ("парка", "чёрный", 0.42), ("джинсы", "тёмно-синий"), шапка=("ушанка", "коричневый"),
       шарф=("горчичный", False), капюшон_сзади="бежевый", лицо="м4", детально=True),
]


def _ком(тело, цвет, верх="худи", **kw):
    return _в(тело, (верх, цвет, 0.50), ("брюки", цвет), обувь=(цвет, 0.12), подошва=цвет, кожа="ком-кожа",
              команда=kw.pop("свет", 0.45), **kw)


TEAM_SCALE = 1.4   # во сколько раз центральная фигура крупнее остальных (масштаб объекта/скелета в сцене)
TEAM = [           # первая — крупная в центре, дальше пятеро; лиц нет, различаются силуэтом и сложением
    _ком("ком_б", "ком-белый", волосы=("короткие", "ком-волосы"), капюшон_сзади=True, свет=0.55),
    _ком("ком", "ком-голубой", шапка=("капюшон", None)),
    _ком("жен", "ком-персик", волосы=("пучок", "ком-волосы")),
    _ком("подр", "ком-тёплый", шапка=("кепка", "ком-тёплый"), ноша=["рюкзак:ком-тёплый"]),
    _ком("круп", "ком-сирень", верх="пуховик", волосы=("ёжик", "ком-волосы")),
    _ком("ком", "ком-мята", волосы=("хвост", "ком-волосы")),
]

# Что загружается в Mixamo: имя файла → вариант. Остальные варианты получают веса через skin_like()
# с базы своего тела (БАЗА_ТЕЛА); у команды тела разные, поэтому базы — те же, что у толпы.
MIXAMO = {
    "hero": HERO, "detailed_m": DETAILED[0], "detailed_f": DETAILED[1], "detailed_xl": DETAILED[2],
    "crowd_m": CROWD[0], "crowd_f": CROWD[9], "crowd_xl": CROWD[10], "crowd_teen": CROWD[13],
    "team_big": TEAM[0], "team_small": TEAM[5],
}
БАЗА_ТЕЛА = {"муж": "crowd_m", "жен": "crowd_f", "круп": "crowd_xl", "подр": "crowd_teen", "герой": "hero",
             "ком": "team_small", "ком_б": "team_big"}   # чей скелет подходит телу


def person(variant, name, c=None, симметрично=False):
    return make(variant["тело"], variant, name, c, симметрично)


def props(variant, name, c=None):
    """Вещи в руке — отдельные объекты (крепятся к кости кисти в сцене). Начало координат — точка хвата."""
    что = variant.get("в_руке")
    if not что:
        return []
    L = Лепка()
    if что == "пакет":
        м = мат("пакет", "белый")
        L.труба([кольцо((0, 0, -0.50), 0.13, 0.035, 8, e=3.0), кольцо((0, 0, -0.46), 0.17, 0.07, 8, e=3.0),
                 кольцо((0, 0, -0.28), 0.16, 0.075, 8, e=2.6), кольцо((0, 0, -0.17), 0.13, 0.03, 8, e=2.6)], м)
        for s in (-1, 1):
            L.лента([(-0.07, s * 0.012, -0.18), (-0.045, s * 0.008, -0.05), (0, s * 0.004, 0.0), (0.045, s * 0.008, -0.05),
                     (0.07, s * 0.012, -0.18)], (0, 1, 0), 0.004, 0.012, м, nside=4)
    else:   # телефон: экран смотрит в −Y
        L.труба([кольцо((0, 0, -0.075), 0.036, 0.0045, 4, e=12.0), кольцо((0, 0, 0.075), 0.036, 0.0045, 4, e=12.0)],
                мат("пластик", "чёрный"))
        L.труба([кольцо((0, -0.0045, -0.068), 0.032, 0.0006, 4, e=12.0), кольцо((0, -0.0045, 0.068), 0.032, 0.0006, 4, e=12.0)],
                мат("экран", "ком-голубой"))
    ob = L.объект(f"{name}.{что}", c)
    ob["кость"] = "RightHand"
    return [ob]


# ───────────────────────── служебное для сцен и Mixamo ─────────────────────────

def join(objs, name):
    """Слить несколько мешей в один объект: слоты материалов объединяются по материалам, UV сохраняются."""
    objs = [o for o in objs if o and o.type == "MESH"]
    for o in objs:
        o.data.transform(o.matrix_world)
        o.matrix_world.identity()
    with bpy.context.temp_override(active_object=objs[0], object=objs[0], selected_objects=objs,
                                   selected_editable_objects=objs):
        bpy.ops.object.join()
    objs[0].name = objs[0].data.name = name
    objs[0]["треугольники"] = tris(objs[0])
    return objs[0]


def skin_like(obj, rigged, armature):
    """Привязать вариант к скелету Mixamo: веса переносятся с загруженной базы того же тела (rigged)."""
    for vg in rigged.vertex_groups:
        if vg.name not in obj.vertex_groups:
            obj.vertex_groups.new(name=vg.name)
    m = obj.modifiers.new("перенос весов", "DATA_TRANSFER")
    m.object = rigged
    m.use_vert_data = True
    m.data_types_verts = {"VGROUP_WEIGHTS"}
    m.vert_mapping = "POLYINTERP_NEAREST"
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.modifier_apply(modifier=m.name)
    a = obj.modifiers.new("скелет", "ARMATURE")
    a.object = armature
    obj.parent = armature
    return obj


def rematerial(obj):
    """После Mixamo: вернуть материалы по именам слотов («пуховик.бордо.001» → «пуховик.бордо»).
    Материал берётся готовый или строится заново; все варианты из CROWD, DETAILED, HERO, TEAM известны модулю."""
    for v in [*CROWD, *DETAILED, HERO, *TEAM]:
        _имена_материалов(v)
    for slot in obj.material_slots:
        m = slot.material
        if not m or m.get("people"):
            continue
        base = m.name
        while base not in МАТ and "." in base and (base.rsplit(".", 1)[1].isdigit() or base.endswith(".fbx")):
            base = base.rsplit(".", 1)[0]
        if base in МАТ:
            slot.material = МАТ[base]()


def _имена_материалов(v):
    """Зарегистрировать материалы варианта (пробная сборка во временный объект)."""
    if v.get("_рег"):
        return
    ob = person(v, "_рег")
    bpy.data.objects.remove(ob, do_unlink=True)
    v["_рег"] = True


def асимметрия(ob, eps=0.002):
    """Доля вершин без зеркальной пары по X (0 — меш симметричен)."""
    pts = {(round(v.co.x / eps), round(v.co.y / eps), round(v.co.z / eps)) for v in ob.data.vertices}
    bad = sum(1 for (x, y, z) in pts if not any((-x + d, y, z) in pts for d in (-1, 0, 1)))
    return bad / max(1, len(pts))


def export_for_mixamo(log=print):
    """Каждая база — один меш без скелета в mixamo/upload/<имя>.fbx (T-поза, метры, масштаб 1, симметрично)."""
    import addon_utils
    addon_utils.enable("io_scene_fbx")
    UPLOAD.mkdir(parents=True, exist_ok=True)
    c = kit.coll("_mixamo")
    out = {}
    for fname, variant in MIXAMO.items():
        ob = person(variant, fname, c, симметрично=True)
        for o in bpy.context.scene.objects:
            o.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        path = UPLOAD / f"{fname}.fbx"
        bpy.ops.export_scene.fbx(
            filepath=str(path), use_selection=True, object_types={"MESH"}, apply_unit_scale=True,
            apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", mesh_smooth_type="EDGE",
            use_mesh_modifiers=True, bake_anim=False, add_leaf_bones=False, path_mode="COPY", embed_textures=True)
        d = ob.dimensions
        out[fname] = (tris(ob), асимметрия(ob))
        log(f"FBX {fname}: {tris(ob)} тр., {d.x:.2f}×{d.y:.2f}×{d.z:.2f} м, асимметрия {асимметрия(ob):.3f}, "
            f"слоты: {[s.name for s in ob.material_slots]}")
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.collections.remove(c)
    return out


# ───────────────────────── контрольная сцена ─────────────────────────

def _свет(name, kind, loc, target, energy, color=(1, 1, 1), size=4.0):
    l = bpy.data.lights.new(name, kind)
    l.energy, l.color = energy, color
    if kind == "AREA":
        l.size = size
    o = bpy.data.objects.new(name, l)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    kit.aim(o, target)
    return o


def _склейка(paths, cols, out):
    """Собрать одинаковые кадры в один лист (cols в ряд)."""
    tiles = []
    for p in paths:
        im = bpy.data.images.load(str(p))
        w, h = im.size
        a = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(a)
        tiles.append(a.reshape(h, w, 4))
        bpy.data.images.remove(im)
    rows = [np.concatenate(tiles[i:i + cols], axis=1) for i in range(0, len(tiles), cols)]
    arr = np.concatenate(rows[::-1], axis=0)
    im = bpy.data.images.new("_лист", arr.shape[1], arr.shape[0], alpha=False)
    im.pixels.foreach_set(arr.ravel())
    im.filepath_raw = str(out)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


def build(sheet=True, closeup=True, team=True, faces=True, profile=True, save=True, export=True, extra=None, log=print):
    """Собрать people.blend, контрольные кадры и FBX. extra — папка для дополнительных пробных кадров."""
    sc = kit.setup()
    try:
        sc.eevee.taa_render_samples = 48
    except AttributeError:
        pass
    sc.world.use_nodes = True
    bg = kit.first(sc.world.node_tree, "ShaderNodeBackground")
    bg.inputs[0].default_value = (0.035, 0.040, 0.055, 1.0)
    bg.inputs[1].default_value = 1.0
    пол = мат("подошва", "графит")
    ШАГ_Х, ШАГ_Z = 1.9, 3.05
    ряды = [
        [(f"толпа_{i + 1:02d}", v) for i, v in enumerate(CROWD[:9])],
        [(f"толпа_{i + 10:02d}", v) for i, v in enumerate(CROWD[9:])],
        [("герой", HERO)] + [(f"пассажир_{i + 1}", v) for i, v in enumerate(DETAILED)]
        + [(f"команда_{i}", v) for i, v in enumerate(TEAM)],
    ]
    все = {}
    for r, ряд in enumerate(ряды):
        c = kit.coll(("Толпа", "Толпа", "Герой, пассажиры, команда")[r], clear=False)
        z = (2 - r) * ШАГ_Z
        x = -sum(ШАГ_Х * (TEAM_SCALE if v is TEAM[0] else 1) for _, v in ряд) / 2
        for name, v in ряд:
            k = TEAM_SCALE if v is TEAM[0] else 1.0
            x += ШАГ_Х * k / 2
            ob = person(v, name, c)
            ob.location = (x, 0, z)
            ob.scale = (k, k, k)
            for p in props(v, name, c):
                t = ТЕЛА[v["тело"]]
                p.location = (x - (t["плечо"] + 0.285 * t["H"] + 0.08), -0.02, z + t["H"] * 0.80 - 0.05)
                if "телефон" in p.name:
                    p.location.z += 0.09
            все[name] = ob
            log(f"{name}: тело {v['тело']}, {ob['треугольники']} тр. (голова {ob['треугольники_головы']}), слотов {len(ob.material_slots)}")
            x += ШАГ_Х * k / 2
        L = Лепка()
        L.труба([кольцо((0, 0.3, z - 0.06), 11.5, 1.6, 4, e=30.0), кольцо((0, 0.3, z), 11.5, 1.6, 4, e=30.0)], пол)
        L.объект(f"полка_{r}", kit.coll("Студия", clear=False))
    # нейтральный студийный свет + тёплый вечерний контровой
    _свет("ключевой", "SUN", (-6, -10, 12), (0, 0, 4), 2.6, (1.0, 0.98, 0.96)).data.angle = 0.25
    _свет("заполняющий", "SUN", (8, -9, 3), (0, 0, 4), 0.9, (0.80, 0.88, 1.0)).data.angle = 0.6
    _свет("контровой", "SUN", (7, 9, 9), (0, 0, 4), 5.0, (1.0, 0.55, 0.22)).data.angle = 0.1
    _свет("контровой_2", "SUN", (-9, 8, 5), (0, 0, 4), 2.0, (1.0, 0.62, 0.30)).data.angle = 0.1
    студия = kit.coll("Студия", clear=False)

    def кадр(path, cam, pct=100, size=None):
        sc.camera = cam
        sc.render.resolution_x, sc.render.resolution_y = size or (kit.T.W, kit.T.H)
        sc.render.resolution_percentage = pct
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        sc.render.resolution_x, sc.render.resolution_y = kit.T.W, kit.T.H
        sc.render.resolution_percentage = 100

    def орто(name, cx, cz, scale):
        cam = kit.camera(name, (cx, -30, cz), (cx, 0, cz), c=студия)
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = scale
        return cam

    def портрет(name, path, size, сбоку=0.42, даль=0.95, lens=70, выше=0.05):
        o = все[name]
        k = o.scale.x
        x, z = o.location.x, o.location.z + o["z_головы"] * k
        cam = kit.camera(f"кам_{name}_{Path(path).stem}", (x - сбоку, -даль, z + выше), (x, 0.0, z - 0.02), lens=lens, c=студия)
        прочие = [q for q in sc.objects if q.type == "MESH" and q is not o and not q.hide_render]
        for q in прочие:
            q.hide_render = True
        кадр(path, cam, 100, size)
        for q in прочие:
            q.hide_render = False

    tmp = Path(extra) if extra else (kit.OUT / "check" / "_tmp_people")
    if sheet:
        кадр(CHECK / "sheet.png", орто("кам_лист", 0, 4.3, 20.3), 150)
    if closeup:   # крупно, 3/4: герой и пассажир
        портрет("герой", tmp / "к_герой.png", (960, 1080), lens=62)
        портрет("пассажир_3", tmp / "к_пассажир.png", (960, 1080), lens=62)
        _склейка([tmp / "к_герой.png", tmp / "к_пассажир.png"], 2, CHECK / "closeup.png")
    if faces:     # шесть разных лиц толпы
        имена = ("толпа_04", "толпа_02", "толпа_07", "толпа_06", "толпа_14", "толпа_17")
        for n in имена:
            портрет(n, tmp / f"л_{n}.png", (640, 540), сбоку=0.30, даль=0.80, lens=75)
        _склейка([tmp / f"л_{n}.png" for n in имена], 3, CHECK / "faces.png")
    if profile:   # бока, затылок, уши, шея: профиль и 3/4 сзади
        имена = ("толпа_07", "толпа_04", "толпа_17", "герой")
        for n in имена:
            портрет(n, tmp / f"п_{n}.png", (480, 540), сбоку=1.05, даль=0.0, lens=75, выше=0.0)
        for n in имена:
            портрет(n, tmp / f"з_{n}.png", (480, 540), сбоку=0.62, даль=-0.85, lens=75, выше=0.10)
        _склейка([tmp / f"п_{n}.png" for n in имена] + [tmp / f"з_{n}.png" for n in имена], 4, CHECK / "profile.png")
    if extra:
        for r in range(3):
            for i, cx in enumerate((-6.0, 0.0, 6.0)):
                кадр(Path(extra) / f"ряд{r}_{i}.png", орто(f"кам_ряд{r}_{i}", cx, (2 - r) * ШАГ_Z + 1.15, 6.6), 100)
        for e in (1, 2):
            set_expression(все["герой"], e)
            портрет("герой", Path(extra) / f"герой_мимика{e}.png", (640, 540), сбоку=0.0, даль=0.9)
        set_expression(все["герой"], 0)
    if not extra and tmp.exists():
        for f in tmp.glob("*.png"):
            f.unlink()
        tmp.rmdir()
    if team:
        # команда как в небе: крупная фигура в центре, пятеро вокруг, вид снизу вверх
        c = kit.coll("Команда в небе")
        Z0 = 60.0
        места = [(0, 0, 0), (-5.3, 0.2, -0.2), (-3.0, 0.9, 1.0), (3.0, 0.9, 1.0), (5.3, 0.2, -0.2), (0, 0.6, 3.75)]
        for i, (v, (dx, dy, dz)) in enumerate(zip(TEAM, места)):
            ob = все[f"команда_{i}"].copy()
            c.objects.link(ob)
            ob.location = (dx, dy, Z0 + dz)
        _свет("небо_снизу", "AREA", (-5, -8, Z0 - 3), (0, 0, Z0 + 1.5), 1500, (0.75, 0.85, 1.0), 8.0)
        кадр(CHECK / "team.png", kit.camera("кам_команда", (0, -13.5, Z0 - 3.6), (0, 0.3, Z0 + 2.2), lens=42, c=c))
    if save:
        kit.OUT.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(kit.OUT / "people.blend"))
    if export:
        export_for_mixamo(log)
    return все


if __name__ == "__main__":
    build()
