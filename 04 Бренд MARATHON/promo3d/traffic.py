"""Поток машин на Нижне-Волжской набережной: весь ролик (кадры 0–904) в обе стороны + стоящие у домов.

    import traffic
    coll = traffic.build(parent_coll)                        # поток на всю длину дороги, стоянка у домов
    traffic.build(parent_coll, density=0.6, zone=(-150, 250)) # реже и только на участке X ∈ [−150, 250]
    traffic.build(parent_coll, lanes=("w1", "e1"), parked=False, lights=False)
    traffic.positions(frame)   -> [(имя, полоса, x, y, длина)]  положения всех движущихся машин
    traffic.check(f0, f1)      -> (наименьший зазор, м; где)     проверка, что машины не налезают

Опции build:
    density  — множитель плотности (1.0 — плотный вечерний поток, шаг ~22–30 м);
    zone     — (x0, x1): отрезок набережной, по которому ходит поток. Машина, доехав до края,
               появляется на другом краю — держи края за кадром или далеко в дымке.
               По умолчанию вся дорога локации (location.X0..X1).
    lanes    — какие полосы включить, из LANES (по умолчанию все четыре);
    parked   — машины у южного тротуара (у домов), с шапками снега, без света;
    lights   — настоящие источники: конус фар (без теней) и красный отсвет стопов на мокром асфальте;
    seed     — другой набор машин.

Полосы (оси: X вдоль набережной, Y к Волге; 6 полос по LANE_W от южного бордюра, location.KERB_S):
    1 — у южного тротуара: стоянка (parked);
    2, 3 — на восток (+X): e2 медленная (11,5 м/с), e1 быстрая (14,5 м/с);
    4, 5 — на запад (−X): w1 быстрая (15,5 м/с), w2 у автобусной полосы — идёт ровно со скоростью
           второго ПАЗа из street.py (S4 «второй ПАЗ проезжает мимо»), вокруг него разрыв ±7 м;
           в w2 нет больших автобусов (она в кадре S2a и S4 рядом с камерой), только машины и маршрутки;
    6 — у остановки, где ездят ПАЗы сцены (ANCHORS bus_lane_y): ВСЕГДА ПУСТАЯ.

location.build() сам вызывает traffic.build(root) в конце; сцена может перестроить поток со своими
опциями повторным вызовом (коллекция «Машины» очищается и строится заново).

Движение — драйверы по кадру (простые выражения, работают без автозапуска скриптов), без
случайностей на кадр: x = край − fmod(s0 + v·t + a·sin(ω·t + φ), длина зоны). Колёса крутятся
драйвером s/R. В одной полосе все идут с одной средней скоростью и лёгкой «гармошкой» a·sin,
зазоры заложены с запасом на эту гармошку — машины друг в друга не въезжают (traffic.check).

Цвет машины — obj.color (один общий материал), грязь и снег — свойства объекта "dirt", "snow",
свет фар — "lit" (0 у стоящих). Габариты в метрах, low-poly в духе PS2: седаны, хэтчбеки,
кроссоверы, такси, «Газели» с тентом, маршрутки, городские автобусы.
"""
import math
import random
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import kit  # noqa: E402
import timing as T  # noqa: E402
import location  # noqa: E402

KERB_S, KERB_N = location.KERB_S, location.KERB_N
LANE_W = location.LANE_W
ROAD_Z = location.ROAD_Z
FPS = T.FPS


def lane_y(k):
    """Ось k-й полосы (1 — у южного бордюра, 6 — у остановки)."""
    return KERB_S + (k - 0.5) * LANE_W


LANES = {
    "w1": {"k": 4, "dir": -1, "v": 15.5, "gap": 24.0, "big": 0.03},
    "w2": {"k": 5, "dir": -1, "v": None, "gap": 27.0, "big": 0.05, "no_bus": True},   # v — как у второго ПАЗа street.py
    "e1": {"k": 3, "dir": 1, "v": 14.5, "gap": 23.0, "big": 0.03},
    "e2": {"k": 2, "dir": 1, "v": 11.5, "gap": 27.0, "big": 0.2},
}
BUS_LANE = 6                       # полоса ПАЗов сцены — пустая
W2_V_DEFAULT = 12.5                # м/с, если street.py не импортируется


