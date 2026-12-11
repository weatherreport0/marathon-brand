"""Локация промо-ролика: остановка «Улица Рождественская» на Нижне-Волжской набережной.

    import location
    location.build()          # всё в коллекции «Локация», свет и мир
    location.ANCHORS          # ключевые точки в мировых координатах

Запуск отдельно (собирает сцену, сохраняет out/location.blend, рендерит 4 контрольных кадра):
    blender-launcher.exe -b --python location.py

Геометрия берётся из data/site.json (python osm_prep.py). Оси: X вдоль набережной на
восток-северо-восток, Y к Волге, Z вверх; начало — центр павильона на уровне тротуара.
Автобусы у этой остановки едут на запад (по −X), двери смотрят на +Y.
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import kit  # noqa: E402

SITE = json.loads((kit.DATA / "site.json").read_text(encoding="utf-8"))

# ---------------------------------------------------------------- поперечник
KERB_N = SITE["road"]["north_kerb_y"]      # бордюр у остановки (грань со стороны дороги)
KERB_S = SITE["road"]["south_kerb_y"]
ROAD_C = SITE["road"]["centre_y"]
LANE_W = (KERB_N - KERB_S) / 6
ROAD_Z = -0.15                             # дорога ниже тротуара на высоту бордюра
KERB_W = 0.18
CYC_W, TILE_W, BLOCK_W = 2.6, 3.6, 0.6
PATH_Z = -0.30                             # велодорожка и плитка ниже площадки остановки на две ступени
STEP_H, STEP_D = 0.10, 0.35                # ступени с площадки: высота подступенка и проступь
STOP_ZONE = (-25.7, 7.5)                   # площадка-постамент остановки по X (края газонов по OSM)
WALK_E, WALK_W = -0.95, -0.65              # край тротуара у газона восточнее и западнее площадки (OSM)
LOW_Z = -2.6                               # нижний променад
WATER_Z = -11.0                            # зимняя межень: дорога ~10 м над водой (было −4.4)
X0, X1 = -420.0, 420.0                     # длина модели вдоль набережной
STEPS = (-47.0, -27.0)                     # лестница-амфитеатр в откосе
SIDE_STREETS = [(-43.6, -31.0), (43.0, 57.5)]   # Нагорный переулок, Широкая улица (бордюры OSM)
SIGN_XY = (9.0, -0.6)                      # столб со знаком остановки: на газоне у края тротуара (скриншот)


def shift(x):
    """Севернее тротуара полосы расходятся с дорогой на ~3° к востоку от остановки (по OSM)."""
    return 0.054 * max(0.0, x + 8.0)


def cyc_s(x):
    return 1.6 + shift(x)


def tile_s(x):
    return cyc_s(x) + CYC_W


def block_s(x):
    return tile_s(x) + TILE_W


def y_top(x):
    return block_s(x) + BLOCK_W


def in_stop(x):
    return STOP_ZONE[0] <= x <= STOP_ZONE[1]


def walk_n(x):
    """Северный край тротуара на уровне 0: у остановки — край площадки (дальше две ступени вниз
    к велодорожке), восточнее и западнее — бровка газона."""
    if in_stop(x):
        return cyc_s(x) - 2 * STEP_D
    return WALK_E if x > STOP_ZONE[1] else WALK_W


def slope_w(x):
    if x <= -20:
        return 12.0
    if x >= 32:
        return 3.0
    return 12.0 - 9.0 * (x + 20) / 52.0


def _shore_table():
    pts = [p for s in SITE["shore"] for p in s["pts"] if 5 < p[1] < 80]
    pts.sort()
    out = []
    for p in pts:
        if not out or p[0] - out[-1][0] > 1.0:
            out.append(p)
    return out


_SHORE = _shore_table()


def y_shore(x):
    t = _SHORE
    if x <= t[0][0]:
        return t[0][1]
    for a, b in zip(t, t[1:]):
        if x <= b[0]:
            return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
    return t[-1][1]


def quay_y(x):
    """Кромка набережной: берег по OSM, но не ближе конца нижнего променада."""
    return max(y_shore(x), max(40.0, y_top(x) + slope_w(x) + 5.0) + 1.0)


def grass_z(x, y):
    """Газон между тротуаром (0) и велодорожкой (PATH_Z): пологий скат с лёгким горбом."""
    a, b = walk_n(x), cyc_s(x)
    t = min(1.0, max(0.0, (y - a) / max(0.1, b - a)))
    return PATH_Z * t * t * (3 - 2 * t) + 0.04 * math.sin(math.pi * t)


def ground_z(x, y):
    """Высота земли в точке: тротуары южнее дороги 0, дорога ROAD_Z, площадка остановки и тротуар 0,
    ступени, газоны, велодорожка и плитка PATH_Z, откос, нижний променад LOW_Z."""
    if y < KERB_S - KERB_W:
        return 0.0
    if y < KERB_N:
        return ROAD_Z if y > KERB_S else 0.0
    c = cyc_s(x)
    if y < c:
        if in_stop(x):
            k = int((y - (c - 2 * STEP_D)) // STEP_D) + 1 if y > c - 2 * STEP_D else 0
            return -STEP_H * k
        return 0.0 if y <= walk_n(x) else grass_z(x, y)
    yt = y_top(x)
    if y <= yt:
        return PATH_Z
    w = slope_w(x)
    if y <= yt + w:
        return PATH_Z - 0.2 * (y - yt)
    y1, y2 = yt + w, max(40.0, yt + w + 5.0)
    if y >= y2:
        return LOW_Z
    return PATH_Z - 0.2 * w + (LOW_Z - PATH_Z + 0.2 * w) * (y - y1) / (y2 - y1)


# ---------------------------------------------------------------- якоря
BUS_SIDE_GAP = 0.35
ANCHORS = {
    "pavilion": (0.0, 0.0, 0.0),                       # центр павильона, уровень тротуара
    "pavilion_size": (6.0, 1.6, 2.62),                 # длина по X, глубина по Y, высота
    "kerb_line": ((-20.0, KERB_N, 0.0), (20.0, KERB_N, 0.0)),   # грань бордюра у остановки
    "road_z": ROAD_Z,
    "bus_dir": (-1.0, 0.0, 0.0),                       # автобус едет на запад, двери на +Y
    "bus_side_y": KERB_N - BUS_SIDE_GAP,               # правый борт стоящего автобуса
    "bus_door": (-3.2, KERB_N - BUS_SIDE_GAP, ROAD_Z), # где встаёт передняя дверь (на дороге)
    "bus_lane_y": KERB_N - LANE_W / 2,                 # ось крайней полосы
    "hero_spot": (-3.2, KERB_N + 1.0, 0.0),            # место героя в толпе, напротив двери
    "crossing": (64.0, KERB_N + 0.8, 0.0),             # северный конец перехода: отсюда идёт герой
    "crossing_south": (64.0, KERB_S - 0.8, 0.0),
    "hero_path": ((64.0, KERB_N + 0.8, 0.0), (12.0, KERB_N + 1.2, 0.0), (-3.2, KERB_N + 1.0, 0.0)),
    "sky_point": (0.0, -1.0, 60.0),                    # точка над остановкой для взгляда вверх
    "lamp_near": (-14.0, KERB_N + 0.75, 10.6),         # ближайший фонарь (голова над дорогой)
    "path_z": PATH_Z,                                  # уровень велодорожки и красной плитки
    "stop_platform": (STOP_ZONE[0], STOP_ZONE[1]),     # площадка-постамент остановки по X (уровень 0)
    "steps": (STEP_H, STEP_D),                         # две ступени с площадки вниз к велодорожке
    "sign": (SIGN_XY[0], SIGN_XY[1], 0.0),             # столб знака остановки (на газоне)
    "facade_centre": (5.5, -30.84, 7.0),               # середина дома напротив
    "ships": (-150.0, 69.0, WATER_Z),
    "cameras": {
        "01_plitka": {"loc": (26.0, block_s(26.0) - 1.5, PATH_Z + 0.7), "look": (-8.0, 5.0, 1.9), "lens": 24.0},
        "02_bordyur": {"loc": (9.5, KERB_N - 0.35, 1.25), "look": (-1.0, 0.1, 1.45), "lens": 26.0},
        "03_fasad": {"loc": (4.0, KERB_N + 0.9, 1.6), "look": (5.5, -30.84, 8.6), "lens": 18.0},
        "04_nebo": {"loc": (-9.0, KERB_N + 0.4, 1.5), "look": (-12.0, KERB_N - 0.9, 30.0), "lens": 18.0},
        "05_teplohody": {"loc": (-62.0, 36.0, -0.9), "look": (-150.0, 72.0, WATER_Z + 8.0), "lens": 32.0},
        # проверочные ракурсы как в сценах (street.py): S1a — середина пролёта, S2a — от бордюра
        "06_S1a": {"loc": (18.7, block_s(18.7) - 1.75, 0.49), "look": (-10.0, 4.6, 1.65), "lens": 24.0},
        "07_S2a": {"loc": (-7.8, KERB_N - 0.52, ROAD_Z + 0.24), "look": (6.0, KERB_N - 1.05, 1.17), "lens": 19.0},
        "08_obshiy": {"loc": (30.0, KERB_N - 6.0, 4.5), "look": (0.0, 1.0, 0.5), "lens": 22.0},
        "09_gazon": {"loc": (16.0, KERB_N + 0.6, 1.3), "look": (8.5, 0.6, 0.2), "lens": 24.0},
        "10_postament": {"loc": (-6.5, 5.2, 1.1), "look": (-1.0, 0.6, 0.6), "lens": 22.0},
        "12_pano": {"loc": (4.0, -6.5, 2.3), "look": (-1000.0, 30.0, 2.3), "lens": 12.0},
        "13_tele": {"loc": (-10.0, -3.0, 1.4), "look": (-1550.0, 900.0, 25.0), "lens": 50.0},
        "14_val_sverhu": {"loc": (15.0, KERB_N - 2.6, 1.4), "look": (15.5, KERB_N + 0.4, ROAD_Z), "lens": 22.0},
        "11_val": {"loc": (12.0, KERB_N - 1.3, ROAD_Z + 0.45), "look": (19.0, KERB_N + 0.1, ROAD_Z + 0.05), "lens": 24.0},
    },
}


# что собрали — для snow.py (заполняется в build)
BLOCK_TOPS = []          # (x0, x1, y0, y1, z) верх бетонных блоков парапета
POLES = []               # (x, y, радиус, вид) столбы, урны, деревья — вокруг них груды снега
PAVILION_ROOF = []       # x0, x1, y0, y1, z — верх крыши павильона
URNS = ((4.1, 0.35), (-4.4, 0.45))
ERRORS = []              # ошибки необязательных частей (снег, landmarks, traffic) — сборка идёт дальше


def _shadow_res(ld, res):
    """Предел разрешения тени (м): чем крупнее, тем меньше страниц в пуле теней Eevee."""
    try:
        ld.shadow_maximum_resolution = res
    except AttributeError:
        pass


# ---------------------------------------------------------------- сборщик сеток
class Mesh:
    """Копит вершины и грани, потом делает объект с UV в метрах (кубическая проекция)."""

    def __init__(self):
        self.v, self.f = [], []

    def quad(self, a, b, c, d):
        n = len(self.v)
        self.v += [a, b, c, d]
        self.f.append((n, n + 1, n + 2, n + 3))

    def hexa(self, p, flip=False):
        """8 точек: низ по кругу, затем верх над ними."""
        n = len(self.v)
        self.v += list(p)
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        for f in faces:
            f = tuple(reversed(f)) if flip else f
            self.f.append(tuple(n + i for i in f))

    def box(self, x0, x1, y0, y1, z0, z1):
        self.hexa([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                   (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])

    def prism(self, poly, z0, z1, top=True, bottom=False):
        poly = [tuple(p[:2]) for p in poly]
        if poly[0] == poly[-1]:
            poly = poly[:-1]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
        if area < 0:
            poly.reverse()
        n, k = len(self.v), len(poly)
        self.v += [(x, y, z0) for x, y in poly] + [(x, y, z1) for x, y in poly]
        for i in range(k):
            j = (i + 1) % k
            self.f.append((n + i, n + j, n + k + j, n + k + i))
        if top:
            self.f.append(tuple(n + k + i for i in range(k)))
        if bottom:
            self.f.append(tuple(n + i for i in reversed(range(k))))

    def tube(self, p0, p1, r0, r1, n=6, caps=True):
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0).normalized()
        side = ax.cross(Vector((0, 0, 1)))
        if side.length < 1e-4:
            side = Vector((1, 0, 0))
        side.normalize()
        up = side.cross(ax)
        base = len(self.v)
        for p, r in ((p0, r0), (p1, r1)):
            for i in range(n):
                a = 2 * math.pi * i / n
                self.v.append(tuple(p + side * math.cos(a) * r + up * math.sin(a) * r))
        for i in range(n):
            j = (i + 1) % n
            self.f.append((base + i, base + n + i, base + n + j, base + j))
        if caps:
            self.f.append(tuple(base + i for i in range(n)))
            self.f.append(tuple(base + n + i for i in reversed(range(n))))

    def obj(self, name, mat, c, bevel=0.0, smooth=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        uv = me.uv_layers.new(name="UV")
        for poly in me.polygons:
            nx, ny, nz = (abs(a) for a in poly.normal)
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                if nz >= 0.6:
                    uv.data[li].uv = (co.x, co.y)
                elif nx > ny:
                    uv.data[li].uv = (co.y, co.z)
                else:
                    uv.data[li].uv = (co.x, co.z)
            poly.use_smooth = smooth
        o = bpy.data.objects.new(name, me)
        c.objects.link(o)
        if mat is not None:
            me.materials.append(mat)
        if bevel:
            b = o.modifiers.new("Фаска", "BEVEL")
            b.width, b.segments, b.limit_method = bevel, 2, "ANGLE"
        return o


class Frame:
    """Плоскость фасада: u вдоль стены, d наружу, z вверх."""

    def __init__(self, p0, p1):
        self.p0 = Vector((p0[0], p0[1], 0.0))
        d = Vector((p1[0] - p0[0], p1[1] - p0[1], 0.0))
        self.L = d.length
        self.t = d.normalized()
        self.n = Vector((self.t.y, -self.t.x, 0.0))   # наружу для контура против часовой

    def pt(self, u, d, z):
        p = self.p0 + self.t * u + self.n * d
        return (p.x, p.y, z)

    def box(self, m, u0, u1, z0, z1, d0, d1):
        m.hexa([self.pt(u0, d0, z0), self.pt(u1, d0, z0), self.pt(u1, d1, z0), self.pt(u0, d1, z0),
                self.pt(u0, d0, z1), self.pt(u1, d0, z1), self.pt(u1, d1, z1), self.pt(u0, d1, z1)], flip=True)

    def poly(self, m, uz, d0, d1):
        """Выпуклый многоугольник в плоскости фасада (против часовой, если смотреть снаружи)."""
        n, k = len(m.v), len(uz)
        m.v += [self.pt(u, d0, z) for u, z in uz] + [self.pt(u, d1, z) for u, z in uz]
        m.f.append(tuple(n + k + i for i in range(k)))
        for i in range(k):
            j = (i + 1) % k
            m.f.append((n + i, n + j, n + k + j, n + k + i))


# ---------------------------------------------------------------- материалы
_M = {}


def _lnk(nt, src, dst):
    if hasattr(src, "is_linked") or hasattr(src, "links"):
        nt.links.new(src, dst)
    elif dst.type == "RGBA":
        src = tuple(src) if isinstance(src, (tuple, list)) else (src, src, src)
        dst.default_value = src + (1.0,) * (4 - len(src))
    else:
        dst.default_value = src


def _math(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation, n.use_clamp = op, clamp
    _lnk(nt, a, n.inputs[0])
    if b is not None:
        _lnk(nt, b, n.inputs[1])
    return n.outputs[0]


def _mix(nt, fac, a, b, blend="MIX"):
    n = nt.nodes.new("ShaderNodeMixRGB")
    n.blend_type = blend
    _lnk(nt, fac, n.inputs["Fac"])
    _lnk(nt, a, n.inputs["Color1"])
    _lnk(nt, b, n.inputs["Color2"])
    return n.outputs["Color"]


def _src(sock):
    return sock.links[0].from_socket if sock.links else sock.default_value[:] if hasattr(sock.default_value, "__len__") else sock.default_value


def _bsdf(m):
    return kit.first(m.node_tree, "ShaderNodeBsdfPrincipled")


def _obj_xyz(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    return tc, sep


def _noise(nt, vec, scale, detail=3.0):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs[0]


def _snow_tex(nt, vec, size=3.0):
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / size,) * 3
    nt.links.new(vec, mp.inputs["Vector"])
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = kit.image(next((kit.POLYHAVEN / "snow_02").glob("*diff*")))
    nt.links.new(mp.outputs[0], t.inputs["Vector"])
    return t.outputs["Color"]


def flat(name, color, rough=0.6, metal=0.0, emit=None, strength=0.0, alpha=1.0):
    if name in _M:
        return _M[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = _bsdf(m)
    b.inputs["Base Color"].default_value = tuple(color) + (1.0,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = tuple(emit) + (1.0,)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    _M[name] = m
    return m


def add_snow(m, amount, scale=1.1, up_only=False, snow_rough=0.8, base=0.0):
    """Тонкий снег пятнами: шум в координатах объекта (метры). up_only — только на гранях вверх."""
    nt = m.node_tree
    b = _bsdf(m)
    tc, sep = _obj_xyz(nt)
    nz = _noise(nt, tc.outputs["Object"], scale, 7.0)
    thr = 0.5 + (0.5 - amount) * 0.6
    mask = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", nz, thr), 4.0), 0.5, clamp=True)
    mask = _math(nt, "ADD", _math(nt, "MULTIPLY", mask, 0.88 - base), base)      # тонкий снег: основа чуть просвечивает
    if up_only:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        s2 = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["Normal"], s2.inputs[0])
        up = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", s2.outputs["Z"], 0.35), 4.0, clamp=True)
        mask = _math(nt, "MULTIPLY", mask, up)
    snow = _snow_tex(nt, tc.outputs["Object"])
    col = _mix(nt, mask, _src(b.inputs["Base Color"]), snow)
    rgh = _mix(nt, mask, _src(b.inputs["Roughness"]), (snow_rough,) * 3)
    nt.links.new(col, b.inputs["Base Color"])
    nt.links.new(rgh, b.inputs["Roughness"])
    return m


def ph(name, asset, size, tint=None, snow=None, up_only=False, rough_mul=None, base=0.0):
    """Фактура Poly Haven: size — сколько метров занимает один повтор."""
    if name in _M:
        return _M[name]
    m = kit.polyhaven_material(name, asset, 1.0 / size)
    nt = m.node_tree
    b = _bsdf(m)
    if tint:
        nt.links.new(_mix(nt, 1.0, _src(b.inputs["Base Color"]), tint, "MULTIPLY"), b.inputs["Base Color"])
    if rough_mul:
        nt.links.new(_math(nt, "MULTIPLY", _src(b.inputs["Roughness"]), rough_mul), b.inputs["Roughness"])
    if snow is not None:
        add_snow(m, snow, up_only=up_only, base=base)
    _M[name] = m
    return m


def pavers_material(name, y_s, y_n, shifted, amount=0.5, gray=False):
    """Плитка под утоптанным снегом. Мокрая плитка блестит в середине полосы (там ходят),
    к краям — плотный утоптанный снег, в швах снег, местами серая каша.
    y_s, y_n — южный и северный край полосы; shifted — полоса расходится с дорогой (см. shift)."""
    if name in _M:
        return _M[name]
    m = kit.polyhaven_material(name, "red_brick_pavers", 1.0 / 3.6)     # кирпич в фактуре ≈ 10×20 см
    nt = m.node_tree
    b = _bsdf(m)
    tc, sep = _obj_xyz(nt)
    y = sep.outputs["Y"]
    if shifted:
        y = _math(nt, "SUBTRACT", y, _math(nt, "MULTIPLY", _math(nt, "MAXIMUM", _math(nt, "ADD", sep.outputs["X"], 8.0), 0.0), 0.054))
    w = y_n - y_s
    de = _math(nt, "MINIMUM", _math(nt, "SUBTRACT", y, y_s), _math(nt, "SUBTRACT", y_n, y))
    # вытянутый вдоль хода шум: натоптанные дорожки
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.18, 1.0, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    lane_n = _noise(nt, mp.outputs[0], 1.2, 4.0)
    big = _noise(nt, tc.outputs["Object"], 0.35, 3.0)
    fine = _noise(nt, tc.outputs["Object"], 7.0, 3.0)
    wob = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", big, 0.5), 0.9)
    edge = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", _math(nt, "SUBTRACT", de, _math(nt, "MULTIPLY", wob, 0.6)), 0.12 * w + 0.12), clamp=True)
    edge = _math(nt, "POWER", edge, 0.6)
    # утоптанный снег: слой с прорехами, реже в середине полосы
    thr = 0.5 + (0.5 - amount) * 0.5
    trod = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _math(nt, "ADD", _math(nt, "MULTIPLY", lane_n, 0.7), _math(nt, "MULTIPLY", fine, 0.3)), thr), 7.0), 0.5, clamp=True)
    mid = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", de, 0.5 * w), clamp=True)                      # 0 в середине
    trod = _math(nt, "MULTIPLY", trod, _math(nt, "ADD", _math(nt, "MULTIPLY", mid, 0.6), 0.4))
    diff = _src(b.inputs["Base Color"])
    rgb = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(diff, rgb.inputs[0])
    joint = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 0.155, rgb.outputs["X"]), 30.0, clamp=True)        # шов менее красный
    joint = _math(nt, "MULTIPLY", joint, 0.75)
    snow_m = _math(nt, "MAXIMUM", _math(nt, "MAXIMUM", edge, trod), joint)
    # серая каша — на границе снега и мокрой плитки
    slush = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", snow_m, 2.0), 1.0))), 0.8)
    if gray:
        brick = _mix(nt, 1.0, diff, (0.5, 0.5, 0.52), "MULTIPLY")
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.08
        nt.links.new(brick, hsv.inputs["Color"])
        brick = hsv.outputs["Color"]
    else:
        brick = _mix(nt, 1.0, diff, (0.5, 0.42, 0.42), "MULTIPLY")          # мокрая плитка темнее
    brick = _mix(nt, slush, brick, (0.13, 0.125, 0.12))
    snow_c = _mix(nt, 1.0, _snow_tex(nt, tc.outputs["Object"]), (0.78, 0.8, 0.86), "MULTIPLY")      # утоптанный — серее
    snow_c = _mix(nt, _math(nt, "MULTIPLY", trod, 0.5), snow_c, (0.42, 0.42, 0.45))
    nt.links.new(_mix(nt, _math(nt, "MULTIPLY", snow_m, 0.95), brick, snow_c), b.inputs["Base Color"])
    wet = _math(nt, "MULTIPLY", _src(b.inputs["Roughness"]), 0.32)
    nt.links.new(_mix(nt, snow_m, _mix(nt, slush, wet, (0.12,) * 3), (0.62,) * 3), b.inputs["Roughness"])
    _M[name] = m
    return m


def road_material():
    """Мокрый асфальт: тёмный, гладкий, со слякотью у бордюров и между колеями."""
    if "Асфальт мокрый" in _M:
        return _M["Асфальт мокрый"]
    m = kit.polyhaven_material("Асфальт мокрый", "asphalt_snow", 1.0 / 4.0)
    nt = m.node_tree
    b = _bsdf(m)
    tc, sep = _obj_xyz(nt)
    y = sep.outputs["Y"]
    d = _math(nt, "MINIMUM", _math(nt, "SUBTRACT", KERB_N, y), _math(nt, "SUBTRACT", y, KERB_S))
    band = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", d, 1.1), clamp=True)                 # каша у бордюров
    u = _math(nt, "FRACT", _math(nt, "DIVIDE", _math(nt, "SUBTRACT", y, KERB_S), LANE_W))
    dr = _math(nt, "MINIMUM", _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", u, 0.27)), _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", u, 0.73)))
    between = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", dr, 0.115), 12.0, clamp=True)        # 0 в колее, 1 между колеями
    base = _math(nt, "MAXIMUM", _math(nt, "MULTIPLY", band, 1.25), _math(nt, "MULTIPLY", between, 0.72))
    mpn = nt.nodes.new("ShaderNodeMapping")
    mpn.inputs["Scale"].default_value = (0.3, 1.5, 1.0)                                        # каша вытянута вдоль движения
    nt.links.new(tc.outputs["Object"], mpn.inputs["Vector"])
    n1 = _noise(nt, mpn.outputs[0], 1.0, 6.0)
    mask = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _math(nt, "ADD", base, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", n1, 0.5), 2.2)), 0.5), 5.0, clamp=True)
    # слякоть: следы шин вдоль X, без бурого оттенка
    sw = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(_math(nt, "MULTIPLY", y, 1 / 2.6), sw.inputs[0])
    nt.links.new(_math(nt, "MULTIPLY", sep.outputs["X"], 1 / 2.6), sw.inputs[1])
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = kit.image(next((kit.POLYHAVEN / "snow_05").glob("*diff*")))
    nt.links.new(sw.outputs[0], t.inputs["Vector"])
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.25
    hsv.inputs["Value"].default_value = 0.5
    nt.links.new(t.outputs["Color"], hsv.inputs["Color"])
    wet = _mix(nt, 1.0, _src(b.inputs["Base Color"]), (0.3, 0.31, 0.34), "MULTIPLY")
    nt.links.new(_mix(nt, mask, wet, hsv.outputs["Color"]), b.inputs["Base Color"])
    puddle = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _noise(nt, tc.outputs["Object"], 0.18, 2.0), 0.45), 4.0, clamp=True)
    wet_r = _mix(nt, puddle, _math(nt, "MULTIPLY", _src(b.inputs["Roughness"]), 0.42), (0.06,) * 3)
    nt.links.new(_mix(nt, mask, wet_r, (0.7,) * 3), b.inputs["Roughness"])
    b.inputs["Normal"].links[0].from_node.inputs["Strength"].default_value = 0.6
    _zigzag_paint(nt, b, tc, sep)
    _M[m.name] = m
    return m


ZIGZAG = (-17.0, 15.0, KERB_N - 1.32, KERB_N - 0.32)      # x0, x1, y низа и верха зигзага


def _zigzag_paint(nt, b, tc, sep):
    """Жёлтый зигзаг автобусного кармана — краска в материале асфальта (толщина ноль):
    линия 15 см, стёрта колёсами и припорошена снегом."""
    x0, x1, ya, yb = ZIGZAG[0], ZIGZAG[1], ZIGZAG[2], ZIGZAG[3]
    x, y = sep.outputs["X"], sep.outputs["Y"]
    tri = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", _math(nt, "FRACT", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", x, x0), 0.5)), 2.0), 1.0))
    yz = _math(nt, "ADD", _math(nt, "MULTIPLY", tri, yb - ya), ya)
    d = _math(nt, "MULTIPLY", _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", y, yz)), 0.7071)
    line = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", d, 0.066), 90.0), clamp=True)
    inside = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", x, x0 - 0.05), _math(nt, "LESS_THAN", x, x1 + 0.05))
    inside = _math(nt, "MULTIPLY", inside, _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", y, ya - 0.1), _math(nt, "LESS_THAN", y, yb + 0.1)))
    wear = _noise(nt, tc.outputs["Object"], 3.5, 6.0)
    chips = _noise(nt, tc.outputs["Object"], 28.0, 2.0)
    keep = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _math(nt, "ADD", _math(nt, "MULTIPLY", wear, 0.7), _math(nt, "MULTIPLY", chips, 0.3)), 0.36), 5.0), 0.5, clamp=True)
    paint = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", line, inside), _math(nt, "ADD", _math(nt, "MULTIPLY", keep, 0.75), 0.15))
    col = b.inputs["Base Color"].links[0].from_socket
    dust = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _noise(nt, tc.outputs["Object"], 1.1, 4.0), 0.45), 1.2, clamp=True)
    yel = _mix(nt, dust, (0.5, 0.27, 0.01), (0.45, 0.43, 0.4))                                         # пятна снежной пыли
    nt.links.new(_mix(nt, paint, col, yel), b.inputs["Base Color"])
    r = b.inputs["Roughness"].links[0].from_socket
    nt.links.new(_mix(nt, paint, r, (0.5,) * 3), b.inputs["Roughness"])


def kerb_material():
    """Бордюр: белый и чёрный блоки по метру, через один."""
    if "Бордюр" in _M:
        return _M["Бордюр"]
    m = kit.polyhaven_material("Бордюр", "rough_concrete", 1.0 / 1.5)
    nt = m.node_tree
    b = _bsdf(m)
    tc, sep = _obj_xyz(nt)
    par = _math(nt, "FLOOR", _math(nt, "MULTIPLY", _math(nt, "FRACT", _math(nt, "MULTIPLY", sep.outputs["X"], 0.5)), 2.0))
    paint = _mix(nt, par, (0.035, 0.035, 0.04), (0.72, 0.72, 0.7))
    dirt = _noise(nt, tc.outputs["Object"], 2.2, 4.0)
    col = _mix(nt, _math(nt, "MULTIPLY", dirt, 0.25), paint, _src(b.inputs["Base Color"]))
    nt.links.new(col, b.inputs["Base Color"])
    add_snow(m, 0.3, scale=1.4, up_only=True)
    _M[m.name] = m
    return m


def wall_material(name, asset, tint, bay=3.3, level=4.0, lit=0.3, strength=1.2, glass=(0.02, 0.03, 0.05)):
    """Стена с окнами в шейдере: сетка по UV в метрах, часть окон светится."""
    if name in _M:
        return _M[name]
    m = kit.polyhaven_material(name, asset, 1.0 / 3.0)
    nt = m.node_tree
    b = _bsdf(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    a = _math(nt, "DIVIDE", sep.outputs["X"], bay)
    bz = _math(nt, "DIVIDE", sep.outputs["Y"], level)
    fa = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "FRACT", a), 0.5))
    fb = _math(nt, "FRACT", bz)

    def rect(wx, z0, z1):
        r = _math(nt, "LESS_THAN", fa, wx)
        r = _math(nt, "MULTIPLY", r, _math(nt, "GREATER_THAN", fb, z0))
        return _math(nt, "MULTIPLY", r, _math(nt, "LESS_THAN", fb, z1))

    win = rect(0.19, 0.28, 0.78)
    trim = rect(0.23, 0.24, 0.83)
    cell = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(_math(nt, "FLOOR", a), cell.inputs[0])
    nt.links.new(_math(nt, "FLOOR", bz), cell.inputs[1])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    nt.links.new(cell.outputs[0], wn.inputs["Vector"])
    on = _math(nt, "MULTIPLY", win, _math(nt, "LESS_THAN", wn.outputs["Value"], lit))
    wallc = _src(b.inputs["Base Color"])
    if tint:
        wallc = _mix(nt, 1.0, wallc, tint, "MULTIPLY")
    col = _mix(nt, trim, wallc, (0.62, 0.62, 0.6))
    col = _mix(nt, win, col, glass)
    nt.links.new(col, b.inputs["Base Color"])
    nt.links.new(_mix(nt, win, _src(b.inputs["Roughness"]), (0.12,) * 3), b.inputs["Roughness"])
    sepc = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(wn.outputs["Color"], sepc.inputs[0])
    nt.links.new(_mix(nt, sepc.outputs["X"], (1.0, 0.62, 0.3), (1.0, 0.86, 0.66)), b.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", on, strength), b.inputs["Emission Strength"])
    _M[name] = m
    return m


def shop_material():
    """Витрина: тёплый свет пятнами, будто за стеклом что-то стоит."""
    m = flat("Витрина светится", (0.02, 0.02, 0.02), rough=0.1)
    nt = m.node_tree
    b = _bsdf(m)
    tc, sep = _obj_xyz(nt)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.9, 0.9, 0.5)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = _noise(nt, mp.outputs[0], 0.7, 1.0)
    low = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", sep.outputs["Z"], 0.6), 0.8, clamp=True)   # низ витрины темнее
    nt.links.new(_mix(nt, n1, (1.0, 0.5, 0.22), (1.0, 0.78, 0.5)), b.inputs["Emission Color"])
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "ADD", _math(nt, "MULTIPLY", n1, 0.9), 0.75), _math(nt, "ADD", _math(nt, "MULTIPLY", low, 0.8), 0.2)), b.inputs["Emission Strength"])
    return m


def water_material():
    m = bpy.data.materials.new("Волга")
    m.use_nodes = True
    nt = m.node_tree
    b = _bsdf(m)
    tc, sep = _obj_xyz(nt)
    ice = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _noise(nt, tc.outputs["Object"], 0.035, 6.0), 0.56), 14.0, clamp=True)
    nt.links.new(_mix(nt, ice, (0.006, 0.01, 0.018), (0.42, 0.46, 0.52)), b.inputs["Base Color"])
    nt.links.new(_mix(nt, ice, (0.07,) * 3, (0.75,) * 3), b.inputs["Roughness"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.25, 1.2, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(_noise(nt, mp.outputs[0], 1.0, 3.0), bump.inputs["Height"])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


def glass_material():
    m = flat("Стекло павильона", (0.55, 0.62, 0.68), rough=0.04, alpha=0.16)
    b = _bsdf(m)
    nt = m.node_tree
    # у стекла край плотнее: френель в альфу
    fr = nt.nodes.new("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.45
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", fr.outputs[0], 0.55), 0.07, clamp=True), b.inputs["Alpha"])
    return m


# ---------------------------------------------------------------- части локации
def _stations(extra=()):
    xs = set(float(x) for x in range(int(X0), int(X1) + 1, 12))
    xs |= {-47.0, -27.0, -20.0, -8.0, 8.0, 11.0, 32.0, *STOP_ZONE, *extra}
    return sorted(xs)


def _clip(xs, a, b):
    return sorted({a, b} | {x for x in xs if a < x < b})


def _strip(m, xs, f0, f1, z=0.0):
    for a, b in zip(xs, xs[1:]):
        za, zb = (z(a), z(b)) if callable(z) else (z, z)
        m.quad((a, f0(a), za), (b, f0(b), zb), (b, f1(b), zb), (a, f1(a), za))


def build_ground(root):
    c = kit.coll("Земля", parent=root)
    xs = _stations()
    # дорога и город южнее
    m = Mesh()
    m.quad((X0, KERB_S, ROAD_Z), (X1, KERB_S, ROAD_Z), (X1, KERB_N, ROAD_Z), (X0, KERB_N, ROAD_Z))
    m.obj("Дорога", road_material(), c)
    m = Mesh()
    m.quad((X0 - 80, -460, ROAD_Z - 0.01), (X1 + 80, -460, ROAD_Z - 0.01), (X1 + 80, KERB_S, ROAD_Z - 0.01), (X0 - 80, KERB_S, ROAD_Z - 0.01))
    m.obj("Асфальт города", ph("Асфальт переулков", "asphalt_snow", 4.0, tint=(0.5, 0.5, 0.54), snow=0.45), c)

    # бордюры
    m = Mesh()
    m.box(X0, X1, KERB_N, KERB_N + KERB_W, ROAD_Z - 0.3, 0.0)
    cuts = [X0] + [v for s in SIDE_STREETS for v in s] + [X1]
    blocks = list(zip(cuts[0::2], cuts[1::2]))
    for a, b in blocks:
        m.box(a, b, KERB_S - KERB_W, KERB_S, ROAD_Z - 0.3, 0.0)
        for xk, sgn in ((a, 1), (b, -1)):       # бордюр уходит в переулок
            if abs(xk) < X1:
                m.box(min(xk, xk + sgn * KERB_W), max(xk, xk + sgn * KERB_W), -120, KERB_S - KERB_W, ROAD_Z - 0.3, 0.0)
    m.obj("Бордюры", kerb_material(), c)

    # тротуары: площадка остановки (плитка), тротуар у дороги восточнее и западнее (асфальт), южные кварталы
    walk = ph("Тротуар", "asphalt_snow", 3.0, tint=(0.8, 0.8, 0.84), snow=0.5)
    s0, s1 = STOP_ZONE
    m, side, south = Mesh(), Mesh(), Mesh()
    _strip(m, _clip(xs, s0, s1), lambda x: KERB_N + KERB_W, walk_n)
    _strip(side, _clip(xs, s1, X1), lambda x: KERB_N + KERB_W, walk_n)
    _strip(side, _clip(xs, X0, s0), lambda x: KERB_N + KERB_W, walk_n)
    for a, b in blocks:
        a2 = a if a == X0 else a + KERB_W
        b2 = b if b == X1 else b - KERB_W
        south.quad((a2, -120, 0.0), (b2, -120, 0.0), (b2, KERB_S - KERB_W, 0.0), (a2, KERB_S - KERB_W, 0.0))
    m.obj("Тротуар остановки", pavers_material("Плитка тротуара", KERB_N + KERB_W, 1.6, False, amount=0.42, gray=True), c)
    side.obj("Тротуар у дороги", walk, c)
    south.obj("Тротуары южные", walk, c)

    # постамент: две ступени с площадки вниз к велодорожке, торцы площадки у газонов
    gran = ph("Гранит ступеней", "rough_concrete", 1.2, tint=(0.42, 0.41, 0.42), snow=0.45, up_only=True, base=0.1)
    m = Mesh()
    sx = _clip(xs, s0, s1)
    for k in (1, 2):
        f0 = lambda x, k=k: cyc_s(x) - (3 - k) * STEP_D          # noqa: E731
        f1 = lambda x, k=k: cyc_s(x) - (2 - k) * STEP_D          # noqa: E731
        zt = -STEP_H * k
        _strip(m, sx, f0, f1, zt)                                  # проступь
        for a, b in zip(sx, sx[1:]):                               # подступенок
            m.quad((a, f0(a), zt + STEP_H), (b, f0(b), zt + STEP_H), (b, f0(b), zt), (a, f0(a), zt))
        for x, sg in ((s0, -1), (s1, 1)):                          # торцы ступеней
            m.quad((x, f0(x), PATH_Z - 0.05), (x, f1(x), PATH_Z - 0.05), (x, f1(x), zt), (x, f0(x), zt))
    for a, b in zip(sx, sx[1:]):                                   # нижний подступенок до велодорожки
        m.quad((a, cyc_s(a), PATH_Z + STEP_H), (b, cyc_s(b), PATH_Z + STEP_H), (b, cyc_s(b), PATH_Z - 0.02), (a, cyc_s(a), PATH_Z - 0.02))
    # торцы площадки — гранитный борт вдоль кромки газона
    for x, sg in ((s0, -1), (s1, 1)):
        y0, y1 = (WALK_W if sg < 0 else WALK_E), cyc_s(x) - 2 * STEP_D
        m.box(min(x, x + sg * 0.14), max(x, x + sg * 0.14), y0, y1, PATH_Z - 0.1, 0.03)
    # бортовой камень вдоль газонов: у тротуара и у велодорожки
    for xa, xb in ((s1 + 0.14, 160.0), (-160.0, s0 - 0.14)):
        gx = _clip(xs, xa, xb)
        for a, b in zip(gx, gx[1:]):
            m.box(a, b, walk_n(a), walk_n(a) + 0.08, -0.15, 0.03)
            y = cyc_s(a)
            m.hexa([(a, y - 0.08, PATH_Z - 0.15), (b, cyc_s(b) - 0.08, PATH_Z - 0.15), (b, cyc_s(b), PATH_Z - 0.15), (a, y, PATH_Z - 0.15),
                    (a, y - 0.08, PATH_Z + 0.04), (b, cyc_s(b) - 0.08, PATH_Z + 0.04), (b, cyc_s(b), PATH_Z + 0.04), (a, y, PATH_Z + 0.04)])
    m.obj("Ступени и борта", gran, c, bevel=0.012)

    grass = flat("Газон под снегом", (0.05, 0.045, 0.03), rough=0.9)
    add_snow(grass, 0.86, scale=0.5)
    m = Mesh()
    for xa, xb in ((s1, X1), (X0, s0)):
        gx = _clip(xs, xa, xb)
        for a, b in zip(gx, gx[1:]):
            for k in range(4):
                def p(x, kk):
                    yy = walk_n(x) + (cyc_s(x) - walk_n(x)) * kk / 4.0
                    return (x, yy, grass_z(x, yy))
                m.quad(p(a, k), p(b, k), p(b, k + 1), p(a, k + 1))
    # откос к нижнему променаду
    for a, b in zip(xs, xs[1:]):
        if STEPS[0] <= a and b <= STEPS[1]:
            continue
        for k in range(3):
            def p(x, kk):
                yy = y_top(x) + slope_w(x) * kk / 3.0
                return (x, yy, PATH_Z - 0.2 * (yy - y_top(x)))
            m.quad(p(a, k), p(b, k), p(b, k + 1), p(a, k + 1))
    m.obj("Газон", grass, c)

    # велодорожка, плитка, полоса под блоками — на две ступени ниже площадки
    m = Mesh()
    _strip(m, xs, cyc_s, tile_s, PATH_Z)
    m.obj("Велодорожка", ph("Асфальт велодорожки", "asphalt_snow", 3.0, tint=(0.4, 0.4, 0.43), snow=0.3), c)
    m = Mesh()
    _strip(m, xs, tile_s, block_s, PATH_Z)
    m.obj("Плитка", pavers_material("Плитка красная", 1.6 + CYC_W, 1.6 + CYC_W + TILE_W, True, amount=0.3), c)
    m = Mesh()
    _strip(m, xs, block_s, y_top, PATH_Z)
    m.obj("Бровка", ph("Бетон бровки", "rough_concrete", 2.0, tint=(0.6, 0.6, 0.62), snow=0.6), c)

    # разметка велодорожки
    m = Mesh()
    zp = PATH_Z + 0.003
    for a, b in zip(xs, xs[1:]):
        for off in (0.12, CYC_W - 0.22):
            m.quad((a, cyc_s(a) + off, zp), (b, cyc_s(b) + off, zp), (b, cyc_s(b) + off + 0.1, zp), (a, cyc_s(a) + off + 0.1, zp))
    x = X0
    while x < X1:
        y0 = cyc_s(x) + CYC_W / 2 - 0.05
        y1 = cyc_s(x + 1.5) + CYC_W / 2 - 0.05
        m.quad((x, y0, zp), (x + 1.5, y1, zp), (x + 1.5, y1 + 0.1, zp), (x, y0 + 0.1, zp))
        x += 4.5
    paint = flat("Разметка белая", (0.55, 0.55, 0.55), rough=0.55)
    add_snow(paint, 0.4, scale=0.6)
    m.obj("Разметка велодорожки", paint, c)

    # нижний променад до кромки воды
    m = Mesh()
    for a, b in zip(xs, xs[1:]):
        def row(x):
            y1 = y_top(x) + slope_w(x)
            y2 = max(40.0, y1 + 5.0)
            ys = quay_y(x)
            return [(x, y1, PATH_Z - 0.2 * slope_w(x)), (x, y2, LOW_Z), (x, ys, LOW_Z)]
        ra, rb = row(a), row(b)
        for k in range(2):
            m.quad(ra[k], rb[k], rb[k + 1], ra[k + 1])
        m.quad(ra[2], rb[2], (b, rb[2][1], WATER_Z - 1.5), (a, ra[2][1], WATER_Z - 1.5))      # стенка набережной
    m.obj("Нижний променад", ph("Плитка променада", "rough_concrete", 2.5, tint=(0.52, 0.52, 0.56), snow=0.62), c)

    # лестница-амфитеатр и её щёки
    m = Mesh()
    for i in range(16):
        y0 = y_top(-37) + i * 0.75
        m.box(STEPS[0] + 0.2, STEPS[1] - 0.2, y0, y0 + 0.75, -3.2, PATH_Z - (i + 1) * 0.15)
    for xa in (STEPS[0] - 0.2, STEPS[1] - 0.2):
        ya, yb = y_top(-37) - 0.0, y_top(-37) + 12.0
        m.hexa([(xa, ya, -3.2), (xa + 0.4, ya, -3.2), (xa + 0.4, yb, -3.2), (xa, yb, -3.2),
                (xa, ya, PATH_Z + 0.28), (xa + 0.4, ya, PATH_Z + 0.28), (xa + 0.4, yb, PATH_Z - 2.12), (xa, yb, PATH_Z - 2.12)])
    m.obj("Лестница", ph("Бетон лестницы", "rough_concrete", 2.0, tint=(0.62, 0.62, 0.65), snow=0.55, up_only=True), c)


def build_markings(root):
    c = kit.coll("Дорога", parent=root)
    z = ROAD_Z + 0.003                           # краска: на 3 мм над асфальтом, только чтобы не мерцала
    white = Mesh()
    cross = (60.8, 67.2)

    def seg(m, xa, xb, y, w=0.12):
        m.quad((xa, y - w / 2, z), (xb, y - w / 2, z), (xb, y + w / 2, z), (xa, y + w / 2, z))

    for k in (1, 2, 4, 5):
        y = KERB_S + k * LANE_W
        x = -300.0
        while x < 300:
            if not (cross[0] - 4 < x < cross[1] + 1):
                seg(white, x, x + 3.0, y)
            x += 9.0
    for off in (-0.13, 0.13):
        seg(white, -300, cross[0] - 1.5, ROAD_C + off)
        seg(white, cross[1] + 1.5, 300, ROAD_C + off)
    y = KERB_S + 0.6
    while y < KERB_N - 0.9:                      # зебра
        white.quad((cross[0] + 0.9, y, z), (cross[1] - 0.9, y, z), (cross[1] - 0.9, y + 0.4, z), (cross[0] + 0.9, y + 0.4, z))
        y += 0.8
    seg(white, cross[1] + 1.0, cross[1] + 1.4, (ROAD_C + KERB_N) / 2, w=KERB_N - ROAD_C - 0.6)   # стоп-линии
    seg(white, cross[0] - 1.4, cross[0] - 1.0, (ROAD_C + KERB_S) / 2, w=ROAD_C - KERB_S - 0.6)
    wm = flat("Разметка дорожная", (0.5, 0.5, 0.5), rough=0.4)
    add_snow(wm, 0.3, scale=0.7)
    white.obj("Разметка", wm, c)
    # жёлтый зигзаг остановки — краска в материале асфальта (road_material → _zigzag_paint)


def build_blocks(root):
    c = kit.coll("Набережная", parent=root)
    blocks = Mesh()
    x = -210.0
    pattern = [2.4, 0.6, 0.6]
    i = 0
    while x < 210:
        L = pattern[i % 3]
        i += 1
        if not (STEPS[0] - 1.0 < x + L and x < STEPS[1] + 1.0):
            y = block_s(x + L / 2) + 0.04
            blocks.box(x, x + L, y, y + 0.52, PATH_Z - 0.05, PATH_Z + 0.46)
            BLOCK_TOPS.append((x, x + L, y, y + 0.52, PATH_Z + 0.46))      # шапки снега — snow.py
        x += L + 0.55
    blocks.obj("Блоки газона", ph("Бетон блоков", "rough_concrete", 0.9, tint=(0.82, 0.84, 0.88), snow=0.25, up_only=True), c, bevel=0.025)


def build_pavilion(root):
    c = kit.coll("Остановка", parent=root)
    dark = flat("Металл тёмный", (0.03, 0.032, 0.036), rough=0.42, metal=0.7)
    frame, glass, wood, box, sign, grey = Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh()
    L, D, H = 3.0, 0.8, 2.5
    for x in (-L, -1.0, 1.0, L):                              # задние стойки
        frame.box(x - 0.04, x + 0.04, D - 0.08, D, 0.0, H)
    for x in (L,):                                            # передняя стойка у стеклянного торца
        frame.box(x - 0.04, x + 0.04, -D, -D + 0.08, 0.0, H)
    for z0 in (0.22, 2.28):                                   # ригели задней стенки и торца
        frame.box(-L, L, D - 0.07, D - 0.01, z0, z0 + 0.06)
        frame.box(L - 0.035, L + 0.035, -D, D, z0, z0 + 0.06)
    frame.box(-L - 0.25, L + 0.25, -D - 0.55, D + 0.15, H, H + 0.12)          # крыша-козырёк
    frame.box(-L - 0.25, L + 0.25, -D - 0.55, -D - 0.49, H - 0.06, H)         # фартук спереди
    for a, b in ((-L + 0.04, -1.04), (-0.96, 0.96), (1.04, L - 0.04)):         # стёкла
        glass.box(a, b, D - 0.046, D - 0.034, 0.28, 2.28)
    glass.box(L - 0.006, L + 0.006, -D + 0.08, D - 0.08, 0.28, 2.28)
    PAVILION_ROOF[:] = [-L - 0.25, L + 0.25, -D - 0.55, D + 0.15, H + 0.12]   # снег на крыше — snow.py
    # скамья
    wood.box(-1.9, 1.9, 0.2, 0.62, 0.44, 0.49)
    for x in (-1.6, 0.0, 1.6):
        frame.box(x - 0.03, x + 0.03, 0.24, 0.58, 0.0, 0.44)
    # световой короб на западном торце
    bx = -L - 0.02
    frame.box(bx - 0.11, bx + 0.11, -0.72, 0.72, 0.0, 0.24)
    frame.box(bx - 0.11, bx + 0.11, -0.72, 0.72, 2.2, 2.34)
    for y0 in (-0.72, 0.66):
        frame.box(bx - 0.11, bx + 0.11, y0, y0 + 0.06, 0.24, 2.2)
    box.box(bx - 0.09, bx + 0.09, -0.66, 0.66, 0.24, 2.2)
    # урны
    for ux, uy in URNS:
        frame.tube((ux, uy, 0.12), (ux, uy, 0.72), 0.19, 0.21, n=12)
        frame.tube((ux, uy, 0.0), (ux, uy, 0.12), 0.05, 0.05, n=6)
        frame.tube((ux, uy, 0.68), (ux, uy, 0.74), 0.215, 0.215, n=12)            # ободок
        POLES.append((ux, uy, 0.2, "urn"))
    # столб со знаком «место остановки автобуса» (5.16): на газоне у края тротуара, лицом к потоку (+X)
    sx, sy = SIGN_XY
    gz0 = ground_z(sx, sy)
    white, pict = Mesh(), Mesh()
    grey.tube((sx, sy, gz0 - 0.3), (sx, sy, gz0 + 3.05), 0.038, 0.038, n=10)
    grey.tube((sx, sy, gz0 + 3.05), (sx, sy, gz0 + 3.08), 0.045, 0.02, n=10)
    zc, hs = gz0 + 2.62, 0.3                                     # центр и полуразмер знака 60×60 см
    sign.box(sx + 0.052, sx + 0.06, sy - hs, sy + hs, zc - hs, zc + hs)
    grey.box(sx + 0.04, sx + 0.052, sy - hs, sy + hs, zc - hs, zc + hs)          # оборот знака — серый металл
    grey.box(sx + 0.0, sx + 0.04, sy - 0.05, sy + 0.05, zc - hs + 0.06, zc + hs - 0.06)   # хомуты
    fx = sx + 0.06
    white.box(fx, fx + 0.004, sy - 0.24, sy + 0.24, zc - 0.24, zc + 0.24)                # белое поле
    # пиктограмма автобуса: кузов, ряд окон, колёса
    px = fx + 0.004
    pict.box(px, px + 0.004, sy - 0.17, sy + 0.17, zc - 0.1, zc + 0.1)
    for k in range(4):
        yy = sy - 0.15 + k * 0.075
        white.box(px + 0.004, px + 0.007, yy, yy + 0.06, zc + 0.0, zc + 0.07)
    for yy in (sy - 0.1, sy + 0.1):
        pict.tube((px, yy, zc - 0.11), (px + 0.004, yy, zc - 0.11), 0.042, 0.042, n=12)
    POLES.append((sx, sy, 0.04, "pole"))

    frame.obj("Павильон каркас", dark, c)
    glass.obj("Павильон стёкла", glass_material(), c)
    wood.obj("Скамья", flat("Дерево скамьи", (0.19, 0.11, 0.06), rough=0.6), c)
    box.obj("Световой короб", flat("Короб светится", (1, 1, 1), emit=(1.0, 0.98, 0.95), strength=4.0), c)
    sign.obj("Табличка остановки", flat("Знак синий", (0.01, 0.075, 0.42), rough=0.35, emit=(0.01, 0.06, 0.35), strength=0.12), c)
    white.obj("Знак белое поле", flat("Знак белый", (0.8, 0.8, 0.8), rough=0.35, emit=(1, 1, 1), strength=0.05), c)
    pict.obj("Знак пиктограмма", flat("Знак чёрный", (0.012, 0.012, 0.014), rough=0.4), c)
    grey.obj("Столб таблички", flat("Металл светлый", (0.5, 0.5, 0.52), rough=0.45, metal=0.6), c)

    # свет короба (в обе стороны) и подсветка под козырьком
    for sgn in (-1, 1):
        ld = bpy.data.lights.new("Короб свет", "AREA")
        ld.shape, ld.size, ld.size_y = "RECTANGLE", 1.3, 1.9
        ld.energy, ld.color = 140.0, (1.0, 0.97, 0.93)
        ld.use_shadow = True
        _shadow_res(ld, 0.01)
        o = bpy.data.objects.new("Короб свет", ld)
        c.objects.link(o)
        o.location = (bx + sgn * 0.12, 0.0, 1.22)
        o.rotation_euler = (math.radians(90), 0.0, math.radians(-90 * sgn))
    ld = bpy.data.lights.new("Козырёк свет", "AREA")
    ld.shape, ld.size, ld.size_y = "RECTANGLE", 5.0, 0.2
    ld.energy, ld.color = 45.0, (1.0, 0.95, 0.88)
    _shadow_res(ld, 0.01)
    o = bpy.data.objects.new("Козырёк свет", ld)
    c.objects.link(o)
    o.location = (0.2, 0.3, H - 0.03)


def build_crowd(root):
    """Заглушки толпы: простые фигуры, пока нет персонажей. Коллекцию «Заглушки» сцены убирают."""
    c = kit.coll("Заглушки", parent=root)
    rnd = random.Random(7)
    spots = [(-2.2, 0.35), (-1.3, 0.4), (-0.3, 0.38), (0.9, 0.36), (1.9, 0.4), (-2.6, -0.5), (-1.6, -0.9),
             (-0.6, -0.4), (0.4, -1.0), (1.4, -0.5), (2.5, -0.9), (-3.9, -1.3), (-3.2, -1.4), (3.6, -1.2),
             (-4.6, -0.6), (0.0, -1.6), (5.0, -1.0)]
    colors = [(0.03, 0.035, 0.05), (0.08, 0.05, 0.04), (0.05, 0.07, 0.11), (0.16, 0.14, 0.12), (0.2, 0.05, 0.05),
              (0.07, 0.07, 0.08)]
    groups = {}
    for i, (x, y) in enumerate(spots):
        x += rnd.uniform(-0.12, 0.12)
        h = rnd.uniform(1.58, 1.84)
        sit = y > 0.3 and abs(x) < 1.8
        m = groups.setdefault(i % len(colors), Mesh())
        if sit:
            y = 0.42
            m.tube((x, y, 0.5), (x, y, 1.05), 0.2, 0.19, n=8)
            m.box(x - 0.17, x + 0.17, y - 0.45, y, 0.4, 0.56)
            m.box(x - 0.17, x + 0.17, y - 0.5, y - 0.36, 0.0, 0.45)
            head = (x, y, 1.22)
        else:
            m.tube((x, y, 0.0), (x, y, 0.85), 0.15, 0.2, n=8)
            m.tube((x, y, 0.85), (x, y, h - 0.3), 0.2, 0.17, n=8)
            head = (x, y, h - 0.14)
        rings = [(-0.13, 0.05), (-0.09, 0.095), (-0.03, 0.118), (0.03, 0.118), (0.09, 0.095), (0.13, 0.05)]
        for (za, ra), (zb, rb) in zip(rings, rings[1:]):
            m.tube((head[0], head[1], head[2] + za), (head[0], head[1], head[2] + zb), ra, rb, n=10)
    for k, m in groups.items():
        m.obj(f"Заглушка толпы {k + 1}", flat(f"Куртка {k + 1}", colors[k], rough=0.75), c)


def _lamp_mat():
    return flat("Плафон светится", (1, 0.8, 0.5), emit=(1.0, 0.47, 0.15), strength=2.4)


def build_lamps(root):
    c = kit.coll("Фонари", parent=root)
    pole, head = Mesh(), Mesh()
    lights = []

    def street(x, y, arms, h=10.5, reach=2.2):
        pole.tube((x, y, 0.0), (x, y, h), 0.11, 0.06, n=10)
        pole.tube((x, y, 0.0), (x, y, 0.5), 0.16, 0.14, n=10)
        POLES.append((x, y, 0.16, "lamp"))
        for sgn in arms:
            pole.tube((x, y, h - 0.2), (x, y + sgn * reach, h + 0.25), 0.045, 0.04, n=6)
            yy = y + sgn * (reach + 0.25)
            pole.box(x - 0.14, x + 0.14, yy - 0.42, yy + 0.42, h + 0.2, h + 0.33)
            head.box(x - 0.11, x + 0.11, yy - 0.34, yy + 0.34, h + 0.165, h + 0.2)
            lights.append((x, yy, h + 0.1, 7000.0, 150, abs(x) < 75))

    # северная сторона: двухрожковые, шаг 36 м; южная: однорожковые в шахматном порядке
    x = -14.0 - 36 * 6
    while x < 240:
        y = KERB_N + 0.75 if x < 8 else KERB_N + 1.1
        street(x, y, (-1, 1))
        x += 36.0
    x = 4.0 - 36 * 6
    while x < 240:
        if not any(a - 1 < x < b + 1 for a, b in SIDE_STREETS):
            street(x, KERB_S - 0.75, (1,), h=9.5)
        x += 36.0
    # белые мачты вдоль плитки восточнее остановки и низкие фонари нижнего променада
    white = Mesh()
    x = 30.0
    while x < 220:
        y = block_s(x) - 0.25
        white.tube((x, y, PATH_Z), (x, y, PATH_Z + 8.0), 0.07, 0.045, n=8)
        head.tube((x, y, PATH_Z + 7.6), (x, y, PATH_Z + 8.0), 0.09, 0.09, n=8)
        lights.append((x, y, PATH_Z + 7.5, 650.0, 160, False))
        POLES.append((x, y, 0.07, "pole"))
        x += 13.0
    x = -230.0
    while x < 240:
        y = y_top(x) + slope_w(x) + 9.0
        if y < quay_y(x) - 3:
            z = ground_z(x, y)
            white.tube((x, y, z), (x, y, z + 4.2), 0.05, 0.04, n=6)
            POLES.append((x, y, 0.05, "pole"))
            head.tube((x, y, z + 4.2), (x, y, z + 4.45), 0.16, 0.1, n=8)
            lights.append((x, y, z + 4.1, 260.0, 170, False))
        x += 23.0
    # светофоры у перехода: тёмные мачты, горит красный
    sig = Mesh()
    red = Mesh()
    for x, y in ((60.2, KERB_N + 0.5), (67.8, KERB_S - 0.5)):
        pole.tube((x, y, 0.0), (x, y, 3.4), 0.05, 0.05, n=8)
        POLES.append((x, y, 0.05, "pole"))
        sig.box(x - 0.14, x + 0.14, y - 0.14, y + 0.14, 2.5, 3.35)
        for sx in (-0.145, 0.145):
            red.box(x + sx - 0.005, x + sx + 0.005, y - 0.09, y + 0.09, 3.05, 3.23)
    fixtures = [pole.obj("Опоры", flat("Металл опор", (0.09, 0.095, 0.1), rough=0.5, metal=0.6), c),
                white.obj("Мачты белые", flat("Металл белый", (0.62, 0.63, 0.65), rough=0.4, metal=0.2), c),
                head.obj("Плафоны", _lamp_mat(), c)]
    for o in fixtures:          # иначе рожки фонаря режут конус света полосами в дымке
        o.visible_shadow = False
    sig.obj("Светофоры", flat("Металл тёмный", (0.03, 0.032, 0.036)), c)
    red.obj("Светофоры красный", flat("Красный сигнал", (1, 0.05, 0.02), emit=(1.0, 0.06, 0.03), strength=12.0), c)
    for i, (x, y, z, power, angle, shadow) in enumerate(lights):
        ld = bpy.data.lights.new(f"Фонарь {i:02d}", "SPOT")
        ld.energy = power
        ld.use_temperature, ld.temperature, ld.color = True, 3000.0, (1.0, 0.97, 0.93)   # натриево-тёплый белый
        ld.spot_size, ld.spot_blend = math.radians(angle), 0.55
        ld.shadow_soft_size = 0.12
        ld.use_shadow = shadow
        _shadow_res(ld, 0.03)          # крупные тени фонарей не переполняют пул теней Eevee (иначе мерцание)
        o = bpy.data.objects.new(ld.name, ld)
        c.objects.link(o)
        o.location = (x, y, z)


def _roof(c, name, poly, z, kind, mat):
    """Крыша дома: вальмовая — вставкой контура внутрь с подъёмом, плоская — с парапетом."""
    import bmesh
    bm = bmesh.new()
    pts = [tuple(p) for p in poly[:-1]] if poly[0] == poly[-1] else [tuple(p) for p in poly]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    if area < 0:
        pts.reverse()
    f = bm.faces.new([bm.verts.new((x, y, z)) for x, y in pts])
    flat_roof = kind in ("flat", None)
    span = min(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts))
    bmesh.ops.inset_region(bm, faces=[f], thickness=0.35 if flat_roof else min(3.0, 0.3 * span),
                           depth=-0.35 if flat_roof else min(2.2, 0.22 * span), use_even_offset=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    c.objects.link(o)
    return o


FLOOR0, FLOOR = 4.6, 4.2      # высота первого и остальных этажей старых домов


def _facade(fr, levels, parts, rnd, arched=False, lit_shop=0.75, lit_win=0.3):
    """Фасад с деталями: витрины и руст первого этажа, окна с наличниками, пилястры, карниз."""
    L = fr.L
    H = FLOOR0 + FLOOR * (levels - 1) + 0.9
    nb = max(1, round((L - 1.6) / 3.3))
    w = (L - 1.6) / nb
    trim, rust, snow, dark = parts["trim"], parts["rust"], parts["snow"], parts["dark"]
    fr.box(rust, -0.1, L + 0.1, 0.0, 0.55, 0.0, 0.1)                       # цоколь
    for i in range(nb):
        uc = 0.8 + w * (i + 0.5)
        ua, ub = uc - w / 2, uc + w / 2
        door = rnd.random() < 0.18
        # первый этаж: витрина и руст
        shop = "shop" if rnd.random() < lit_shop else "pane"
        fr.box(parts[shop], uc - 1.1, uc + 1.1, 0.0 if door else 0.75, 3.45, 0.0, 0.03)
        for a, b in ((uc - 1.18, uc - 1.1), (uc + 1.1, uc + 1.18), (uc - 0.04, uc + 0.04)):
            fr.box(dark, a, b, 0.0 if door else 0.75, 3.45, 0.0, 0.07)
        fr.box(dark, uc - 1.18, uc + 1.18, 3.45, 3.55, 0.0, 0.07)
        fr.box(dark, uc - 1.18, uc + 1.18, 2.75, 2.81, 0.0, 0.06)
        z = 0.55
        while z + 0.4 < FLOOR0 - 0.2:
            if z < 3.55:
                fr.box(rust, ua, uc - 1.18, z, z + 0.4, 0.0, 0.07)
                fr.box(rust, uc + 1.18, ub, z, z + 0.4, 0.0, 0.07)
            else:
                fr.box(rust, ua, ub, z, z + 0.4, 0.0, 0.07)
            z += 0.46
        # верхние этажи
        for lv in range(1, levels):
            zb = FLOOR0 + FLOOR * (lv - 1)
            pane = parts["warm" if rnd.random() < lit_win * 0.6 else "cool" if rnd.random() < lit_win * 0.4 else "pane"]
            top = lv == levels - 1 and arched
            if top:
                r = 0.58
                zs = zb + 2.55
                arc = [(uc + r * math.cos(math.pi * k / 8), zs + r * math.sin(math.pi * k / 8)) for k in range(9)]
                fr.poly(pane, [(uc - r, zb + 1.0), (uc + r, zb + 1.0)] + arc, 0.0, 0.03)
                for k in range(8):                                             # архивольт
                    a0, a1 = math.pi * k / 8, math.pi * (k + 1) / 8
                    fr.poly(trim, [(uc + r * math.cos(a0), zs + r * math.sin(a0)),
                                   (uc + (r + 0.16) * math.cos(a0), zs + (r + 0.16) * math.sin(a0)),
                                   (uc + (r + 0.16) * math.cos(a1), zs + (r + 0.16) * math.sin(a1)),
                                   (uc + r * math.cos(a1), zs + r * math.sin(a1))], 0.0, 0.1)
                for sgn in (-1, 1):
                    fr.box(trim, uc + sgn * r - (0.16 if sgn < 0 else 0), uc + sgn * r + (0.16 if sgn > 0 else 0), zb + 1.0, zs, 0.0, 0.1)
                fr.poly(trim, [(uc - 1.05, zs + 0.86), (uc + 1.05, zs + 0.86), (uc, zs + 1.3)], 0.0, 0.16)   # фронтончик
                fr.box(trim, uc - 1.05, uc + 1.05, zs + 0.78, zs + 0.86, 0.0, 0.2)
            else:
                fr.box(pane, uc - 0.58, uc + 0.58, zb + 1.0, zb + 3.15, 0.0, 0.03)
                for sgn in (-1, 1):
                    fr.box(trim, uc + sgn * 0.58 - (0.15 if sgn < 0 else 0), uc + sgn * 0.58 + (0.15 if sgn > 0 else 0), zb + 1.0, zb + 3.15, 0.0, 0.1)
                fr.box(trim, uc - 0.73, uc + 0.73, zb + 3.15, zb + 3.3, 0.0, 0.1)
                fr.box(trim, uc - 0.9, uc + 0.9, zb + 3.36, zb + 3.5, 0.0, 0.2)       # сандрик
                fr.box(snow, uc - 0.88, uc + 0.88, zb + 3.5, zb + 3.54, 0.02, 0.2)
            fr.box(dark, uc - 0.025, uc + 0.025, zb + 1.0, zb + (2.55 if top else 3.15), 0.03, 0.05)   # переплёт
            fr.box(dark, uc - 0.58, uc + 0.58, zb + 2.5, zb + 2.55, 0.03, 0.05)
            fr.box(trim, uc - 0.8, uc + 0.8, zb + 0.86, zb + 1.0, 0.0, 0.16)          # подоконник
            fr.box(snow, uc - 0.78, uc + 0.78, zb + 1.0, zb + 1.035, 0.02, 0.16)
    for i in range(nb + 1):                                                    # пилястры
        u = 0.8 + w * i
        fr.box(trim, u - 0.24, u + 0.24, FLOOR0, H - 0.9, 0.0, 0.13)
    for lv in range(1, levels + 0):                                            # междуэтажные пояса
        z = FLOOR0 + FLOOR * (lv - 1)
        fr.box(trim, -0.22, L + 0.22, z - 0.26, z, 0.0, 0.22)
        fr.box(snow, -0.22, L + 0.22, z, z + 0.045, 0.02, 0.22)
    fr.box(trim, -0.25, L + 0.25, H - 0.9, H - 0.5, 0.0, 0.25)                 # карниз
    fr.box(trim, -0.5, L + 0.5, H - 0.5, H, 0.0, 0.5)
    fr.box(snow, -0.5, L + 0.5, H, H + 0.07, 0.02, 0.5)
    return H


def _dome(parts, cx, y_face, H, rnd):
    """Аттик с арочным окном и четырёхгранный купол над ним (дом напротив остановки)."""
    hw = 4.2
    fr = Frame((cx + hw, y_face), (cx - hw, y_face))          # наружу = +Y
    wall, trim, snow, roof = parts["wall"], parts["trim"], parts["snow"], parts["roof"]
    fr.box(wall, 0.0, 2 * hw, H, H + 2.3, -5.0, 0.06)
    fr.box(trim, -0.15, 2 * hw + 0.15, H + 2.3, H + 2.6, -5.1, 0.3)
    fr.box(snow, -0.15, 2 * hw + 0.15, H + 2.6, H + 2.66, 0.05, 0.3)
    for u in (0.0, 2 * hw - 0.5):
        fr.box(trim, u, u + 0.5, H, H + 2.3, 0.06, 0.16)
    r, zs = 0.75, H + 1.25
    arc = [(hw + r * math.cos(math.pi * k / 8), zs + r * math.sin(math.pi * k / 8)) for k in range(9)]
    fr.poly(parts["warm" if rnd.random() < 0.5 else "pane"], [(hw - r, H + 0.35), (hw + r, H + 0.35)] + arc, 0.06, 0.09)
    for k in range(8):
        a0, a1 = math.pi * k / 8, math.pi * (k + 1) / 8
        fr.poly(trim, [(hw + r * math.cos(a0), zs + r * math.sin(a0)), (hw + (r + 0.18) * math.cos(a0), zs + (r + 0.18) * math.sin(a0)),
                       (hw + (r + 0.18) * math.cos(a1), zs + (r + 0.18) * math.sin(a1)), (hw + r * math.cos(a1), zs + r * math.sin(a1))], 0.06, 0.16)
    # купол: квадратные сечения с выпуклым профилем
    prof = [(0.0, 1.0), (0.7, 0.99), (1.6, 0.9), (2.6, 0.72), (3.4, 0.5), (4.0, 0.27), (4.3, 0.1)]
    yc, hd = y_face - 2.45, 2.55
    z0 = H + 2.6
    for (za, ka), (zb, kb) in zip(prof, prof[1:]):
        ra = [(cx - hw * ka, yc - hd * ka, z0 + za), (cx + hw * ka, yc - hd * ka, z0 + za), (cx + hw * ka, yc + hd * ka, z0 + za), (cx - hw * ka, yc + hd * ka, z0 + za)]
        rb = [(cx - hw * kb, yc - hd * kb, z0 + zb), (cx + hw * kb, yc - hd * kb, z0 + zb), (cx + hw * kb, yc + hd * kb, z0 + zb), (cx - hw * kb, yc + hd * kb, z0 + zb)]
        for i in range(4):
            j = (i + 1) % 4
            roof.quad(ra[i], ra[j], rb[j], rb[i])
    k = prof[-1][1]
    roof.box(cx - hw * k, cx + hw * k, yc - hd * k, yc + hd * k, z0 + 4.3, z0 + 4.5)
    roof.tube((cx, yc, z0 + 4.5), (cx, yc, z0 + 6.0), 0.07, 0.02, n=6)


def build_buildings(root):
    c = kit.coll("Здания", parent=root)
    rnd = random.Random(11)
    palette = {
        "lightyellow": ("yellow_plaster", (0.95, 0.9, 0.8)), "beige": ("yellow_plaster", (0.9, 0.9, 0.9)),
        "sandybrown": ("yellow_plaster", (0.95, 0.75, 0.6)), "orange": ("yellow_plaster", (1.0, 0.7, 0.5)),
        "pink": ("white_plaster_02", (0.85, 0.62, 0.6)), "lightpink": ("white_plaster_02", (0.88, 0.7, 0.68)),
        "indianred": ("white_plaster_02", (0.6, 0.3, 0.27)), "firebrick": ("white_plaster_02", (0.5, 0.2, 0.17)),
        "lightgrey": ("white_plaster_02", (0.75, 0.76, 0.8)), "turquoise": ("white_plaster_02", (0.62, 0.7, 0.8)),
        "aqua": ("white_plaster_02", (0.62, 0.7, 0.8)), None: ("white_plaster_02", (0.7, 0.68, 0.66)),
    }
    # дома с подробным фасадом на набережную: (этажей, цвет стены, арочные окна, купола)
    detailed = {
        3015128: dict(levels=3, wall=("yellow_plaster", (1.0, 0.93, 0.78)), arched=True, domes=True),   # дом напротив: в OSM 2 этажа, по панораме 3
        2892624: dict(levels=3, wall=("white_plaster_02", (0.7, 0.78, 0.9)), arched=False, domes=False),
        2846491: dict(levels=3, wall=("white_plaster_02", (0.74, 0.75, 0.8)), arched=False, domes=False),
        2846498: dict(levels=3, wall=("yellow_plaster", (0.95, 0.9, 0.8)), arched=True, domes=False),
        2892617: dict(levels=4, wall=("yellow_plaster", (0.85, 0.82, 0.8)), arched=False, domes=False),
    }
    roof_snow = flat("Кровля под снегом", (0.06, 0.06, 0.065), rough=0.5, metal=0.3)
    add_snow(roof_snow, 0.8, scale=0.25)
    green = flat("Кровля зелёная", (0.035, 0.12, 0.085), rough=0.45, metal=0.2)
    add_snow(green, 0.62, scale=0.5, up_only=True)
    walls = {}
    parts = {k: Mesh() for k in ("trim", "rust", "snow", "dark", "shop", "pane", "warm", "cool", "roof")}
    for b in SITE["buildings"]:
        poly = b["poly"]
        if max(abs(p[0]) for p in poly) > X1 or b["id"] in (2892637,):   # 2892637 дублирует контур 9А
            continue
        d = detailed.get(b["id"])
        pts = poly[:-1] if poly[0] == poly[-1] else poly[:]
        area = sum(a[0] * q[1] - q[0] * a[1] for a, q in zip(pts, pts[1:] + pts[:1]))
        if area < 0:
            pts.reverse()
        if d:
            key = d["wall"]
            H = FLOOR0 + FLOOR * (d["levels"] - 1) + 0.9
            m = walls.setdefault(("plain",) + key, Mesh())
            m.prism(pts, -0.3, H, top=False)
            parts["wall"] = m
            for p0, p1 in zip(pts, pts[1:] + pts[:1]):
                fr = Frame(p0, p1)
                if fr.L >= 6.0 and fr.n.y > -0.5:
                    _facade(fr, d["levels"], parts, rnd, arched=d["arched"])
            if d["domes"]:
                xs_ = [p[0] for p in pts]
                yf = max(p[1] for p in pts)
                for cx in (min(xs_) + 4.6, (min(xs_) + max(xs_)) / 2, max(xs_) - 4.6):
                    _dome(parts, cx, yf, H, rnd)
                    ld = bpy.data.lights.new("Подсветка купола", "POINT")      # купола читаются на тёмном небе
                    ld.energy, ld.color, ld.use_shadow = 420.0, (1.0, 0.85, 0.7), False
                    ld.specular_factor, ld.volume_factor = 0.3, 0.0
                    o = bpy.data.objects.new(ld.name, ld)
                    c.objects.link(o)
                    o.location = (cx, yf + 3.5, H + 4.0)
            _roof(c, f"Крыша {b['id']}", pts, H, "hipped", green if d["domes"] else roof_snow)
            continue
        lv = b["levels"] or 2
        H = b["height"] or (4.0 * lv + 0.8)
        key = palette.get(b["colour"], palette[None])
        walls.setdefault(("win",) + key, Mesh()).prism(pts, -0.3, H, top=False)
        _roof(c, f"Крыша {b['id']}", pts, H, b["roof"], roof_snow)
    for (kind, asset, tint), m in walls.items():
        name = f"Стена {asset} {'/'.join(f'{v:.2f}' for v in tint)}"
        if kind == "plain":
            mat = ph(name, asset, 3.0, tint=tint)
        else:
            mat = wall_material(name + " окна", asset, tint)
        m.obj("Стены " + name, mat, c)
    trim = ph("Лепнина белая", "white_plaster_02", 2.5, tint=(1.0, 1.0, 1.0))
    mats = {
        "trim": trim, "rust": ph("Руст", "white_plaster_02", 2.5, tint=(0.78, 0.77, 0.75)),
        "snow": ph("Снег", "snow_02", 2.0), "dark": flat("Рамы тёмные", (0.03, 0.028, 0.026), rough=0.5),
        "shop": shop_material(),
        "pane": flat("Окно тёмное", (0.012, 0.016, 0.028), rough=0.08),
        "warm": flat("Окно тёплое", (1, 0.7, 0.4), emit=(1.0, 0.52, 0.2), strength=1.6),
        "cool": flat("Окно светлое", (1, 0.9, 0.75), emit=(1.0, 0.7, 0.42), strength=1.3),
        "roof": green,
    }
    for k, m in parts.items():
        if k != "wall" and m.v:
            m.obj("Фасады " + k, mats[k], c)
    for x in range(-150, 131, 12):
        if any(a - 2 < x < b + 2 for a, b in SIDE_STREETS):
            continue
        ld = bpy.data.lights.new("Подсветка фасада", "SPOT")
        ld.energy, ld.color = (1500.0 if -30 < x < 41 else 600.0), (1.0, 0.8, 0.6)
        ld.specular_factor, ld.volume_factor = 0.0, 0.0
        ld.spot_size, ld.spot_blend, ld.use_shadow = math.radians(120), 1.0, False
        o = bpy.data.objects.new(ld.name, ld)
        c.objects.link(o)
        o.location = (x, -27.9, 0.6)
        o.rotation_euler = (math.radians(-128), 0.0, 0.0)
    # витрины дома напротив подсвечивают тротуар
    for x in range(-22, 38, 10):
        ld = bpy.data.lights.new("Витрины свет", "AREA")
        ld.shape, ld.size, ld.size_y = "RECTANGLE", 8.0, 2.6
        ld.energy, ld.color = 260.0, (1.0, 0.74, 0.46)
        ld.use_shadow = False
        o = bpy.data.objects.new(ld.name, ld)
        c.objects.link(o)
        o.location = (x, -30.6, 2.1)
        o.rotation_euler = (math.radians(90), 0.0, 0.0)


def _ship(c, name, x, y, heading, rnd):
    """Трёхпалубный речной теплоход: острый нос, ярусы палуб с леерами, рубка, труба, шлюпки."""
    hull, dark, deck, rail, glass, lit = Mesh(), Mesh(), Mesh(), Mesh(), Mesh(), Mesh()

    def outline(xa, xb, hw, nose):
        """Контур яруса: скруглённая корма, заострённый нос длиной nose."""
        return [(xa, -hw * 0.72), (xa + 1.6, -hw), (xb - nose, -hw), (xb - nose * 0.45, -hw * 0.62), (xb, 0.0),
                (xb - nose * 0.45, hw * 0.62), (xb - nose, hw), (xa + 1.6, hw), (xa, hw * 0.72)]

    def railing(poly, z, h=1.0):
        pts = poly + poly[:1]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            L = math.hypot(bx - ax, by - ay)
            n = max(1, round(L / 2.2))
            for i in range(n):
                t = i / n
                px, py = ax + (bx - ax) * t, ay + (by - ay) * t
                rail.box(px - 0.03, px + 0.03, py - 0.03, py + 0.03, z, z + h)
            for zz in (z + h, z + h * 0.5):
                rail.tube((ax, ay, zz), (bx, by, zz), 0.03, 0.03, n=4, caps=False)

    main = outline(-48, 49, 7.0, 22.0)
    dark.prism(main, -1.0, 0.9)                                   # тёмный пояс у воды
    hull.prism(main, 0.9, 3.0)
    hull.prism(outline(34, 49.6, 3.2, 12.0), 3.0, 3.7, top=True)  # фальшборт на носу
    railing(outline(-47.4, 33.5, 6.7, 9.0), 3.0)
    for k in range(-14, 9):                                       # иллюминаторы в борту
        px = k * 3.1
        for sy in (-1, 1):
            m_ = lit if rnd.random() < 0.08 else glass
            m_.tube((px, sy * 6.98, 1.9), (px, sy * 7.04, 1.9), 0.24, 0.24, n=8)
    tiers = [(-41, 30, 5.6, 3.0, 5.6, 7.0), (-38, 25, 5.2, 5.6, 8.2, 6.5), (-32, 16, 4.6, 8.2, 10.6, 5.5)]
    for xa, xb, hw, z0, z1, nose in tiers:
        deck.prism(outline(xa, xb, hw, nose), z0, z1)
        slab = outline(xa - 2.2, xb + 2.4, hw + 1.25, nose + 1.0)
        hull.prism(slab, z1, z1 + 0.14, bottom=True)              # палуба-козырёк над ярусом
        railing(outline(xa - 2.0, xb + 2.2, hw + 1.1, nose + 1.0), z1 + 0.14)
        for px in range(int(xa) + 3, int(xb) - 6, 9):             # стойки, держащие палубу
            for sy in (-1, 1):
                rail.box(px - 0.05, px + 0.05, sy * (hw + 1.0) - 0.05, sy * (hw + 1.0) + 0.05, z0, z1)
    # рубка с лентой окон, мачта, труба, шлюпки
    wheel = outline(6, 14.5, 3.6, 3.0)
    hull.prism(wheel, 10.74, 11.5)
    glass.prism(outline(6.2, 14.6, 3.62, 3.0), 11.5, 12.4, top=False)
    hull.prism(outline(5.4, 15.4, 4.1, 3.4), 12.4, 12.56, bottom=True)
    hull.tube((9, 0, 12.56), (9, 0, 18.0), 0.1, 0.04, n=6)
    hull.tube((9, -1.6, 16.2), (9, 1.6, 16.2), 0.04, 0.04, n=4)
    dark.prism(outline(-20, -12, 1.9, 2.5), 10.74, 14.2)
    hull.prism(outline(-20.1, -11.9, 1.95, 2.5), 12.9, 13.5, top=False)       # белая полоса на трубе
    for bx in (-28, -6):
        for sy in (-1, 1):
            hull.prism([(bx - 3.2, sy * 4.9 - 0.9), (bx + 3.2, sy * 4.9 - 0.9), (bx + 4.0, sy * 4.9), (bx + 3.2, sy * 4.9 + 0.9),
                        (bx - 3.2, sy * 4.9 + 0.9), (bx - 4.0, sy * 4.9)], 11.2, 12.2)
            for dx in (-2.4, 2.4):
                rail.box(bx + dx - 0.05, bx + dx + 0.05, sy * 4.9 - 0.05, sy * 4.9 + 0.05, 10.74, 11.2)
    white = flat("Борт белый", (0.82, 0.84, 0.88), rough=0.5)
    objs = [hull.obj(name + " корпус", white, c),
            dark.obj(name + " пояс и труба", flat("Борт тёмный", (0.02, 0.025, 0.04), rough=0.5), c),
            deck.obj(name + " надстройка", wall_material("Надстройка теплохода", "white_plaster_02", (1.7, 1.75, 1.85), bay=2.4, level=2.6, lit=0.06, strength=1.8), c),
            rail.obj(name + " леера", flat("Леера", (0.6, 0.62, 0.66), rough=0.5), c),
            glass.obj(name + " стёкла", flat("Окно тёмное", (0.012, 0.016, 0.028), rough=0.08), c),
            lit.obj(name + " огни", flat("Иллюминатор светится", (1, 0.7, 0.4), emit=(1.0, 0.6, 0.28), strength=3.0), c)]
    for o in objs:
        o.location = (x, y, WATER_Z)
        o.rotation_euler = (0, 0, heading)
        o.visible_shadow = False
    ch, sh = math.cos(heading), math.sin(heading)
    # редкие дежурные огни: у бортов и на носу; в дымке не светят,
    # чтобы белый силуэт читался на её фоне, а не тонул в ореоле
    for dx, dy, dz, power in ((-26, -9.5, 7.0, 1700.0), (16, -9.5, 7.0, 1700.0), (38, 0.0, 9.0, 1000.0), (-2, 9.5, 8.0, 1200.0)):
        ld = bpy.data.lights.new(name + " огонь", "POINT")
        ld.energy, ld.use_shadow, ld.volume_factor, ld.specular_factor = power, False, 0.0, 0.2
        ld.use_temperature, ld.temperature, ld.color = True, 3200.0, (1.0, 1.0, 1.0)
        o = bpy.data.objects.new(ld.name, ld)
        c.objects.link(o)
        o.location = (x + dx * ch - dy * sh, y + dx * sh + dy * ch, WATER_Z + dz)


def build_river(root):
    c = kit.coll("Вода", parent=root)
    rnd = random.Random(3)
    m = Mesh()
    m.quad((-2500, -5, WATER_Z), (2500, -5, WATER_Z), (2500, 3000, WATER_Z), (-2500, 3000, WATER_Z))
    m.obj("Волга", water_material(), c)
    # дальний берег: тёмная полоса
    m = Mesh()
    m.box(-800, 2500, 950, 1100, WATER_Z, WATER_Z + 9.0)       # западнее −800 — Стрелка (landmarks.py)
    m.obj("Дальний берег", flat("Берег тёмный", (0.01, 0.012, 0.016), rough=1.0), c)
    # ограждение у воды
    rail = Mesh()
    xs = [float(x) for x in range(-300, 301, 3)]
    for a, b in zip(xs, xs[1:]):
        ya, yb = quay_y(a) - 0.35, quay_y(b) - 0.35
        rail.box(a - 0.035, a + 0.035, ya - 0.035, ya + 0.035, LOW_Z, LOW_Z + 1.1)
        for z in (LOW_Z + 1.1, LOW_Z + 0.6, LOW_Z + 0.2):
            rail.tube((a, ya, z), (b, yb, z), 0.025, 0.025, n=4, caps=False)
    rail.obj("Ограждение набережной", flat("Металл опор", (0.09, 0.095, 0.1)), c)
    # причалы-дебаркадеры и сходни
    pier, house = Mesh(), Mesh()
    for p in SITE["piers"]:
        poly = p["poly"]
        if abs(poly[0][0]) > 330:
            continue
        cx = sum(q[0] for q in poly[:-1]) / (len(poly) - 1)
        cy = sum(q[1] for q in poly[:-1]) / (len(poly) - 1)
        pier.prism(poly, WATER_Z - 0.5, WATER_Z + 0.9)
        house.prism([(cx + (q[0] - cx) * 0.86, cy + (q[1] - cy) * 0.7) for q in poly], WATER_Z + 0.9, WATER_Z + 4.4)
        pier.prism([(cx + (q[0] - cx) * 0.9, cy + (q[1] - cy) * 0.78) for q in poly], WATER_Z + 4.4, WATER_Z + 4.55)
        y0, y1 = quay_y(cx) - 0.6, min(q[1] for q in poly) + 0.8
        pier.hexa([(cx - 1.1, y0, LOW_Z - 0.25), (cx + 1.1, y0, LOW_Z - 0.25), (cx + 1.1, y1, WATER_Z + 0.75), (cx - 1.1, y1, WATER_Z + 0.75),
                   (cx - 1.1, y0, LOW_Z + 0.02), (cx + 1.1, y0, LOW_Z + 0.02), (cx + 1.1, y1, WATER_Z + 1.0), (cx - 1.1, y1, WATER_Z + 1.0)])
    pier.obj("Причалы", ph("Бетон причала", "rough_concrete", 2.5, tint=(0.5, 0.5, 0.54), snow=0.7, up_only=True), c)
    house.obj("Дебаркадеры", wall_material("Дебаркадер", "white_plaster_02", (0.7, 0.72, 0.78), bay=2.6, level=3.5, lit=0.12, strength=1.8), c)
    # теплоходы на зимней стоянке (к западу, у причалов №7 и №6)
    _ship(c, "Теплоход 1", -150.0, 69.0, 0.03, rnd)
    _ship(c, "Теплоход 2", -162.0, 84.5, 0.03, rnd)
    _ship(c, "Теплоход 3", -316.0, 65.0, math.pi - 0.02, rnd)
    # башни-пилоны речного вокзала
    m = Mesh()
    px, py = -236.0, 17.0
    for dx in (-3.2, 3.2):
        m.box(px + dx - 1.5, px + dx + 1.5, py - 0.7, py + 0.7, -4.0, 23.0)
    m.box(px - 5.6, px + 5.6, py - 1.0, py + 1.0, 19.5, 21.0)
    m.obj("Пилоны речного вокзала", ph("Бетон пилонов", "rough_concrete", 4.0, tint=(0.62, 0.62, 0.66), snow=0.3, up_only=True), c)


def build_trees(root):
    c = kit.coll("Набережная", clear=False, parent=root)
    rnd = random.Random(21)
    m = Mesh()
    spots = [(x, y_top(x) + rnd.uniform(2.5, 5.0)) for x in (-112, -96, -78, -62, -14, -2, 9, 18)]
    spots += [(x, y_top(x) + slope_w(x) + rnd.uniform(11, 20)) for x in range(-200, 200, 31)]
    spots += [(x, (KERB_N + 0.3 + cyc_s(x)) / 2) for x in (30, 46, 84, 102, 120, 156)]
    for x, y in spots:
        z = ground_z(x, y)
        h = rnd.uniform(3.2, 4.6)
        m.tube((x, y, z - 0.3), (x, y, z + h * 0.55), 0.07, 0.045, n=6)
        POLES.append((x, y, 0.07, "tree"))

        def branch(p, d, length, r, depth):
            q = p + d * length
            m.tube(tuple(p), tuple(q), r, r * 0.55, n=5, caps=False)
            if depth:
                for _ in range(2):
                    nd = (d + Vector((rnd.uniform(-0.7, 0.7), rnd.uniform(-0.7, 0.7), rnd.uniform(0.0, 0.5)))).normalized()
                    branch(q, nd, length * 0.68, r * 0.55, depth - 1)

        top = Vector((x, y, z + h * 0.5))
        for k in range(5):
            a = 2 * math.pi * k / 5 + rnd.uniform(-0.4, 0.4)
            branch(top - Vector((0, 0, rnd.uniform(0.0, 0.5))), Vector((math.cos(a) * 0.55, math.sin(a) * 0.55, 0.75)).normalized(), h * 0.3, 0.035, 2)
    bark = flat("Кора", (0.035, 0.03, 0.028), rough=0.9)
    add_snow(bark, 0.75, scale=2.5, up_only=True)           # снег лежит на верхней стороне веток
    m.obj("Деревья", bark, c, smooth=True)


SNOW_H = 24.0          # высота слоя снегопада, он же период зацикливания
SNOW_DRIFT = 0.18      # снос ветром: метров по X на метр падения


def build_snowfall(root, count=42000, speed=1.3):
    """Редкий снег вокруг остановки. Сетка из двух одинаковых слоёв едет вниз по драйверу и
    зациклена: кадр N и кадр N + SNOW_H/speed*fps совпадают."""
    c = kit.coll("Снег", parent=root)
    rnd = random.Random(5)
    m = Mesh()
    for _ in range(count):
        x, y, z = rnd.uniform(-70, 70), rnd.uniform(-34, 34), rnd.uniform(0, SNOW_H)
        s = rnd.uniform(0.007, 0.016)
        a, b = rnd.uniform(0, math.pi), rnd.uniform(0, math.pi)
        u = Vector((math.cos(a), math.sin(a), 0)) * s
        v = Vector((-math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), math.sin(b))) * s
        for k in (0, 1):
            p = Vector((x + SNOW_DRIFT * SNOW_H * k, y, z + SNOW_H * k))
            n0 = len(m.v)
            m.v += [tuple(p + u * math.cos(i * math.pi / 3) + v * math.sin(i * math.pi / 3)) for i in range(6)]
            m.f.append(tuple(range(n0, n0 + 6)))
    mat = flat("Снежинки", (1, 1, 1), rough=0.9, emit=(0.75, 0.82, 1.0), strength=0.12)
    mat.use_backface_culling = False
    o = m.obj("Снегопад", mat, c)
    o.visible_shadow = False
    fps = bpy.context.scene.render.fps
    for idx, k in ((2, 1.0), (0, SNOW_DRIFT)):
        d = o.driver_add("location", idx).driver
        d.type = "SCRIPTED"
        d.expression = f"-fmod(frame * {speed / fps:.5f}, {SNOW_H}) * {k}"
    return o


def build_world():
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("Мир")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = kit.first(nt, "ShaderNodeBackground")
    out = kit.first(nt, "ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    clouds = _noise(nt, tc.outputs["Generated"], 2.2, 5.0)
    k = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", clouds, 0.35), 2.2, clamp=True)
    sky = _mix(nt, k, (0.011, 0.021, 0.062), (0.03, 0.046, 0.11))            # низкие синие облака
    hor = _math(nt, "POWER", _math(nt, "SUBTRACT", 1.0, _math(nt, "ABSOLUTE", sep.outputs["Z"]), clamp=True), 4.0)
    sky = _mix(nt, _math(nt, "MULTIPLY", hor, 0.75), sky, (0.075, 0.066, 0.09))  # зарево города у горизонта
    nt.links.new(sky, bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0


FOG_TOP = 55.0


def build_fog(root, density=0.0045):
    """Морозная дымка — объём-короб над местом, а не объём мира: объём мира закрыл бы небо.
    Вверх дымки всего FOG_TOP метров, вбок — сотни, поэтому в зените небо чистое, а к краям пелена."""
    c = kit.coll("Дымка", parent=root)
    m = Mesh()
    m.box(X0 - 60, X1 + 60, -200.0, 420.0, -9.0, FOG_TOP)
    mat = bpy.data.materials.new("Дымка")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.bl_idname != "ShaderNodeOutputMaterial":
            nt.nodes.remove(n)
    vol = nt.nodes.new("ShaderNodeVolumeScatter")
    vol.inputs["Color"].default_value = (0.75, 0.82, 1.0, 1.0)
    vol.inputs["Density"].default_value = density
    vol.inputs["Anisotropy"].default_value = 0.35
    nt.links.new(vol.outputs[0], kit.first(nt, "ShaderNodeOutputMaterial").inputs["Volume"])
    o = m.obj("Дымка", mat, c)
    o.display_type = "WIRE"
    o.visible_shadow = False
    return o


def set_fog(density):
    """Плотность морозной дымки (для неба в S6 можно убавить)."""
    for n in bpy.data.materials["Дымка"].node_tree.nodes:
        if n.bl_idname == "ShaderNodeVolumeScatter":
            n.inputs["Density"].default_value = density


def setup_render():
    sc = bpy.context.scene
    ee = sc.eevee
    for obj, name, val in [
        (ee, "taa_render_samples", 32), (ee, "use_raytracing", True), (ee, "ray_tracing_method", "SCREEN"),
        (ee.ray_tracing_options, "resolution_scale", "1"), (ee.ray_tracing_options, "trace_max_roughness", 0.4),
        (ee.ray_tracing_options, "use_denoise", True),
        (ee, "use_shadows", True), (ee, "shadow_ray_count", 1), (ee, "shadow_step_count", 4),
        (ee, "volumetric_start", 0.3), (ee, "volumetric_end", 250.0), (ee, "volumetric_tile_size", "4"),
        (ee, "volumetric_samples", 96), (ee, "volumetric_sample_distribution", 0.85),
        (ee, "use_volumetric_shadows", True), (ee, "volumetric_shadow_samples", 8),
        (ee, "volumetric_light_clamp", 0.0), (ee, "light_threshold", 0.02),
        # пул теней: при 512 МБ фонари + свет двух ПАЗов переполняют его, Eevee роняет страницы теней
        # по-разному в каждом кадре — объёмный свет фонарей в дымке мерцает (S3/S4). 2 ГБ хватает с запасом.
        (ee, "shadow_pool_size", "2048"),
        (sc.view_settings, "exposure", 0.0),
    ]:
        try:
            setattr(obj, name, val)
        except Exception as e:  # noqa: BLE001  (в другой версии Blender свойства может не быть)
            print(f"setup_render: {name}: {e}")


# ---------------------------------------------------------------- против мерцания света
SHADOW_RES_MIN = 0.01      # м: самая мелкая тень, которую просим у Eevee (по умолчанию у ламп 1 мм)


def limit_shadows(scene=None, res=SHADOW_RES_MIN):
    """Причина мерцания фонарей в S3/S4: пул теней Eevee переполняется (фонари + по 14 ламп в каждом ПАЗе
    с тенями в 1 мм + объёмные тени в дымке), Eevee каждый кадр по-разному роняет страницы теней, и свет
    в дымке, отражения и небо пульсируют. Здесь у всех ламп с тенью предел разрешения тени поднимается
    до res (на вид не влияет: 1 см тени при 1080p даже в крупном плане), пул — 2 ГБ.
    Вызывается сама перед каждым рендером (обработчик render_init), можно вызвать и вручную."""
    sc = scene or bpy.context.scene
    try:
        if sc.eevee.shadow_pool_size in ("16", "32", "64", "128", "256", "512", "1024"):
            sc.eevee.shadow_pool_size = "2048"
    except Exception:  # noqa: BLE001
        pass
    n = 0
    for ld in bpy.data.lights:
        if ld.use_shadow:
            try:
                if ld.shadow_maximum_resolution < res:
                    ld.shadow_maximum_resolution = res
                    n += 1
            except AttributeError:
                return 0
    return n


@bpy.app.handlers.persistent
def _limit_shadows_handler(scene, *args):
    limit_shadows(scene)


def _register_handler():
    """Перед сменой кадра (frame_set в рендер-циклах сцен) и перед рендером: лампы, добавленные после
    location.build (автобусы, люди), тоже получают предел тени. Обработчик ставится при import location."""
    for hs in (bpy.app.handlers.frame_change_pre, bpy.app.handlers.render_init):
        for h in list(hs):
            if getattr(h, "__name__", "") == "_limit_shadows_handler":
                hs.remove(h)
        hs.append(_limit_shadows_handler)


_register_handler()


def cameras(root):
    c = kit.coll("Камеры локации", parent=root)
    out = {}
    for name, p in ANCHORS["cameras"].items():
        out[name] = kit.camera("Кам " + name, p["loc"], p["look"], lens=p["lens"], c=c)
    return out


def _extra(root, name):
    """Чужие модули дальнего плана (landmarks — стадион и собор, traffic — машины): если файла нет — молча
    пропускаем; если упал — печатаем ошибку и строим локацию дальше."""
    import importlib
    import traceback
    try:
        mod = importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name == name:
            return None
        ERRORS.append(traceback.format_exc())
        return None
    except Exception:  # noqa: BLE001
        ERRORS.append(traceback.format_exc())
        return None
    try:
        return mod.build(root)
    except Exception:  # noqa: BLE001
        ERRORS.append(f"{name}.build: " + traceback.format_exc())
        print(ERRORS[-1])
        return None


def build(crowd=True, snowfall=True):
    """Строит локацию в текущей сцене: коллекция «Локация», свет, мир, настройки Eevee."""
    random.seed(1)
    _M.clear()
    BLOCK_TOPS.clear()
    POLES.clear()
    ERRORS.clear()
    root = kit.coll("Локация")
    setup_render()
    build_world()
    build_ground(root)
    build_markings(root)
    build_blocks(root)
    build_pavilion(root)
    build_lamps(root)
    build_buildings(root)
    build_river(root)
    build_trees(root)
    if crowd:
        build_crowd(root)
    if snowfall:
        build_snowfall(root)
    build_fog(root)
    try:
        import snow
        snow.build(root, sys.modules[__name__])
    except Exception:  # noqa: BLE001
        import traceback
        ERRORS.append("snow.build: " + traceback.format_exc())
        print(ERRORS[-1])
    _extra(root, "landmarks")
    _extra(root, "traffic")
    return root


def main():
    import time
    import traceback
    log = kit.OUT / "check" / "location" / "_log.txt"
    log.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    only = [a for a in sys.argv if a.startswith("--only=")]
    preview = "--preview" in sys.argv
    try:
        t0 = time.time()
        kit.setup()
        root = build()
        cams = cameras(root)
        lines.append(f"сборка {time.time() - t0:.1f} с, объектов {len(bpy.data.objects)}, "
                     f"полигонов {sum(len(o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')}")
        lines += ERRORS
        sc = bpy.context.scene
        sc.frame_set(48)
        z48 = bpy.data.objects["Снегопад"].evaluated_get(bpy.context.evaluated_depsgraph_get()).location.z
        sc.frame_set(0)
        lines.append(f"снегопад: смещение на кадре 48 = {z48:.2f} м")
        if not preview:
            bpy.ops.wm.save_as_mainfile(filepath=str(kit.OUT / "location.blend"))
        with kit.gpu_slot("location check"):
            for name, cam in cams.items():
                if only and name[:2] not in only[0]:
                    continue
                t = time.time()
                kit.render_frame(log.parent / f"{name}.png", 0, cam, preview=preview)
                lines.append(f"{name}: {time.time() - t:.1f} с")
                log.write_text("\n".join(lines), encoding="utf-8")
        lines.append("OK")
    except Exception:  # noqa: BLE001
        lines.append("ERROR\n" + traceback.format_exc())
    log.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
