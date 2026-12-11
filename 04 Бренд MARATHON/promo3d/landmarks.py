"""Дальний план на запад: Стрелка, стадион «Нижний Новгород», Александро-Невский собор.

С остановки вдоль набережной на запад (−X) за Окой видна Стрелка: справа от дороги собор
(≈1,5 км) и за ним стадион (≈2,2 км) — как на скриншоте out/ref_loc/user_strelka_view.webp.

    import landmarks
    coll = landmarks.build(parent_coll)          # всё в коллекции «Стрелка» внутри parent_coll
    landmarks.build(parent_coll, glow=1.4)       # подсветка ярче (после «запуска», S8–S10)
    landmarks.set_glow(1.0)                      # поменять яркость подсветки уже собранного
    landmarks.to_local(lat, lon) -> (x, y)       # широта/долгота → оси локации (как osm_prep.py)
    landmarks.PLACES                             # где что стоит: {"stadium": (x, y, z), ...}

location.build() сам вызывает landmarks.build(root) в конце (коллекция «Стрелка» внутри «Локации»).
Пеленги с остановки: собор 27,5° правее −X (1,48 км), стадион 32° (2,15 км), мыс 36° (1,14 км).

Опции build (всё по умолчанию True):
    stadium, cathedral — сами достопримечательности;
    strelka   — низкая земля Стрелки и дальний берег Оки (Канавино) с огнями;
    bridge    — Канавинский мост с фонарями;
    cranes    — портовые краны на мысу Стрелки;
    glow      — множитель всей подсветки (1.0 — вечер до «запуска»).

Координаты — настоящие (Википедия, OSM), пересчёт тот же, что в osm_prep.py:
    e = (lon − lon0)·kx, n = (lat − lat0)·ky, x = e·cos r + n·sin r, y = −e·sin r + n·cos r
с origin, kx, ky, rot_deg из data/site.json. Масштаб реальный: собор 87 м до креста,
стадион 45 м высотой и около 300 м в поперечнике. Камеры с clip_end 3000 м видят всё:
самая дальняя точка (дома Канавина) не дальше 2,9 км от остановки.

Дымка location.set_fog работает только до sc.eevee.volumetric_end (250–500 м), поэтому
дальний план не тонет в ней целиком: виден как силуэт и подсветка сквозь пелену. Яркость
подсветки подобрана под set_fog 0.003–0.0045.
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import kit  # noqa: E402

SITE = json.loads((kit.DATA / "site.json").read_text(encoding="utf-8"))
try:
    from location import WATER_Z   # уровень Волги в локации
except Exception:                  # noqa: BLE001 — модуль можно собирать и без локации
    WATER_Z = -11.0
LAND_Z = WATER_Z + 5.0     # Стрелка низкая: метров пять над водой
EMIT = {}                  # материал → (узел BSDF, базовая сила свечения) для set_glow


def to_local(lat, lon):
    """Широта/долгота → (x, y) в метрах в осях локации (как osm_prep.to_local)."""
    o = SITE["origin"]
    r = math.radians(SITE["rot_deg"])
    e = (lon - o["lon"]) * SITE["kx"]
    n = (lat - o["lat"]) * SITE["ky"]
    return e * math.cos(r) + n * math.sin(r), -e * math.sin(r) + n * math.cos(r)


# реальные точки (Википедия: стадион 56°20′11″ 43°57′40″, собор 56.3336 43.97118; OSM: мост, парк Стрелка)
LL = {
    "stadium": (56.33639, 43.96111),
    "cathedral": (56.3336, 43.97118),
    "bridge_s": (56.3254, 43.9780),        # Канавинский мост, правый берег
    "bridge_n": (56.3299, 43.9681),        # он же, Стрелка
}
# контур суши за Окой: мыс Стрелки и Канавино (против часовой, грубо по карте)
LAND_LL = [
    (56.3368, 43.9762), (56.3348, 43.9777), (56.3322, 43.9740), (56.3299, 43.9684),
    (56.3262, 43.9592), (56.3215, 43.9482), (56.3150, 43.9330), (56.3290, 43.9180),
    (56.3420, 43.9330), (56.3398, 43.9560), (56.3391, 43.9660), (56.3381, 43.9730),
]
EAST = -math.radians(SITE["rot_deg"])      # направление на восток в осях локации (алтарь собора)

PLACES = {k: (*to_local(*v), LAND_Z) for k, v in LL.items()}


# ---------------------------------------------------------------- сетка
class Geo:
    """Вершины, грани и номер материала каждой грани; UV в метрах (кубическая проекция)."""

    def __init__(self):
        self.v, self.f, self.m = [], [], []

    def face(self, pts, mat=0):
        n = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(n, n + len(pts))))
        self.m.append(mat)

    def box(self, x0, x1, y0, y1, z0, z1, mat=0):
        p = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        for a, b, c, d in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.face((p[a], p[b], p[c], p[d]), mat)

    def prism(self, poly, z0, z1, mat=0, top=True, bottom=False, top_mat=None):
        if poly[0] == poly[-1]:
            poly = poly[:-1]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
        if area < 0:
            poly = list(reversed(poly))
        k = len(poly)
        for i in range(k):
            (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % k]
            self.face(((xa, ya, z0), (xb, yb, z0), (xb, yb, z1), (xa, ya, z1)), mat)
        if top:
            self.face([(x, y, z1) for x, y in poly], mat if top_mat is None else top_mat)
        if bottom:
            self.face([(x, y, z0) for x, y in reversed(poly)], mat)

    def lathe(self, prof, n, cx=0.0, cy=0.0, a=1.0, b=1.0, rot=0.0, mats=None, phase=None, cap_top=False):
        """Тело вращения: prof — [(r, z)] снизу вверх; a, b — полуоси эллипса (r — их доля).
        mats — номер материала на каждый отрезок профиля (или один на всё)."""
        phase = math.pi / n if phase is None else phase
        cr, sr = math.cos(rot), math.sin(rot)
        rings = []
        for r, z in prof:
            ring = []
            for i in range(n):
                t = phase + 2 * math.pi * i / n
                x, y = a * r * math.cos(t), b * r * math.sin(t)
                ring.append((cx + x * cr - y * sr, cy + x * sr + y * cr, z))
            rings.append(ring)
        for j in range(len(prof) - 1):
            mat = mats[j] if isinstance(mats, (list, tuple)) else (mats or 0)
            r0, r1 = rings[j], rings[j + 1]
            for i in range(n):
                k = (i + 1) % n
                if prof[j + 1][0] == 0:
                    self.face((r0[i], r0[k], r1[i]), mat)
                elif prof[j][0] == 0:
                    self.face((r0[i], r1[k], r1[i]), mat)
                else:
                    self.face((r0[i], r0[k], r1[k], r1[i]), mat)
        if cap_top and prof[-1][0] > 0:
            mat = mats[-1] if isinstance(mats, (list, tuple)) else (mats or 0)
            self.face(rings[-1], mat)

    def obj(self, name, mats, coll, loc=(0, 0, 0), rot_z=0.0):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        uv = me.uv_layers.new(name="UV")
        for poly, mi in zip(me.polygons, self.m):
            poly.material_index = mi
            nx, ny, nz = (abs(c) for c in poly.normal)
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = (co.x, co.y) if nz >= 0.7 else ((co.y, co.z) if nx > ny else (co.x, co.z))
        for m in mats:
            me.materials.append(m)
        o = bpy.data.objects.new(name, me)
        coll.objects.link(o)
        o.location = loc
        o.rotation_euler = (0.0, 0.0, rot_z)
        return o


# ---------------------------------------------------------------- материалы
def _n(nt, kind, **inp):
    nd = nt.nodes.new(kind)
    for k, v in inp.items():
        nd.inputs[k].default_value = v
    return nd


def _math(nt, op, a, b=None, clamp=False):
    nd = nt.nodes.new("ShaderNodeMath")
    nd.operation, nd.use_clamp = op, clamp
    for i, s in enumerate((a, b)):
        if s is None:
            continue
        if isinstance(s, (int, float)):
            nd.inputs[i].default_value = s
        else:
            nt.links.new(s, nd.inputs[i])
    return nd.outputs[0]


def _mix(nt, fac, c1, c2):
    nd = nt.nodes.new("ShaderNodeMixRGB")
    for sock, val in ((nd.inputs["Fac"], fac), (nd.inputs["Color1"], c1), (nd.inputs["Color2"], c2)):
        if isinstance(val, (int, float)):
            sock.default_value = val
        elif isinstance(val, tuple):
            sock.default_value = tuple(val) + (1.0,) * (4 - len(val))
        else:
            nt.links.new(val, sock)
    return nd.outputs["Color"]


def _bsdf(m):
    return kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")


def mat(name, color, rough=0.8, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.get(name)
    if m is not None:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = _bsdf(m)
    b.inputs["Base Color"].default_value = tuple(color) + (1.0,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = tuple(emit) + (1.0,)
        b.inputs["Emission Strength"].default_value = strength
        EMIT[m.name] = strength
    return m


def _graded(m, strength, z0, z1, top=0.35):
    """Свечение подсветки снизу: у земли strength, к высоте z1 — strength·top (по Z объекта)."""
    nt = m.node_tree
    b = _bsdf(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    k = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", sep.outputs["Z"], z0), 1.0 / (z1 - z0))
    k = _math(nt, "MINIMUM", _math(nt, "MAXIMUM", k, 0.0), 1.0)
    s = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", k, 1.0 - top)), strength)
    gain = nt.nodes.new("ShaderNodeValue")
    gain.label = "glow"
    gain.outputs[0].default_value = 1.0
    nt.links.new(_math(nt, "MULTIPLY", s, gain.outputs[0]), b.inputs["Emission Strength"])
    EMIT.pop(m.name, None)
    return m


def _windows(m, bay, level, wx, z0, z1, lit=0.25, lit_strength=3.0, glass=(0.015, 0.016, 0.02)):
    """Окна по UV в метрах: тёмные проёмы, часть светится тёплым."""
    nt = m.node_tree
    b = _bsdf(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    a = _math(nt, "DIVIDE", sep.outputs["X"], bay)
    bz = _math(nt, "DIVIDE", sep.outputs["Y"], level)
    fa = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "FRACT", a), 0.5))
    fb = _math(nt, "FRACT", bz)
    win = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", fa, wx),
                _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", fb, z0), _math(nt, "LESS_THAN", fb, z1)))
    cell = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(_math(nt, "FLOOR", a), cell.inputs[0])
    nt.links.new(_math(nt, "FLOOR", bz), cell.inputs[1])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    nt.links.new(cell.outputs[0], wn.inputs["Vector"])
    on = _math(nt, "MULTIPLY", win, _math(nt, "LESS_THAN", wn.outputs["Value"], lit))
    base = b.inputs["Base Color"].default_value[:]
    nt.links.new(_mix(nt, win, tuple(base[:3]), glass), b.inputs["Base Color"])
    em = b.inputs["Emission Color"].default_value[:]
    nt.links.new(_mix(nt, on, tuple(em[:3]), (1.0, 0.62, 0.3)), b.inputs["Emission Color"])
    src = b.inputs["Emission Strength"]
    wall = src.links[0].from_socket if src.links else src.default_value
    strength = _math(nt, "ADD", _math(nt, "MULTIPLY", wall, _math(nt, "SUBTRACT", 1.0, win)),
                     _math(nt, "MULTIPLY", on, lit_strength))
    nt.links.new(strength, src)
    return m


def set_glow(k):
    """Множитель всей подсветки дальнего плана (1.0 — как в build)."""
    for m in bpy.data.materials:
        if not m.get("landmarks"):
            continue
        for nd in m.node_tree.nodes:
            if nd.bl_idname == "ShaderNodeValue" and nd.label == "glow":
                nd.outputs[0].default_value = k
        b = _bsdf(m)
        if m.name in EMIT and b and not b.inputs["Emission Strength"].links:
            b.inputs["Emission Strength"].default_value = EMIT[m.name] * k


def _tag(*ms):
    for m in ms:
        m["landmarks"] = True
    return ms


# ---------------------------------------------------------------- стадион
def build_stadium(c, glow):
    """Овальная чаша 296×262 м, высота 45 м. Фасад — частые белые колонны на фоне светлого
    стекла, вечером подсвечен холодным белым; над ним свес кровли и венец прожекторов."""
    px, py, _ = PLACES["stadium"]
    x, y = 0.0, 0.0                              # сетка в осях стадиона (полосы колонн — по углу от центра)
    a, b = 148.0, 131.0
    rot = 0.55                                   # длинная ось вдоль берега Волги
    z0 = LAND_Z
    N = 96
    col = 1.6 * glow
    m_fac = mat("Стадион фасад", (0.72, 0.74, 0.78), rough=0.4, emit=(0.80, 0.88, 1.0), strength=col)
    # колонны: полосы по углу вокруг центра (Object), низ и верх ярче
    nt = m_fac.node_tree
    bs = _bsdf(m_fac)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    ang = _math(nt, "ARCTAN2", sep.outputs["Y"], sep.outputs["X"])
    stripe = _math(nt, "LESS_THAN", _math(nt, "FRACT", _math(nt, "MULTIPLY", ang, 150 / (2 * math.pi))), 0.38)
    gain = nt.nodes.new("ShaderNodeValue")
    gain.label = "glow"
    gain.outputs[0].default_value = 1.0
    hz = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", sep.outputs["Z"], z0 + 5), 1 / 36.0, clamp=True)
    band = _math(nt, "ADD", 0.75, _math(nt, "MULTIPLY", _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", hz, 0.5)), 0.9))
    s = _math(nt, "MULTIPLY", _math(nt, "ADD", _math(nt, "MULTIPLY", stripe, 2.6), 1.0), band)
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", s, col), gain.outputs[0]), bs.inputs["Emission Strength"])
    nt.links.new(_mix(nt, stripe, (0.55, 0.72, 1.0), (1.0, 0.98, 0.95)), bs.inputs["Emission Color"])
    EMIT.pop(m_fac.name, None)

    m_base = _graded(mat("Стадион стилобат", (0.35, 0.36, 0.38), emit=(1.0, 0.86, 0.7)), 0.9 * glow, z0, z0 + 6)
    m_roof = mat("Стадион кровля", (0.46, 0.48, 0.52), rough=0.85)
    m_edge = mat("Стадион кромка", (0.8, 0.8, 0.82), rough=0.5, emit=(0.9, 0.94, 1.0), strength=2.2 * glow)
    m_bowl = mat("Стадион трибуны", (0.05, 0.06, 0.08), rough=0.8, emit=(0.6, 0.7, 0.9), strength=0.25 * glow)
    m_field = mat("Стадион поле", (0.7, 0.72, 0.76), rough=0.95, emit=(0.8, 0.86, 1.0), strength=0.6 * glow)
    m_lamp = mat("Стадион прожекторы", (1, 1, 1), emit=(0.92, 0.95, 1.0), strength=40.0 * glow)
    mats = _tag(m_fac, m_base, m_roof, m_edge, m_bowl, m_field, m_lamp)
    FAC, BASE, ROOF, EDGE, BOWL, FIELD, LAMP = range(7)
    g = Geo()
    # стилобат с откосом, фасад, свес, кровля-кольцо внутрь, чаша трибун, поле
    g.lathe([(1.10, z0 - 2.0), (1.10, z0 + 4.0), (1.04, z0 + 5.5)], N, x, y, a, b, rot, BASE)
    g.lathe([(1.0, z0 + 5.0), (1.0, z0 + 37.0), (1.035, z0 + 41.0)], N, x, y, a, b, rot, FAC)
    g.lathe([(1.035, z0 + 41.0), (1.045, z0 + 42.6), (1.045, z0 + 45.0)], N, x, y, a, b, rot, EDGE)
    g.lathe([(1.045, z0 + 45.0), (0.86, z0 + 44.2), (0.66, z0 + 42.0), (0.64, z0 + 40.6)], N, x, y, a, b, rot, ROOF)
    g.lathe([(0.64, z0 + 40.6), (0.62, z0 + 34.0), (0.46, z0 + 4.0), (0.43, z0 + 1.5)], N, x, y, a, b, rot, BOWL)
    field = [(x + 0.43 * a * math.cos(t) * math.cos(rot) - 0.43 * b * math.sin(t) * math.sin(rot),
              y + 0.43 * a * math.cos(t) * math.sin(rot) + 0.43 * b * math.sin(t) * math.cos(rot))
             for t in (2 * math.pi * i / N for i in range(N))]
    g.face([(px, py, z0 + 1.5) for px, py in field], FIELD)
    # венец прожекторов под внутренней кромкой кровли
    for i in range(28):
        t = 2 * math.pi * i / 28
        ex, ey = 0.655 * a * math.cos(t), 0.655 * b * math.sin(t)
        qx, qy = x + ex * math.cos(rot) - ey * math.sin(rot), y + ex * math.sin(rot) + ey * math.cos(rot)
        g.box(qx - 1.6, qx + 1.6, qy - 1.6, qy + 1.6, z0 + 39.6, z0 + 40.6, LAMP)
    o = g.obj("Стадион «Нижний Новгород»", mats, c, loc=(px, py, 0.0))
    o.visible_shadow = False
    return o


# ---------------------------------------------------------------- собор
def build_cathedral(c, glow):
    """Александро-Невский собор: белый четверик с кокошниками, центральный восьмигранный шатёр
    на высоком барабане (крест на 87 м), четыре угловых шатра, апсида на восток. Шатры тёмные,
    главки золотые, стены в тёплой подсветке."""
    x, y, _ = PLACES["cathedral"]
    z = LAND_Z
    m_wall = _windows(_graded(mat("Собор стены", (0.82, 0.8, 0.76), rough=0.7, emit=(1.0, 0.86, 0.66)),
                              5.5 * glow, z, z + 45.0, top=0.45),
                      bay=4.2, level=12.0, wx=0.13, z0=0.25, z1=0.72, lit=0.4, lit_strength=4.0 * glow)
    m_tent = _graded(mat("Собор шатры", (0.025, 0.026, 0.03), rough=0.75, emit=(0.75, 0.72, 0.7)),
                     0.28 * glow, z + 22.0, z + 80.0, top=0.12)
    m_gold = mat("Собор главки", (1.0, 0.55, 0.14), rough=0.3, metal=1.0, emit=(1.0, 0.42, 0.06), strength=1.6 * glow)
    m_roof = mat("Собор кровля", (0.06, 0.065, 0.075), rough=0.6)
    m_cross = mat("Собор кресты", (1.0, 0.55, 0.14), rough=0.3, metal=1.0, emit=(1.0, 0.45, 0.08), strength=3.0 * glow)
    mats = _tag(m_wall, m_tent, m_gold, m_roof, m_cross)
    WALL, TENT, GOLD, ROOF, CROSS = range(5)
    g = Geo()
    S = 17.0                                    # полуширина четверика
    g.box(-S - 4, S + 4, -S - 4, S + 4, z - 3.0, z + 1.2, WALL)                       # цоколь
    g.box(-S, S, -S, S, z + 1.2, z + 21.0, WALL)                                       # четверик
    for sx in (-1, 1):                                                                 # притворы по осям
        g.box(sx * S if sx > 0 else -S - 6, S + 6 if sx > 0 else -S, -7, 7, z + 1.2, z + 15.0, WALL)
        g.box(-7, 7, sx * S if sx > 0 else -S - 6, S + 6 if sx > 0 else -S, z + 1.2, z + 15.0, WALL)
    # апсида на восток (по +X объекта; объект повёрнут алтарём на восток)
    g.lathe([(9.0, z + 1.2), (9.0, z + 15.0)], 10, S + 6.0, 0.0, mats=WALL, cap_top=False)
    g.lathe([(9.3, z + 15.0), (0.0, z + 19.0)], 10, S + 6.0, 0.0, mats=ROOF)
    # кокошники по верху четверика: островерхие щипцы, по три на сторону
    for side in range(4):
        ang = side * math.pi / 2
        ca, sa = math.cos(ang), math.sin(ang)
        for k in (-1, 0, 1):
            u0, u1 = k * 11.3 - 5.4, k * 11.3 + 5.4
            pts = [(u0, z + 21.0), (u1, z + 21.0), ((u0 + u1) / 2, z + 26.5)]
            for d0, d1 in ((S + 0.4, S - 0.6),):
                quad = []
                for u, zz in pts:
                    quad.append((ca * d0 - sa * u, sa * d0 + ca * u, zz))
                back = [(ca * d1 - sa * u, sa * d1 + ca * u, zz) for u, zz in pts]
                g.face(quad, WALL)
                g.face(list(reversed(back)), WALL)
                for i in range(3):
                    j = (i + 1) % 3
                    g.face((quad[i], back[i], back[j], quad[j]), WALL if i < 1 else ROOF)
    g.box(-S + 0.4, S - 0.4, -S + 0.4, S - 0.4, z + 21.0, z + 24.5, ROOF)              # кровля четверика
    # центральный барабан, шатёр, шейка, луковица, крест
    g.lathe([(10.4, z + 24.0), (10.4, z + 26.0), (9.6, z + 26.0), (9.6, z + 41.0), (10.4, z + 42.0)], 8, mats=[WALL, WALL, WALL, WALL])
    g.lathe([(10.4, z + 42.0), (10.4, z + 43.2), (1.0, z + 75.5)], 8, mats=[ROOF, TENT])
    g.lathe([(1.25, z + 75.0), (1.25, z + 78.0), (1.9, z + 78.6), (2.4, z + 80.2), (1.9, z + 82.0), (0.9, z + 83.4), (0.0, z + 84.6)],
            12, mats=[WALL, GOLD, GOLD, GOLD, GOLD, GOLD])
    g.box(-0.16, 0.16, -0.16, 0.16, z + 84.4, z + 87.0, CROSS)
    g.box(-0.16, 0.16, -1.05, 1.05, z + 85.9, z + 86.2, CROSS)
    # угловые шатры
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * 11.5, sy * 11.5
            g.lathe([(4.5, z + 21.0), (4.5, z + 33.0), (4.9, z + 33.6)], 8, cx, cy, mats=[WALL, WALL])
            g.lathe([(4.9, z + 33.6), (4.9, z + 34.4), (0.55, z + 51.5)], 8, cx, cy, mats=[ROOF, TENT])
            g.lathe([(0.7, z + 51.0), (0.7, z + 52.6), (1.2, z + 53.0), (1.45, z + 54.0), (1.1, z + 55.1), (0.0, z + 56.3)],
                    10, cx, cy, mats=[WALL, GOLD, GOLD, GOLD, GOLD])
            g.box(cx - 0.1, cx + 0.1, cy - 0.1, cy + 0.1, z + 56.0, z + 57.8, CROSS)
            g.box(cx - 0.1, cx + 0.1, cy - 0.6, cy + 0.6, z + 57.1, z + 57.3, CROSS)
    o = g.obj("Александро-Невский собор", mats, c, loc=(x, y, 0.0), rot_z=EAST)   # сетка в осях собора
    o.visible_shadow = False
    return o


# ---------------------------------------------------------------- Стрелка, Канавино, мост, краны
def _land_poly():
    return [to_local(*p) for p in LAND_LL]


def _inside(poly, px, py):
    inside = False
    for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1]):
        if (ya > py) != (yb > py) and px < xa + (py - ya) * (xb - xa) / (yb - ya):
            inside = not inside
    return inside


def _lamp_heads(g, pts, mat_i, size=0.9, h=6.0):
    for px, py, pz in pts:
        g.box(px - size / 2, px + size / 2, py - size / 2, py + size / 2, pz + h - size / 2, pz + h + size / 2, mat_i)


def build_strelka(c, glow, rnd):
    poly = _land_poly()
    m_land = mat("Стрелка земля под снегом", (0.42, 0.44, 0.5), rough=0.95, emit=(0.55, 0.6, 0.75), strength=0.06 * glow)
    m_quay = mat("Стрелка набережная", (0.3, 0.31, 0.34), rough=0.8, emit=(1.0, 0.8, 0.6), strength=0.35 * glow)
    m_lamp = mat("Стрелка фонари", (1, 1, 1), emit=(1.0, 0.72, 0.42), strength=70.0 * glow)
    m_bld = _windows(mat("Канавино дома", (0.035, 0.036, 0.042), rough=0.8, emit=(1.0, 0.8, 0.6), strength=0.05 * glow),
                     bay=3.4, level=3.1, wx=0.22, z0=0.3, z1=0.78, lit=0.32, lit_strength=5.0 * glow)
    mats = _tag(m_land, m_quay, m_lamp, m_bld)
    LAND, QUAY, LAMP, BLD = range(4)
    g = Geo()
    g.prism(poly, WATER_Z - 2.0, LAND_Z, QUAY, top=True, top_mat=LAND)
    # фонари вдоль берегов Стрелки (от мыса вдоль Оки и вдоль Волги), шаг ~32 м
    lamps = []
    edges = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (9, 10), (10, 11), (11, 0)]
    for i, j in edges:
        (xa, ya), (xb, yb) = poly[i], poly[j]
        L = math.hypot(xb - xa, yb - ya)
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        for k in range(int(L // 32)):
            t = (k + 0.5) / max(1, int(L // 32))
            px, py = xa + (xb - xa) * t, ya + (yb - ya) * t
            d = math.hypot(cx - px, cy - py)
            lamps.append((px + (cx - px) / d * 12, py + (cy - py) / d * 12, LAND_Z))
    _lamp_heads(g, lamps, LAMP, size=1.1, h=6.5)
    # дорожки-аллеи на Стрелке: цепочки фонарей поперёк мыса
    st = PLACES["stadium"]
    alley = []
    for k in range(5):
        a0 = to_local(56.3352 - 0.0006 * k, 43.9755 - 0.0025 * k)
        a1 = to_local(56.3330 - 0.0004 * k, 43.9640 - 0.0010 * k)
        for t in [i / 9 for i in range(10)]:
            px, py = a0[0] + (a1[0] - a0[0]) * t, a0[1] + (a1[1] - a0[1]) * t
            if _inside(poly, px, py) and math.hypot(px - st[0], py - st[1]) > 175:
                alley.append((px, py, LAND_Z))
    _lamp_heads(g, alley, LAMP, size=1.0, h=5.0)
    # Канавино за Окой: кварталы с окнами, дальше 1,6 км и не на самой Стрелке
    bs, bn = PLACES["bridge_s"], PLACES["bridge_n"]
    flow = (bn[0] - bs[0], bn[1] - bs[1])                       # поперёк Оки
    cat = PLACES["cathedral"]
    for _ in range(420):
        px, py = rnd.uniform(-2850, -1500), rnd.uniform(-1150, 1350)
        if math.hypot(px, py) > 2880 or not _inside(poly, px, py):
            continue
        if (px - bn[0]) * flow[0] + (py - bn[1]) * flow[1] < 0:  # за левым берегом Оки
            continue
        if math.hypot(px - st[0], py - st[1]) < 260 or math.hypot(px - cat[0], py - cat[1]) < 200:
            continue
        # на самом мысу (от собора к стадиону) — парк, домов нет
        if px > -1950 and py > 350:
            continue
        w, d = rnd.uniform(16, 60), rnd.uniform(12, 22)
        h = rnd.choice((9.5, 12.5, 15.5, 15.5, 18.5, 27.5, 30.5)) + (rnd.random() < 0.06) * rnd.uniform(25, 45)
        a = rnd.uniform(0, math.pi)
        ca, sa = math.cos(a), math.sin(a)
        pts = [(px + ca * u - sa * v, py + sa * u + ca * v) for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
        g.prism(pts, LAND_Z - 0.5, LAND_Z + h, BLD)
    o = g.obj("Стрелка и Канавино", mats, c)
    o.visible_shadow = False
    return o


def build_bridge(c, glow):
    """Канавинский мост: тёмная балка на опорах, по краям фонари."""
    m_deck = mat("Мост балка", (0.06, 0.065, 0.075), rough=0.7, emit=(1.0, 0.8, 0.6), strength=0.15 * glow)
    m_lamp = mat("Мост фонари", (1, 1, 1), emit=(1.0, 0.72, 0.42), strength=70.0 * glow)
    mats = _tag(m_deck, m_lamp)
    (xs, ys, _), (xn, yn, _) = PLACES["bridge_s"], PLACES["bridge_n"]
    # продлеваем к берегам: южнее — съезд к набережной, севернее — на Стрелку
    dx, dy = xn - xs, yn - ys
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    g = Geo()
    zt = WATER_Z + 17.0
    n = 24
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n

        def p(t, s, zz):
            return (xs + dx * t + nx * s, ys + dy * t + ny * s, zz)
        arch = lambda t: zt + 3.0 * math.sin(math.pi * t)       # noqa: E731
        for s0, s1 in ((-13.0, 13.0),):
            g.face((p(t0, s0, arch(t0)), p(t1, s0, arch(t1)), p(t1, s1, arch(t1)), p(t0, s1, arch(t0))), 0)
            g.face((p(t0, s1, arch(t0) - 3.2), p(t1, s1, arch(t1) - 3.2), p(t1, s0, arch(t1) - 3.2), p(t0, s0, arch(t0) - 3.2)), 0)
            g.face((p(t0, s0, arch(t0) - 3.2), p(t1, s0, arch(t1) - 3.2), p(t1, s0, arch(t1)), p(t0, s0, arch(t0))), 0)
            g.face((p(t1, s1, arch(t1) - 3.2), p(t0, s1, arch(t0) - 3.2), p(t0, s1, arch(t0)), p(t1, s1, arch(t1))), 0)
    for k in range(1, 6):
        t = k / 6
        bx, by = xs + dx * t, ys + dy * t
        g.box(bx - 4, bx + 4, by - 4, by + 4, WATER_Z - 1, zt + 3.0 * math.sin(math.pi * t) - 3.2, 0)
    lamps = []
    for k in range(int(L // 30) + 1):
        t = k / (L // 30)
        for s in (-12.5, 12.5):
            lamps.append((xs + dx * t + nx * s, ys + dy * t + ny * s, zt + 3.0 * math.sin(math.pi * t)))
    _lamp_heads(g, lamps, 1, size=0.9, h=9.0)
    o = g.obj("Канавинский мост", mats, c)
    o.visible_shadow = False
    return o


def build_cranes(c, glow, rnd):
    """Портовые краны на мысу Стрелки: тёмные силуэты, красные огни на стрелах."""
    m_steel = mat("Краны металл", (0.05, 0.05, 0.055), rough=0.6, emit=(1.0, 0.78, 0.55), strength=0.25 * glow)
    m_red = mat("Краны огни", (1, 0.1, 0.05), emit=(1.0, 0.08, 0.03), strength=60.0 * glow)
    mats = _tag(m_steel, m_red)
    g = Geo()
    base = [(56.3364, 43.9758), (56.3357, 43.9766), (56.3350, 43.9772), (56.3343, 43.9768)]
    for i, (la, lo) in enumerate(base):
        x, y = to_local(la, lo)
        z = LAND_Z
        for sx in (-3.5, 3.5):
            for sy in (-3.5, 3.5):
                g.box(x + sx - 0.6, x + sx + 0.6, y + sy - 0.6, y + sy + 0.6, z, z + 11.0, 0)
        g.box(x - 4.2, x + 4.2, y - 4.2, y + 4.2, z + 11.0, z + 12.5, 0)
        g.box(x - 2.2, x + 2.2, y - 2.0, y + 2.0, z + 12.5, z + 18.0, 0)
        g.box(x - 0.8, x + 0.8, y - 0.8, y + 0.8, z + 18.0, z + 27.0, 0)
        a = rnd.uniform(0, 2 * math.pi)
        ang = math.radians(rnd.uniform(28, 48))
        L = 30.0
        tx, ty, tz = x + math.cos(a) * L * math.cos(ang), y + math.sin(a) * L * math.cos(ang), z + 22 + L * math.sin(ang)
        # стрела — тонкий брус от кабины к концу
        nx, ny = -math.sin(a) * 0.5, math.cos(a) * 0.5
        p0 = [(x + nx, y + ny, z + 21.5), (x - nx, y - ny, z + 21.5), (x - nx, y - ny, z + 22.7), (x + nx, y + ny, z + 22.7)]
        p1 = [(tx + nx * 0.4, ty + ny * 0.4, tz - 0.3), (tx - nx * 0.4, ty - ny * 0.4, tz - 0.3),
              (tx - nx * 0.4, ty - ny * 0.4, tz + 0.3), (tx + nx * 0.4, ty + ny * 0.4, tz + 0.3)]
        for k in range(4):
            j = (k + 1) % 4
            g.face((p0[k], p0[j], p1[j], p1[k]), 0)
        g.box(tx - 0.5, tx + 0.5, ty - 0.5, ty + 0.5, tz + 0.3, tz + 1.3, 1)
        g.box(x - 0.5, x + 0.5, y - 0.5, y + 0.5, z + 27.0, z + 28.0, 1)
    o = g.obj("Краны Стрелки", mats, c)
    o.visible_shadow = False
    return o


# ---------------------------------------------------------------- сборка
def build(parent_coll=None, stadium=True, cathedral=True, strelka=True, bridge=True, cranes=True, glow=1.0, seed=11):
    """Строит дальний план на запад. Возвращает коллекцию «Стрелка»."""
    rnd = random.Random(seed)
    c = kit.coll("Стрелка", parent=parent_coll)
    if strelka:
        build_strelka(c, glow, rnd)
    if stadium:
        build_stadium(c, glow)
    if cathedral:
        build_cathedral(c, glow)
    if bridge:
        build_bridge(c, glow)
    if cranes:
        build_cranes(c, glow, rnd)
    for o in c.objects:
        o["landmarks"] = True
    return c


if __name__ == "__main__":
    for k, (x, y, z) in PLACES.items():
        print(f"{k:10} x={x:8.1f} y={y:8.1f}  дальность {math.hypot(x, y):6.0f} м, "
              f"{math.degrees(math.atan2(y, -x)):5.1f}° правее −X")