# ---------------------------------------------------------------- модели
# станция кузова: (x, низ, порог, пояс, крыша, полуширина по поясу, полуширина крыши, салон?)
# у станций без салона (капот, багажник) крыша = пояс — ребро плеча
CARS = {
    "седан": dict(L=4.6, R=0.31, axles=(-1.36, 1.36), band=0.06, tw=0.21, st=[
        (-2.30, 0.30, 0.42, 0.80, None, 0.84, None, 0),
        (-2.22, 0.22, 0.40, 0.98, None, 0.89, None, 0),
        (-1.50, 0.18, 0.36, 1.00, None, 0.90, None, 0),
        (-0.85, 0.18, 0.36, 0.98, 1.42, 0.90, 0.70, 1),
        (0.45, 0.18, 0.36, 0.96, 1.45, 0.90, 0.71, 1),
        (1.20, 0.18, 0.36, 0.93, None, 0.90, None, 0),
        (2.15, 0.22, 0.40, 0.80, None, 0.88, None, 0),
        (2.30, 0.30, 0.42, 0.70, None, 0.84, None, 0)]),
    "хэтчбек": dict(L=4.05, R=0.30, axles=(-1.27, 1.27), band=0.06, tw=0.2, st=[
        (-2.02, 0.30, 0.42, 0.90, None, 0.85, None, 0),
        (-1.96, 0.22, 0.40, 1.00, None, 0.87, None, 0),
        (-1.80, 0.18, 0.36, 1.00, 1.45, 0.88, 0.68, 1),
        (0.30, 0.18, 0.36, 0.96, 1.48, 0.88, 0.70, 1),
        (1.05, 0.18, 0.36, 0.92, None, 0.88, None, 0),
        (1.90, 0.22, 0.40, 0.80, None, 0.86, None, 0),
        (2.03, 0.30, 0.42, 0.70, None, 0.82, None, 0)]),
    "кроссовер": dict(L=4.45, R=0.36, axles=(-1.33, 1.33), band=0.07, tw=0.23, st=[
        (-2.22, 0.40, 0.54, 1.02, None, 0.88, None, 0),
        (-2.15, 0.32, 0.52, 1.12, None, 0.91, None, 0),
        (-2.00, 0.30, 0.50, 1.14, 1.64, 0.92, 0.72, 1),
        (0.45, 0.30, 0.50, 1.10, 1.68, 0.92, 0.74, 1),
        (1.15, 0.30, 0.50, 1.06, None, 0.92, None, 0),
        (2.08, 0.34, 0.54, 0.94, None, 0.90, None, 0),
        (2.23, 0.40, 0.54, 0.84, None, 0.86, None, 0)]),
    "газель": dict(L=5.5, R=0.35, axles=(-1.20, 1.75), band=0.1, tw=0.24, tent=(-2.75, 0.80, 1.04, 0.98, 2.55), st=[
        (0.85, 0.45, 0.62, 1.25, 2.02, 0.98, 0.88, 1),
        (1.70, 0.42, 0.60, 1.25, 2.06, 1.00, 0.90, 1),
        (2.05, 0.42, 0.60, 1.20, None, 1.00, None, 0),
        (2.62, 0.44, 0.62, 1.04, None, 0.98, None, 0),
        (2.75, 0.50, 0.64, 0.94, None, 0.94, None, 0)]),
    "маршрутка": dict(L=6.6, R=0.35, axles=(-1.55, 2.05), band=0.32, tw=0.24, salon=True, board=True, st=[
        (-3.30, 0.42, 0.56, 1.05, None, 0.98, None, 0),
        (-3.22, 0.38, 0.56, 1.12, 2.62, 1.02, 0.92, 1),
        (1.80, 0.38, 0.56, 1.12, 2.68, 1.03, 0.94, 1),
        (2.55, 0.40, 0.58, 1.08, None, 1.02, None, 0),
        (3.20, 0.44, 0.60, 0.92, None, 0.98, None, 0),
        (3.30, 0.50, 0.62, 0.80, None, 0.94, None, 0)]),
    "автобус": dict(L=12.0, R=0.48, axles=(-2.55, 3.25), band=0.5, tw=0.3, salon=True, board=True, st=[
        (-6.00, 0.38, 0.48, 1.00, None, 1.22, None, 0),
        (-5.94, 0.34, 0.46, 1.02, 2.95, 1.26, 1.18, 1),
        (5.82, 0.34, 0.46, 1.00, 2.98, 1.26, 1.18, 1),
        (6.00, 0.38, 0.48, 0.86, None, 1.22, None, 0)]),
}

# зимние цвета (линейные), веса — как на улице: белых и серебристых больше всего
PAINT = [
    ((0.70, 0.71, 0.72), 22), ((0.40, 0.41, 0.43), 18), ((0.012, 0.012, 0.014), 15), ((0.13, 0.14, 0.15), 13),
    ((0.018, 0.035, 0.10), 8), ((0.15, 0.014, 0.018), 6), ((0.33, 0.02, 0.012), 4), ((0.42, 0.35, 0.25), 4),
    ((0.075, 0.042, 0.025), 3), ((0.22, 0.27, 0.33), 4),
]
TAXI = (0.78, 0.50, 0.015)
TENTS = [(0.03, 0.06, 0.16), (0.12, 0.13, 0.14), (0.035, 0.05, 0.08)]
BUS_PAINT = [(0.72, 0.73, 0.75), (0.035, 0.09, 0.30), (0.62, 0.64, 0.66)]


# ---------------------------------------------------------------- материалы
def _math(nt, op, a, b=None, c=None, clamp=False):
    nd = nt.nodes.new("ShaderNodeMath")
    nd.operation, nd.use_clamp = op, clamp
    for i, s in enumerate((a, b, c)):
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


def _attr(nt, name):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type = "OBJECT"
    a.attribute_name = name
    return a.outputs["Fac"]


def _noise(nt, vec, scale, detail=4.0):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs[0]


def _new(name):
    m = bpy.data.materials.get(name)
    if m is not None:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree, kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")


def paint_material(name="Машины кузов", tent=False):
    """Краска из obj.color; низ в соляной грязи и комьях снега (свойство "dirt"), сверху снег ("snow")."""
    m, nt, b = _new(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    z = sep.outputs["Z"]
    if tent:
        oi = nt.nodes.new("ShaderNodeObjectInfo")                              # тент: тёмно-синий или серый
        paint = _mix(nt, _math(nt, "GREATER_THAN", oi.outputs["Random"], 0.55), TENTS[0], TENTS[1])
    else:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        paint = oi.outputs["Color"]
    dirt, snow = _attr(nt, "dirt"), _attr(nt, "snow")
    n1 = _noise(nt, tc.outputs["Object"], 3.5, 6.0)
    n2 = _noise(nt, tc.outputs["Object"], 9.0, 3.0)
    low = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 0.66, z), 3.2, clamp=True)                 # 1 у порогов
    grime = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", low, _math(nt, "ADD", n1, 0.45)), dirt, clamp=True)
    col = _mix(nt, grime, paint, (0.26, 0.25, 0.24))                                           # соляная грязь
    clump = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", n2, 0.56), 7.0, clamp=True),
                  _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 0.52, z), 4.0, clamp=True))
    clump = _math(nt, "MULTIPLY", clump, dirt, clamp=True)
    col = _mix(nt, clump, col, (0.62, 0.63, 0.66))                                             # комья снега на порогах
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sn = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sn.inputs[0])
    up = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", sn.outputs["Z"], 0.55), 4.0, clamp=True)
    n3 = _noise(nt, tc.outputs["Object"], 2.2, 5.0)
    cap = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _math(nt, "ADD", n3, _math(nt, "MULTIPLY", snow, 1.1)), 0.95), 6.0, clamp=True)
    cap = _math(nt, "MULTIPLY", cap, up)
    col = _mix(nt, cap, col, (0.82, 0.84, 0.88))
    nt.links.new(col, b.inputs["Base Color"])
    rough = _math(nt, "ADD", 0.22 if not tent else 0.7, _math(nt, "MULTIPLY", _math(nt, "MAXIMUM", grime, cap), 0.55))
    nt.links.new(rough, b.inputs["Roughness"])
    if not tent:
        nt.links.new(_math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, _math(nt, "MAXIMUM", grime, cap)), 0.6), b.inputs["Coat Weight"])
        b.inputs["Coat Roughness"].default_value = 0.06
    return m


def glass_material(name, lit_color=None, lit=0.0):
    m, nt, b = _new(name)
    b.inputs["Base Color"].default_value = (0.012, 0.014, 0.018, 1.0)
    b.inputs["Roughness"].default_value = 0.06
    b.inputs["Specular IOR Level"].default_value = 0.7
    if lit_color:
        # салон автобуса светится тёплым: стойки окон тёмные, внизу — спинки и силуэты пассажиров
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        x, z = sep.outputs["X"], sep.outputs["Z"]
        post = _math(nt, "LESS_THAN", _math(nt, "FRACT", _math(nt, "DIVIDE", x, 1.32)), 0.09)
        heads = _noise(nt, tc.outputs["Object"], 2.4, 2.0)
        low = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.62, z), 3.0, clamp=True)
        people = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", heads, 0.48), 5.0, clamp=True),
                       _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 2.0, z), 2.5, clamp=True))
        dark = _math(nt, "MAXIMUM", _math(nt, "MAXIMUM", post, _math(nt, "MULTIPLY", low, 0.85)), _math(nt, "MULTIPLY", people, 0.8))
        top = _math(nt, "ADD", 0.7, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", z, 1.6), 0.5))      # к потолку светлее
        k = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, dark), top)
        b.inputs["Emission Color"].default_value = tuple(lit_color) + (1.0,)
        nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _attr(nt, "lit"), lit), k), b.inputs["Emission Strength"])
    return m


def lamp_material(name, color, strength, base=(0.9, 0.9, 0.9)):
    m, nt, b = _new(name)
    b.inputs["Base Color"].default_value = tuple(base) + (1.0,)
    b.inputs["Roughness"].default_value = 0.2
    b.inputs["Emission Color"].default_value = tuple(color) + (1.0,)
    nt.links.new(_math(nt, "MULTIPLY", _attr(nt, "lit"), strength), b.inputs["Emission Strength"])
    return m


def flat_material(name, color, rough=0.6, metal=0.0):
    m, nt, b = _new(name)
    b.inputs["Base Color"].default_value = tuple(color) + (1.0,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def wheel_material():
    """Резина и диск со спицами — по координатам колеса, чтобы было видно вращение."""
    m, nt, b = _new("Машины колесо")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    x, z = sep.outputs["X"], sep.outputs["Z"]
    r = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", x, x), _math(nt, "MULTIPLY", z, z)))
    rn = _math(nt, "DIVIDE", r, _attr(nt, "R"))
    rim = _math(nt, "LESS_THAN", rn, 0.66)
    ang = _math(nt, "ARCTAN2", z, x)
    spoke = _math(nt, "GREATER_THAN", _math(nt, "COSINE", _math(nt, "MULTIPLY", ang, 5.0)), -0.2)
    hub = _math(nt, "LESS_THAN", rn, 0.2)
    disc = _math(nt, "MULTIPLY", rim, _math(nt, "MAXIMUM", spoke, hub))
    col = _mix(nt, disc, (0.018, 0.018, 0.02), (0.34, 0.35, 0.37))
    col = _mix(nt, _math(nt, "MULTIPLY", rim, _math(nt, "SUBTRACT", 1.0, disc)), col, (0.01, 0.01, 0.012))
    nt.links.new(col, b.inputs["Base Color"])
    nt.links.new(_mix(nt, disc, (0.75, 0.75, 0.75), (0.3, 0.3, 0.3)), b.inputs["Roughness"])
    nt.links.new(_math(nt, "MULTIPLY", disc, 0.8), b.inputs["Metallic"])
    return m


MATS = {}


def materials():
    MATS.clear()
    MATS["paint"] = paint_material()
    MATS["glass"] = glass_material("Машины стекло")
    MATS["trim"] = flat_material("Машины пластик", (0.016, 0.016, 0.018), rough=0.7)
    MATS["head"] = lamp_material("Машины фары", (1.0, 0.9, 0.74), 28.0)
    MATS["tail"] = lamp_material("Машины габариты", (1.0, 0.035, 0.015), 9.0, base=(0.25, 0.01, 0.01))
    MATS["salon"] = glass_material("Машины стекло салона", (1.0, 0.74, 0.46), 0.75)
    MATS["tent"] = paint_material("Машины тент", tent=True)
    MATS["board"] = lamp_material("Машины табло", (1.0, 0.42, 0.06), 6.0, base=(0.05, 0.03, 0.0))
    MATS["plate"] = flat_material("Машины номер", (0.55, 0.56, 0.58), rough=0.5)
    MATS["taxi"] = lamp_material("Машины шашка такси", (1.0, 0.78, 0.35), 3.0, base=(0.8, 0.6, 0.1))
    MATS["wheel"] = wheel_material()
    return MATS


ORDER = ["paint", "glass", "trim", "head", "tail", "salon", "tent", "board", "plate", "taxi"]


# ---------------------------------------------------------------- сетки
class Geo:
    def __init__(self):
        self.v, self.f, self.m = [], [], []

    def face(self, pts, mat):
        n = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(n, n + len(pts))))
        self.m.append(ORDER.index(mat))

    def box(self, x0, x1, y0, y1, z0, z1, mat):
        p = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        for a, b, c, d in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.face((p[a], p[b], p[c], p[d]), mat)

    def mesh(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        for poly, mi in zip(me.polygons, self.m):
            poly.material_index = mi
        for k in ORDER:
            me.materials.append(MATS[k])
        return me


def _ring(s, band):
    """10 точек сечения кузова: низ, порог, пояс, верх окна, край крыши — слева и справа."""
    x, zb, zs, zbelt, zroof, hwb, hwr, cab = s
    if not cab:
        zroof, hwr = zbelt + 0.04, hwb - 0.07
        ztop, hwt = zbelt + 0.02, hwb - 0.03
    else:
        ztop, hwt = zroof - band, hwr + 0.03
    left = [(x, -(hwb - 0.12), zb), (x, -hwb, zs), (x, -hwb, zbelt), (x, -hwt, ztop), (x, -hwr, zroof)]
    right = [(x, -p[1], p[2]) for p in reversed(left)]
    return left + right


def rear_x(spec):
    return spec["tent"][0] if "tent" in spec else spec["st"][0][0]


def car_mesh(kind):
    spec = CARS[kind]
    g = Geo()
    st = spec["st"]
    rings = [_ring(s, spec["band"]) for s in st]
    salon = "salon" if spec.get("salon") else "glass"
    for i in range(len(st) - 1):
        a, b = rings[i], rings[i + 1]
        ca, cb = st[i][7], st[i + 1][7]
        for k in range(10):
            j = (k + 1) % 10
            if k in (2, 6):
                mat = salon if (ca and cb) else ("trim" if (ca or cb) else "paint")
            elif k == 4:
                mat = salon if ca != cb and spec.get("salon") else ("glass" if ca != cb else "paint")
            elif k == 9:
                mat = "trim"
            else:
                mat = "paint"
            g.face((a[k], b[k], b[j], a[j]), mat)
    g.face(rings[0], "paint")                          # корма (нормаль назад)
    g.face(list(reversed(rings[-1])), "paint")         # перед
    x0, x1 = rear_x(spec), st[-1][0]
    f, r = st[-1], st[0]
    hwf, hwr_ = f[5], r[5]
    zh = (f[2] + f[3]) / 2
    # фары, решётка, номер
    big = kind in ("маршрутка", "автобус", "газель")
    for s in (-1, 1):
        y0 = s * (hwf - 0.2)
        g.box(x1 - 0.01, x1 + 0.03, min(y0, y0 - s * 0.3), max(y0, y0 - s * 0.3), zh - 0.05, zh + 0.07, "head")
        yr = s * (hwr_ - 0.12)
        zt = (r[3] - (0.14 if not big else 0.0)) if "tent" not in spec else 1.0
        g.box(x0 - 0.03, x0 + 0.01, min(yr, yr - s * 0.24), max(yr, yr - s * 0.24), zt - 0.15, zt, "tail")
    g.box(x1 - 0.01, x1 + 0.02, -hwf + 0.5, hwf - 0.5, zh - 0.08, zh + 0.05, "trim")
    g.box(x1 - 0.01, x1 + 0.025, -0.26, 0.26, f[2] + 0.02, f[2] + 0.13, "plate")
    zp = r[2] + 0.06 if "tent" not in spec else 0.66
    g.box(x0 - 0.025, x0 + 0.01, -0.26, 0.26, zp, zp + 0.11, "plate")
    # зеркала у основания лобового
    cowl = next((s for s in st if not s[7] and s[0] > 0), st[-1])
    for s in (-1, 1):
        y = s * (cowl[5] + 0.13)
        g.box(cowl[0] - 0.2, cowl[0] - 0.05, min(y, y - s * 0.16), max(y, y - s * 0.16), cowl[3] + 0.05, cowl[3] + 0.2, "paint")
    # тёмные арки над колёсами
    R = spec["R"]
    for xa in spec["axles"]:
        for s in (-1, 1):
            y = s * (max(q[5] for q in st) + 0.004)
            for i in range(8):
                t0, t1 = math.pi * i / 8, math.pi * (i + 1) / 8
                p = [(xa + math.cos(t) * rr, y, R + math.sin(t) * rr) for t, rr in ((t0, R + 0.02), (t1, R + 0.02), (t1, R + 0.09), (t0, R + 0.09))]
                g.face(p if s > 0 else list(reversed(p)), "trim")
    if "tent" in spec:
        tx0, tx1, hw, z0, z1 = spec["tent"]
        g.box(tx0, tx1, -hw, hw, z0, z1, "tent")
        g.box(tx0, tx1, -hw + 0.06, hw - 0.06, 0.62, z0, "trim")
    if spec.get("board"):                       # табло маршрута за верхом лобового стекла
        i = max(k for k, q in enumerate(st) if q[7])
        xc, zr = st[i][0], st[i][4]
        xn, zn = st[i + 1][0], st[i + 1][3] + 0.04
        za, zb_ = zr - spec["band"] + 0.06, zr - 0.05
        xw = xc + (xn - xc) * (zr - (za + zb_) / 2) / (zr - zn)
        g.box(xw - 0.03, xw + 0.04, -0.75, 0.75, za, zb_, "board")
    return g.mesh(f"Машина {kind}")


def wheel_mesh(R, w):
    g = Geo()
    n = 12
    ring = [(R * math.cos(2 * math.pi * i / n), R * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for i in range(n):
        j = (i + 1) % n
        (xa, za), (xb, zb) = ring[i], ring[j]
        g.face(((xa, -w / 2, za), (xb, -w / 2, zb), (xb, w / 2, zb), (xa, w / 2, za)), "trim")
    g.face([(x, w / 2, z) for x, z in ring], "trim")
    g.face([(x, -w / 2, z) for x, z in reversed(ring)], "trim")
    me = bpy.data.meshes.new(f"Колесо {R:.2f}")
    me.from_pydata(g.v, [], g.f)
    me.update()
    me.materials.append(MATS["wheel"])
    return me


# ---------------------------------------------------------------- расстановка
def _paz2():
    """Второй ПАЗ street.py идёт по полосе 5 на −X: (x корня на кадре 0, скорость м/с). Корень — у
    передней оси, автобус занимает [x − 3.05, x + 4.55] (bus.X_FRONT/X_REAR)."""
    try:
        import street
        x0 = street.bus2_x(0)
        v = (street.bus2_x(0) - street.bus2_x(FPS))
        return x0, v
    except Exception as e:  # noqa: BLE001
        print(f"traffic: street.bus2_x недоступен ({e}), беру 12.5 м/с")
        return 174.05, W2_V_DEFAULT


def _pick_kind(rnd, big, no_bus=False):
    r = rnd.random()
    if r < big * 0.45:
        return "маршрутка" if no_bus else "автобус"
    if r < big:
        return "маршрутка"
    if r < big + 0.07:
        return "газель"
    return rnd.choices(["седан", "хэтчбек", "кроссовер", "такси"], [34, 24, 30, 4])[0]


def _paint(rnd, kind):
    if kind == "такси":
        return TAXI
    if kind == "автобус":
        return rnd.choice(BUS_PAINT)
    if kind in ("маршрутка", "газель"):
        return rnd.choice([(0.72, 0.73, 0.74)] * 4 + [(0.75, 0.52, 0.02), (0.4, 0.41, 0.43)])
    return rnd.choices([c for c, _ in PAINT], [w for _, w in PAINT])[0]


PLAN = []          # [(имя, полоса, s0, v, a, w, p, длина, dir, x0, x1)] — для positions/check


def _lane_plan(name, info, zone, density, rnd, obstacles):
    """Расставляет машины по кругу длиной зоны: шаг не меньше суммы полудлин + 2·амплитуда + 4 м."""
    x0, x1 = zone
    Lz = x1 - x0
    v = info["v"]
    items = []                    # (s-центр или None, длина, kind, a)
    n = max(1, int(round(Lz * density / info["gap"])))
    kinds = [_pick_kind(rnd, info["big"], info.get("no_bus", False)) for _ in range(n)]
    for kd in kinds:
        L = CARS["седан" if kd == "такси" else kd]["L"]
        items.append([None, L, kd, rnd.uniform(0.5, 1.6)])
    fixed = [[s, L, None, 0.0] for s, L in obstacles]
    margin = 4.0
    need = sum(it[1] for it in items + fixed) + sum(2 * it[3] for it in items) + margin * (len(items) + len(fixed))
    while need > Lz and items:
        it = items.pop()
        need -= it[1] + 2 * it[3] + margin
    # свободное место раскидываем случайными долями, препятствия ставим на свои места
    if fixed:
        start = fixed[0][0] + fixed[0][1] / 2 + margin / 2
    else:
        start = rnd.uniform(0, Lz)
    order = items[:]
    rnd.shuffle(order)
    free = Lz - need
    wts = [rnd.uniform(0.25, 1.75) for _ in range(len(order) + 1)]
    sw = sum(wts)
    pos = start
    out = []
    for it, wgt in zip(order, wts):
        pos += free * wgt / sw + it[3]
        out.append((pos + it[1] / 2, it))
        pos += it[1] + it[3] + margin
    return [(s % Lz, it[1], it[2], it[3]) for s, it in out], Lz, v


def _expr_s(s0, v, a, w, p, Lz):
    return f"({s0:.3f} + frame*{v / FPS:.6f} + {a:.3f}*sin(frame*{w:.5f} + {p:.3f}) + {Lz:.3f})"


def _add_driver(obj, path, idx, expr):
    fc = obj.driver_add(path, idx)
    d = fc.driver
    d.type = "SCRIPTED"
    d.expression = expr
    for mod in list(fc.modifiers):
        fc.modifiers.remove(mod)
    return fc


def _spawn(c, kind, meshes, wheels, name, rnd, lit=True, snow=0.2, dirt=None):
    real = "седан" if kind == "такси" else kind
    spec = CARS[real]
    o = bpy.data.objects.new(name, meshes[real])
    c.objects.link(o)
    o.color = tuple(_paint(rnd, kind)) + (1.0,)
    o["dirt"] = rnd.uniform(0.55, 1.0) if dirt is None else dirt
    o["snow"] = snow
    o["lit"] = 1.0 if lit else 0.0
    o.visible_shadow = kind in ("автобус", "маршрутка", "газель")
    ws = []
    hw = max(q[5] for q in spec["st"])
    for xa in spec["axles"]:
        for s in (-1, 1):
            wo = bpy.data.objects.new(f"{name} колесо", wheels[real])
            c.objects.link(wo)
            wo.parent = o
            wo.location = (xa, s * (hw - spec["tw"] / 2 + 0.012), spec["R"])
            wo["R"] = spec["R"]
            wo.visible_shadow = False
            ws.append(wo)
    if kind == "такси":
        g = Geo()
        g.box(-0.1, 0.12, -0.28, 0.28, 1.45, 1.6, "taxi")
        cap = bpy.data.objects.new(f"{name} шашка", g.mesh("шашка"))
        c.objects.link(cap)
        cap.parent = o
        cap["lit"] = 1.0
    return o, ws, spec


def _lights(c, o, spec, name):
    x1 = spec["st"][-1][0]
    zh = (spec["st"][-1][2] + spec["st"][-1][3]) / 2
    d = bpy.data.lights.new(f"{name} фары", "SPOT")
    d.energy = 650.0 if spec["L"] < 7 else 900.0
    d.color = (1.0, 0.9, 0.76)
    d.spot_size, d.spot_blend = math.radians(80), 0.65
    d.shadow_soft_size = 0.3
    d.use_shadow = False
    for attr, val in (("use_custom_distance", True), ("cutoff_distance", 45.0), ("volume_factor", 0.5)):
        try:
            setattr(d, attr, val)
        except Exception:  # noqa: BLE001
            pass
    lo = bpy.data.objects.new(d.name, d)
    c.objects.link(lo)
    lo.parent = o
    lo.location = (x1 + 0.15, 0.0, zh)
    lo.rotation_euler = (0.0, math.radians(-81.0), 0.0)
    x0 = rear_x(spec)
    r = bpy.data.lights.new(f"{name} стопы", "POINT")
    r.energy, r.color, r.shadow_soft_size, r.use_shadow = 14.0, (1.0, 0.05, 0.02), 0.25, False
    for attr, val in (("use_custom_distance", True), ("cutoff_distance", 9.0), ("volume_factor", 0.3)):
        try:
            setattr(r, attr, val)
        except Exception:  # noqa: BLE001
            pass
    ro = bpy.data.objects.new(r.name, r)
    c.objects.link(ro)
    ro.parent = o
    ro.location = (x0 - 0.4, 0.0, 0.8 if "tent" in spec else spec["st"][0][3] - 0.2)


def build_parked(c, meshes, wheels, rnd, zone):
    """Стоят у южного тротуара (у домов), носом на восток; без света, со снежными шапками."""
    x0, x1 = zone
    keep_out = [(-47.5, -27.5), (39.0, 72.0)]                  # Нагорный переулок, Широкая и переход
    for a, b in getattr(location, "SIDE_STREETS", []):
        keep_out.append((a - 4.0, b + 4.0))
    x = x0 + rnd.uniform(2, 8)
    n = 0
    while x < x1 - 6:
        kind = rnd.choices(["седан", "хэтчбек", "кроссовер", "газель"], [36, 26, 34, 4])[0]
        L = CARS[kind]["L"]
        if any(a < x + L and x < b for a, b in keep_out):
            x += 3.0
            continue
        if rnd.random() < 0.12:                                 # пропуск в ряду
            x += rnd.uniform(6, 16)
            continue
        hw = max(q[5] for q in CARS[kind]["st"])
        o, _, _ = _spawn(c, kind, meshes, wheels, f"Стоит {n:03d}", rnd, lit=False, snow=rnd.uniform(0.75, 1.0), dirt=rnd.uniform(0.7, 1.0))
        o.location = (x + L / 2, KERB_S + 0.28 + hw + rnd.uniform(-0.05, 0.08), ROAD_Z)
        o.rotation_euler = (0.0, 0.0, rnd.uniform(-0.02, 0.02))
        n += 1
        x += L + rnd.uniform(0.9, 2.6)
    return n


def build(parent_coll=None, density=1.0, zone=None, lanes=None, parked=True, lights=True, seed=7):
    """Строит поток и стоянку. Возвращает коллекцию «Машины»."""
    rnd = random.Random(seed)
    zone = tuple(zone) if zone else (float(location.X0), float(location.X1))
    lanes = list(lanes) if lanes else list(LANES)
    c = kit.coll("Машины", parent=parent_coll)
    cm = kit.coll("Машины в потоке", parent=c)
    cp = kit.coll("Машины у домов", parent=c)
    materials()
    meshes = {k: car_mesh(k) for k in CARS}
    wheels = {k: wheel_mesh(CARS[k]["R"], CARS[k]["tw"]) for k in CARS}
    PLAN.clear()
    paz_x0, paz_v = _paz2()
    for ln in lanes:
        info = dict(LANES[ln])
        dr = info["dir"]
        obstacles = []
        if info["v"] is None:
            info["v"] = paz_v
            # ПАЗ 2: центр корпуса = корень + 0.75 (bus.X_REAR + X_FRONT)/2 со знаком разворота
            cx = paz_x0 + 0.75
            s = zone[1] - cx
            obstacles.append((s % (zone[1] - zone[0]), 7.6 + 14.0))
        plan, Lz, v = _lane_plan(ln, info, zone, density, rnd, obstacles)
        y = lane_y(info["k"])
        for i, (s0, L, kind, a) in enumerate(plan):
            name = f"Поток {ln} {i:02d}"
            o, ws, spec = _spawn(cm, kind, meshes, wheels, name, rnd, lit=True, snow=rnd.uniform(0.05, 0.35))
            w = 2 * math.pi / (FPS * rnd.uniform(7.0, 15.0))
            p = rnd.uniform(0, 2 * math.pi)
            s_expr = _expr_s(s0, v, a, w, p, Lz)
            if dr < 0:
                _add_driver(o, "location", 0, f"{zone[1]:.3f} - fmod({s_expr}, {Lz:.3f})")
                o.rotation_euler = (0.0, 0.0, math.pi)
            else:
                _add_driver(o, "location", 0, f"{zone[0]:.3f} + fmod({s_expr}, {Lz:.3f})")
            o.location = (0.0, y + rnd.uniform(-0.18, 0.18), ROAD_Z)
            for wo in ws:
                _add_driver(wo, "rotation_euler", 1, f"{s_expr}/{spec['R']:.3f}")
            if lights:
                _lights(cm, o, spec, name)
            PLAN.append((name, ln, s0, v, a, w, p, L, dr, zone[0], zone[1]))
    n_parked = build_parked(cp, meshes, wheels, rnd, zone) if parked else 0
    c["parked"] = n_parked
    c["moving"] = len(PLAN)
    return c


# ---------------------------------------------------------------- проверка
def _x(item, f):
    name, ln, s0, v, a, w, p, L, dr, x0, x1 = item
    Lz = x1 - x0
    s = (s0 + f * v / FPS + a * math.sin(f * w + p) + Lz) % Lz
    return (x1 - s) if dr < 0 else (x0 + s)


def positions(f):
    """[(имя, полоса, x, y, длина)] движущихся машин на кадре f (по тем же формулам, что драйверы)."""
    return [(it[0], it[1], _x(it, f), lane_y(LANES[it[1]]["k"]), it[7]) for it in PLAN]


def check(f0=0, f1=None, paz=True):
    """Наименьший зазор бампер-бампер в полосе за кадры f0..f1 (с учётом второго ПАЗа в w2)."""
    f1 = T.LAST_FRAME if f1 is None else f1
    worst = (1e9, None)
    px0, pv = _paz2()
    for f in range(f0, f1 + 1):
        by = {}
        for it in PLAN:
            by.setdefault(it[1], []).append((_x(it, f), it[7], it[0], it[9], it[10]))
        if paz and "w2" in by:
            xr = px0 - pv * f / FPS
            by["w2"].append((xr + 0.75, 7.6, "ПАЗ 2", None, None))
        for ln, cars in by.items():
            cars.sort()
            for (xa, La, na, za0, za1), (xb, Lb, nb, _, _) in zip(cars, cars[1:]):
                gap = (xb - Lb / 2) - (xa + La / 2)
                # пара на стыке зоны (только что «перепрыгнула») не считается
                if gap < worst[0]:
                    worst = (gap, f"{ln} кадр {f}: {na} ↔ {nb}")
    return worst
