"""S8 «Город ожил»: удар припева — весь Нижний Новгород сверху, загораются только маршруты автобусов,
потом резкий наезд к остановке «Рождественская улица» и посадка ровно в начало плана A сцены S9.

    import flows
    flows.build()                      # сцена S8 целиком (локация, карта города, потоки, камера, люди и ПАЗ)
    flows.render_draft(cams)           # черновик кадров S8 в out/draft/frames

Запуск отдельно:
    blender-launcher.exe -b --python flows.py -- [--test=606,640,...] [--nosave] [--norender] [--nopeople]

Что здесь есть для других сцен (ride.py берёт отсюда же):
    city(root)           — карта города в осях локации: рельеф ../data/dem_nn.npz (Волга и Ока — низины
                           рельефа), улицы roads.json, фонари, коробки кварталов, маршруты route_ways.json
                           (расстояние по графу от нашей остановки), остановки stop_nodes.json
    network()            — граф улиц у остановки из data/site.json
    build_flows(root)    — ленты потоков у остановки и маркеры остановок
    clock() / bake()     — группа узлов «Часы потоков»: ход штрихов, охват волны, пульс доли, город и т. д.
    glow(), render_range(), sheet(), key_hidden(), fog_keys()

Потоки — ленты по осям дорог. Вдоль ленты записано расстояние от остановки по графу, поэтому волна
разбегается от нашей остановки по маршрутам, а вспышки долей бегут по ним как по дереву.
"""
import heapq
import math
import random
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector, kdtree

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # noqa: E402
import timing as T  # noqa: E402
import location  # noqa: E402

F0, F1 = T.frames("S8")
BEATS = [T.frame(t) for t in T.beats_in(*T.scene("S8"))]     # доли такта внутри S8
BARS = [T.frame(T.bar(8)), T.frame(T.bar(9))]                # сильные доли: удар и второй такт
CUT = BARS[1]                                                # склейка: высокий план → полёт и пике

STOP = (-1.0, 0.0)                         # остановка «Рождественская улица» (павильон)
STOP_ROAD = (-1.0, location.ROAD_C)        # её точка на оси набережной: отсюда считаются маршруты
ORANGE = (1.0, 0.30, 0.04)                 # в цвет автобусов
WARM = (1.0, 0.80, 0.56)                   # тёплый белый
AMBER = (1.0, 0.52, 0.10)                  # янтарный
GROUP = "Часы потоков"
CHANNELS = ["ход", "охват", "пульс", "доля", "яркость", "кольцо", "сила", "хвост", "город", "маяк", "фон"]
LOG = kit.OUT / "check" / "flows_log.txt"
DRAFT = kit.OUT / "draft"


def log(*a):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(" ".join(str(x) for x in a) + "\n")


# ════════════════════════════ граф улиц ════════════════════════════

def _densify(pts, step):
    out = [tuple(pts[0])]
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        n = max(1, int(math.ceil(d / step)))
        for i in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n))
    return out


# сетка улиц дальнего города (за пределами выгрузки OSM): шаг кварталов
FAR_X, FAR_Y = 86.0, 62.0
FAR_BOX = (-1500.0, 1500.0, -1500.0)      # x0, x1, y0 — докуда тянется дальний город
OSM_BOX = (-430.0, 430.0, -440.0)         # внутри — настоящие дома и улицы


def _far_lines():
    """Прямые улицы дальнего города: продолжение сетки за краями карты."""
    out = []
    x0, x1, y0 = FAR_BOX
    xs = [i * FAR_X for i in range(int(x0 // FAR_X), int(x1 // FAR_X) + 1)]
    ys = [-j * FAR_Y - 70.0 for j in range(0, int((-y0 - 70) // FAR_Y) + 1)]
    for x in xs:
        inside = OSM_BOX[0] < x < OSM_BOX[1]
        a = OSM_BOX[2] if inside else -40.0
        out.append([(x, a), (x, y0)])
    for y in ys:
        if y > OSM_BOX[2]:
            out.append([(x0, y), (OSM_BOX[0], y)])
            out.append([(OSM_BOX[1], y), (x1, y)])
        else:
            out.append([(x0, y), (x1, y)])
    return out, xs, ys


_NET = None


def network():
    """Линии улиц: [{pts, dist, cls}], dist — расстояние от остановки по графу для каждой точки."""
    global _NET
    if _NET is not None:
        return _NET
    S = location.SITE
    lines = []
    for r in S["roads"]:
        if r.get("name") == "Нижне-Волжская набережная":
            cls = "main"
        elif r["kind"] in ("secondary", "residential", "unclassified", "pedestrian"):
            cls = "street"
        else:
            cls = "service"
        pts = [p for p in r["pts"] if abs(p[0]) < 1500 and p[1] > -1500]
        if len(pts) > 1:
            lines.append({"pts": _densify(pts, 4.0), "cls": cls})
    for p in S["paths"]:
        if len(p["pts"]) > 1:
            lines.append({"pts": _densify(p["pts"], 4.0), "cls": "path"})
    far, _, _ = _far_lines()
    for pts in far:
        # точки сетки ставятся на перекрёстках и между ними: шаги кратны кварталу
        step = FAR_X / 4 if pts[0][1] == pts[1][1] else FAR_Y / 3
        lines.append({"pts": _densify(pts, step), "cls": "far"})

    # узлы графа — точки с одинаковыми координатами
    idx, nodes = {}, []

    def node(p):
        k = (round(p[0], 1), round(p[1], 1))
        if k not in idx:
            idx[k] = len(nodes)
            nodes.append(p)
        return idx[k]

    adj = {}

    def edge(a, b, w):
        adj.setdefault(a, []).append((b, w))
        adj.setdefault(b, []).append((a, w))

    for ln in lines:
        ln["ids"] = [node(p) for p in ln["pts"]]
        for a, b in zip(ln["ids"], ln["ids"][1:]):
            if a != b:
                edge(a, b, math.dist(nodes[a], nodes[b]))
    # концы линий, не дотянутые до соседей (тропинки, дворы, край сетки), сшиваются с ближайшим узлом
    kd = kdtree.KDTree(len(nodes))
    for i, p in enumerate(nodes):
        kd.insert((p[0], p[1], 0.0), i)
    kd.balance()
    for ln in lines:
        own = set(ln["ids"])
        reach = 40.0 if ln["cls"] == "far" else 14.0
        for e in (ln["ids"][0], ln["ids"][-1]):
            for _, j, d in kd.find_n((nodes[e][0], nodes[e][1], 0.0), 12):
                if j not in own and d < reach:
                    edge(e, j, d)
                    break
    src = kd.find((STOP_ROAD[0], STOP_ROAD[1], 0.0))[1]
    dist = {src: math.dist(nodes[src], STOP_ROAD)}
    heap = [(dist[src], src)]
    while heap:
        d, a = heapq.heappop(heap)
        if d > dist.get(a, 1e18):
            continue
        for b, w in adj.get(a, ()):
            nd = d + w
            if nd < dist.get(b, 1e18):
                dist[b] = nd
                heapq.heappush(heap, (nd, b))
    lost = 0
    for ln in lines:
        ln["dist"] = []
        for i, p in zip(ln["ids"], ln["pts"]):
            if i in dist:
                ln["dist"].append(dist[i])
            else:
                lost += 1
                ln["dist"].append(1.3 * math.dist(p, STOP_ROAD))
    log(f"граф: линий {len(lines)}, узлов {len(nodes)}, без пути по улицам {lost}")
    _NET = lines
    return lines


def stops():
    """Остановки: настоящие из OSM и условные через ~190 м по главным улицам. [(x, y, главная?)]"""
    out = [(STOP[0], STOP[1], True)]
    for p in location.SITE["points"]:
        if p["kind"] == "bus_stop" and math.dist(p["xy"], STOP) > 20:
            out.append((p["xy"][0], p["xy"][1], False))
    rnd = random.Random(4)
    for ln in network():
        if ln["cls"] not in ("main", "street", "far"):
            continue
        gap = 190.0 if ln["cls"] != "far" else 330.0
        run = rnd.uniform(0.3, 1.0) * gap
        pts = ln["pts"]
        for a, b in zip(pts, pts[1:]):
            run -= math.dist(a, b)
            if run <= 0:
                run = gap * rnd.uniform(0.8, 1.2)
                dx, dy = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dy) or 1.0
                off = 9.0 if ln["cls"] == "main" else 4.5
                side = 1 if rnd.random() < 0.5 else -1
                p = (b[0] - dy / L * off * side, b[1] + dx / L * off * side)
                if all(math.dist(p, q[:2]) > 70 for q in out):
                    out.append((p[0], p[1], False))
    return out


# ════════════════════════════ часы: общие числа для всех материалов ════════════════════════════

def clock():
    """Группа узлов с анимируемыми числами: её выходы читают материалы потоков, остановок и волны."""
    ng = bpy.data.node_groups.get(GROUP)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(GROUP, "ShaderNodeTree")
    out = ng.nodes.new("NodeGroupOutput")
    out.location = (300, 0)
    for i, name in enumerate(CHANNELS):
        ng.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketFloat")
        v = ng.nodes.new("ShaderNodeValue")
        v.name = v.label = name
        v.location = (0, -i * 90)
        ng.links.new(v.outputs[0], out.inputs[i])
    return ng


def bake(name, fn, f0, f1):
    """Записать канал часов ключами на каждый кадр: fn(кадр) → число."""
    v = clock().nodes[name].outputs[0]
    for f in range(f0, f1 + 1):
        v.default_value = float(fn(f))
        v.keyframe_insert("default_value", frame=f)


def _clock_node(nt, x=-1200, y=400):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = clock()
    n.location = (x, y)
    return n


# ════════════════════════════ материалы ════════════════════════════

class N:
    """Короткая запись узлов математики."""

    def __init__(self, nt):
        self.nt = nt

    def _in(self, sock, v):
        if isinstance(v, (int, float)):
            sock.default_value = v
        else:
            self.nt.links.new(v, sock)

    def m(self, op, a, b=None, c=None, clamp=False):
        n = self.nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        self._in(n.inputs[0], a)
        if b is not None:
            self._in(n.inputs[1], b)
        if c is not None:
            self._in(n.inputs[2], c)
        return n.outputs[0]

    def uv(self, name):
        n = self.nt.nodes.new("ShaderNodeUVMap")
        n.uv_map = name
        s = self.nt.nodes.new("ShaderNodeSeparateXYZ")
        self.nt.links.new(n.outputs[0], s.inputs[0])
        return s.outputs[0], s.outputs[1]

    def tent(self, x, centre, width, power=2.0):
        """Гладкий бугор вокруг centre шириной width."""
        d = self.m("ABSOLUTE", self.m("SUBTRACT", x, centre))
        k = self.m("SUBTRACT", 1.0, self.m("DIVIDE", d, width), clamp=True)
        return self.m("POWER", k, power)

    def mix(self, fac, a, b):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        self._in(n.inputs[0], fac)
        for sock, v in ((n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, tuple):
                sock.default_value = (*v, 1.0)
            else:
                self.nt.links.new(v, sock)
        return n.outputs[2]


def _additive(name):
    """Материал-свет: излучение, сложенное с прозрачностью (ничего не заслоняет, не даёт теней)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    add = nt.nodes.new("ShaderNodeAddShader")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND"),
                      ("use_backface_culling", False), ("use_transparency_overlap", True)):
        try:
            setattr(m, attr, val)
        except Exception as e:  # noqa: BLE001
            log(f"материал {name}: {attr}: {e}")
    return m, nt, em


def flow_material(period=95.0, name="Поток", k=1.0, chan="охват"):
    """Штрихи потоков по лентам. k — масштаб (1 — улицы у остановки, ~18 — маршруты всего города):
    во столько раз длиннее штрихи, шире фронт волны и быстрее их ход. chan — канал охвата волны."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt, em = _additive(name)
    q = N(nt)
    ck = _clock_node(nt)
    u, v = q.uv("uv")
    R, seed = q.uv("par")
    dr, inten = q.uv("par2")
    kk = q.m("ADD", 0.7, q.m("MULTIPLY", 0.6, q.m("FRACT", q.m("MULTIPLY", seed, 7.31))))
    ph = q.m("ADD", q.m("DIVIDE", q.m("SUBTRACT", u, q.m("MULTIPLY", q.m("MULTIPLY", dr, kk),
                                                          q.m("MULTIPLY", ck.outputs["ход"], k))),
                        period), q.m("MULTIPLY", seed, 5.0))
    f = q.m("FRACT", ph)
    g = q.m("ADD", 0.5, q.m("MULTIPLY", dr, q.m("SUBTRACT", f, 0.5)))        # голова штриха — по ходу
    dash = q.m("ADD", q.m("POWER", g, 7.0), q.m("MULTIPLY", q.m("POWER", g, 40.0), 2.5))
    reach = ck.outputs[chan]
    reveal = q.m("DIVIDE", q.m("SUBTRACT", reach, R), 30.0 * k, clamp=True)
    front = q.tent(R, reach, 55.0 * k)                                       # фронт волны по улицам
    band = q.tent(u, q.m("MULTIPLY", ck.outputs["доля"], k), 70.0 * k)       # вспышка доли, бежит по маршрутам
    body = q.m("ADD", 0.035, q.m("MULTIPLY", dash, q.m("ADD", 1.0, q.m("MULTIPLY", ck.outputs["пульс"], 1.3))))
    body = q.m("ADD", body, q.m("MULTIPLY", band, 2.2))
    I = q.m("ADD", q.m("MULTIPLY", reveal, body), q.m("MULTIPLY", front, 3.0))
    I = q.m("ADD", I, q.m("MULTIPLY", ck.outputs["фон"], 0.09))              # «застывший» город: линии еле тлеют
    I = q.m("MULTIPLY", I, q.m("MULTIPLY", inten, ck.outputs["яркость"]))
    across = q.m("SUBTRACT", 1.0, q.m("ABSOLUTE", v), clamp=True)
    prof = q.m("ADD", q.m("MULTIPLY", q.m("POWER", across, 3.0), 0.45),
               q.m("GREATER_THAN", across, q.m("SUBTRACT", 1.0, q.m("MULTIPLY", 0.38, ck.outputs["яркость"]))))
    # ↑ ореол и яркая сердцевина; вблизи (яркость меньше) сердцевина тоньше, чтобы не слепить
    tone = q.m("FRACT", q.m("MULTIPLY", seed, 3.7))
    col = q.mix(q.m("GREATER_THAN", tone, 0.36), ORANGE, AMBER)
    col = q.mix(q.m("GREATER_THAN", tone, 0.7), col, WARM)
    col = q.mix(q.m("MULTIPLY", q.m("POWER", g, 12.0), 0.6, clamp=True), col, (1.0, 0.93, 0.8))
    nt.links.new(col, em.inputs["Color"])
    nt.links.new(q.m("MULTIPLY", q.m("MULTIPLY", I, prof), 6.0), em.inputs["Strength"])
    return m


def stop_material(name="Остановка-свет", chan="охват", k=1.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt, em = _additive(name)
    q = N(nt)
    ck = _clock_node(nt)
    a, big = q.uv("uv")                       # a: 0 у основания/центра → 1 на краю; big — главная остановка
    R, seed = q.uv("par")
    reach = ck.outputs[chan]
    on = q.m("DIVIDE", q.m("SUBTRACT", reach, R), 12.0 * k, clamp=True)
    flash = q.tent(R, q.m("SUBTRACT", reach, 60.0 * k), 90.0 * k)            # вспышка в момент включения
    I = q.m("MULTIPLY", on, q.m("ADD", q.m("ADD", 1.0, q.m("MULTIPLY", ck.outputs["пульс"], 1.6)),
                                 q.m("MULTIPLY", flash, 5.0)))
    I = q.m("MULTIPLY", I, q.m("ADD", 1.0, q.m("MULTIPLY", big, 1.5)))
    fade = q.m("POWER", q.m("SUBTRACT", 1.0, a, clamp=True), 2.2)
    nt.links.new(q.mix(q.m("POWER", q.m("SUBTRACT", 1.0, a, clamp=True), 6.0), ORANGE, (1.0, 0.9, 0.72)),
                 em.inputs["Color"])
    nt.links.new(q.m("MULTIPLY", q.m("MULTIPLY", I, fade), q.m("MULTIPLY", 12.0, q.m("POWER", ck.outputs["яркость"], 2.0))),
                 em.inputs["Strength"])
    return m


def wave_material(name, gain, cloud_gain, noise_scale=0.012, w0=10.0, wk=0.07):
    """Кольцо ударной волны на горизонтальной плоскости (пелена облаков или дымка над крышами)."""
    m, nt, em = _additive(name)
    q = N(nt)
    ck = _clock_node(nt)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    dx = q.m("SUBTRACT", sep.outputs[0], STOP[0])
    dy = q.m("SUBTRACT", sep.outputs[1], STOP[1])
    r = q.m("SQRT", q.m("ADD", q.m("MULTIPLY", dx, dx), q.m("MULTIPLY", dy, dy)))
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 5.0
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    cloud = q.m("MULTIPLY", q.m("SUBTRACT", noise.outputs[0], 0.38), 3.0, clamp=True)
    cloud = q.m("POWER", cloud, 1.5)
    Rw = ck.outputs["кольцо"]
    width = q.m("ADD", w0, q.m("MULTIPLY", Rw, wk))
    d = q.m("SUBTRACT", Rw, r)                                    # >0 — волна уже прошла
    edge = q.m("POWER", q.m("SUBTRACT", 1.0, q.m("DIVIDE", q.m("ABSOLUTE", d), width), clamp=True), 2.0)
    tail = q.m("MULTIPLY", q.m("GREATER_THAN", d, 0.0),
               q.m("POWER", q.m("SUBTRACT", 1.0, q.m("DIVIDE", d, q.m("MULTIPLY", width, 7.0)), clamp=True), 3.0))
    ring = q.m("ADD", edge, q.m("MULTIPLY", tail, 0.35))
    ring = q.m("MULTIPLY", ring, q.m("ADD", 0.35, q.m("MULTIPLY", cloud, 1.6)))   # по облакам ярче
    I = q.m("MULTIPLY", q.m("MULTIPLY", ring, ck.outputs["сила"]), gain)
    I = q.m("ADD", I, q.m("MULTIPLY", cloud, cloud_gain))
    col = q.mix(q.m("MULTIPLY", edge, 1.0, clamp=True), (0.55, 0.62, 0.9), (1.0, 0.86, 0.66))
    nt.links.new(col, em.inputs["Color"])
    nt.links.new(I, em.inputs["Strength"])
    return m


# ════════════════════════════ геометрия потоков ════════════════════════════

LANES = {
    # класс: ([(смещение от оси, направление)], ширина ленты, яркость)
    "main": ([(-10.35, -1), (-6.2, -1), (-2.07, -1), (2.07, 1), (6.2, 1), (10.35, 1)], 1.5, 1.0),
    "street": ([(-1.7, -1), (1.7, 1)], 1.2, 0.9),
    "service": ([(0.0, 1)], 0.8, 0.45),
    "path": ([(0.0, 1)], 0.6, 0.35),
    "far": ([(-1.8, -1), (1.8, 1)], 2.2, 0.8),
}


def _ground(x, y, cls):
    if cls == "main" or location.KERB_S < y < location.KERB_N:
        return location.ROAD_Z + 0.06
    if y >= location.KERB_N:
        return location.ground_z(x, y) + 0.08
    return 0.09


class _Strips:
    def __init__(self):
        self.v, self.f, self.uv, self.par, self.par2 = [], [], [], [], []

    def quad(self, pts, uv, par, par2):
        n = len(self.v)
        self.v += pts
        self.f.append((n, n + 1, n + 2, n + 3))
        self.uv += uv
        self.par += par
        self.par2 += par2

    def obj(self, name, mat, c):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for lname, data in (("uv", self.uv), ("par", self.par), ("par2", self.par2)):
            layer = me.uv_layers.new(name=lname)
            flat = [x for p in data for x in p]
            layer.data.foreach_set("uv", flat)
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        c.objects.link(o)
        o.visible_shadow = False
        return o


def build_flows(root=None, width_k=1.0, classes=None, main_beam=True):
    """Ленты потоков и маркеры остановок. Возвращает (ленты, остановки).
    main_beam=False — без столба света над главной остановкой (для планов у самого павильона)."""
    c = kit.coll("Потоки", parent=root)
    rnd = random.Random(8)
    S = _Strips()
    for ln in network():
        if classes and ln["cls"] not in classes:
            continue
        lanes, w, inten = LANES[ln["cls"]]
        pts, dist = ln["pts"], ln["dist"]
        if len(pts) < 2:
            continue
        # нормали в вершинах
        nor = []
        for i in range(len(pts)):
            a, b = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy) or 1.0
            nor.append((-dy / L, dx / L))
        for off, dr in lanes:
            seed = rnd.random()
            # направление: «+» — от остановки (dist растёт), для этого знак сверяется с ходом линии
            hw = w * width_k / 2
            for i in range(len(pts) - 1):
                quad, uv, par = [], [], []
                for j, sgn in ((i, -1), (i + 1, -1), (i + 1, 1), (i, 1)):
                    x = pts[j][0] + nor[j][0] * (off + sgn * hw)
                    y = pts[j][1] + nor[j][1] * (off + sgn * hw)
                    quad.append((x, y, _ground(x, y, ln["cls"])))
                    uv.append((dist[j], float(sgn)))
                    par.append((math.dist(pts[j], STOP), seed))
                S.quad(quad, uv, par, [(float(dr), inten)] * 4)
    ribbons = S.obj("Потоки улиц", flow_material(), c)

    M = _Strips()
    for x, y, big in stops():
        R = math.dist((x, y), STOP)
        z = _ground(x, y, "stop") if not big else 0.05
        seed = rnd.random()
        h, w, rad = (46.0, 0.7, 7.0) if big else (22.0, 1.5, 6.0)
        b = 1.0 if big else 0.0
        zb = z + 2.95 if big else z                           # у главной столб растёт с крыши павильона
        for k in range(2 if (main_beam or not big) else 0):   # столб света: две скрещённые плоскости
            ax, ay = (w / 2, 0.0) if k == 0 else (0.0, w / 2)
            M.quad([(x - ax, y - ay, zb), (x + ax, y + ay, zb), (x + ax, y + ay, z + h), (x - ax, y - ay, z + h)],
                   [(0.0, b), (0.0, b), (1.0, b), (1.0, b)], [(R, seed)] * 4, [(1.0, 1.0)] * 4)
        n = 12                                                # пятно на земле
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            M.quad([(x, y, z + 0.04), (x, y, z + 0.04),
                    (x + rad * math.cos(a0), y + rad * math.sin(a0), z + 0.04),
                    (x + rad * math.cos(a1), y + rad * math.sin(a1), z + 0.04)],
                   [(0.25, b), (0.25, b), (1.0, b), (1.0, b)], [(R, seed)] * 4, [(1.0, 1.0)] * 4)
    marks = M.obj("Остановки-свет", stop_material(), c)
    log(f"потоки: {len(S.f)} граней лент, остановок {len(stops())}")
    return ribbons, marks


def build_waves(root=None):
    """Плоскости волны: пелена облаков (над ней стартует камера) и дымка над крышами."""
    c = kit.coll("Волна", parent=root)
    out = []
    for name, z, gain, cloud_gain, size in (("Волна в облаках", 150.0, 5.0, 0.06, 2600.0),
                                            ("Волна над крышами", 32.0, 1.6, 0.0, 2200.0)):
        me = bpy.data.meshes.new(name)
        s = size
        me.from_pydata([(-s, -s, z), (s, -s, z), (s, s, z), (-s, s, z)], [], [(0, 1, 2, 3)])
        me.materials.append(wave_material(name, gain, cloud_gain))
        o = bpy.data.objects.new(name, me)
        c.objects.link(o)
        o.visible_shadow = False
        out.append(o)
    return out


# ════════════════════════════ дальний город ════════════════════════════

def far_city(root=None):
    """Кварталы-коробки за краем карты OSM: тёмные дома с редкими тёплыми окнами и земля под ними."""
    c = kit.coll("Дальний город", parent=root)
    rnd = random.Random(21)
    _, xs, ys = _far_lines()
    walls, lit, ground = location.Mesh(), location.Mesh(), location.Mesh()
    x0, x1, y0 = FAR_BOX
    ground.quad((x0 - 600, y0 - 600, -0.2), (x1 + 600, y0 - 600, -0.2), (x1 + 600, -30.0, -0.2), (x0 - 600, -30.0, -0.2))
    street = 9.0
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys[1:], ys):                    # ys убывают
            cx, cy = (xa + xb) / 2, (ya + yb) / 2
            if OSM_BOX[0] - 20 < cx < OSM_BOX[1] + 20 and cy > OSM_BOX[2] - 10:
                continue
            if rnd.random() < 0.08:
                continue                                   # пустырь или сквер
            # квартал делится на 2–4 дома
            n = rnd.choice((1, 2, 2, 3))
            bx0, bx1 = xa + street, xb - street
            for i in range(n):
                hx0 = bx0 + (bx1 - bx0) * i / n + 1.5
                hx1 = bx0 + (bx1 - bx0) * (i + 1) / n - 1.5
                hy0, hy1 = ya + street + rnd.uniform(0, 6), yb - street - rnd.uniform(0, 6)
                h = rnd.choice((7, 9, 10, 13, 13, 16, 16, 19, 28))
                walls.box(hx0, hx1, hy0, hy1, -0.2, h)
                # окна: редкие светящиеся прямоугольники на стенах, обращённых к реке и на восток
                for _ in range(int((hx1 - hx0) * h / 55)):
                    wx = rnd.uniform(hx0 + 1, hx1 - 2.4)
                    wz = 2.0 + 3.0 * rnd.randrange(0, max(1, int((h - 3) / 3)))
                    lit.quad((wx, hy1 + 0.05, wz), (wx + 1.4, hy1 + 0.05, wz), (wx + 1.4, hy1 + 0.05, wz + 1.5),
                             (wx, hy1 + 0.05, wz + 1.5))
                for _ in range(int((hy1 - hy0) * h / 70)):
                    wy = rnd.uniform(hy0 + 1, hy1 - 2.4)
                    wz = 2.0 + 3.0 * rnd.randrange(0, max(1, int((h - 3) / 3)))
                    sx = hx1 + 0.05 if cx < 0 else hx0 - 0.05
                    lit.quad((sx, wy, wz), (sx, wy + 1.4, wz), (sx, wy + 1.4, wz + 1.5), (sx, wy, wz + 1.5))
    ground.obj("Земля дальнего города", location.flat("Асфальт дальний", (0.045, 0.047, 0.055), rough=0.85), c)
    walls.obj("Дома дальние", location.flat("Стены дальние", (0.06, 0.058, 0.062), rough=0.9), c)
    o = lit.obj("Окна дальние", location.flat("Окна дальние", (1, 0.7, 0.4), emit=(1.0, 0.62, 0.3), strength=2.2), c)
    o.visible_shadow = False
    return c


# ════════════════════════════ свечение, рендер, раскадровка ════════════════════════════

def glow(strength=0.9, threshold=1.3, size=0.55):
    """Свечение ярких линий в композиторе (в Eevee своего bloom нет). Не получилось — пишет в лог."""
    sc = bpy.context.scene
    try:
        ng = bpy.data.node_groups.new("Свечение потоков", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers")
        gl = ng.nodes.new("CompositorNodeGlare")
        out = ng.nodes.new("NodeGroupOutput")
        names = {s.name: s for s in gl.inputs}
        for key, val in (("Type", "Bloom"), ("Threshold", threshold), ("Strength", strength), ("Size", size),
                         ("Quality", "Medium")):
            if key in names:
                try:
                    names[key].default_value = val
                except Exception as e:  # noqa: BLE001
                    log(f"свечение: {key}: {e}")
        if hasattr(gl, "glare_type"):
            gl.glare_type = "BLOOM"
        ng.links.new(rl.outputs[0], gl.inputs[0])
        ng.links.new(gl.outputs[0], out.inputs[0])
        sc.compositing_node_group = ng
        sc.render.use_compositing = True
        log("свечение: входы узла Glare:", list(names))
    except Exception as e:  # noqa: BLE001
        log(f"свечение не собрано: {e}")


def draft_quality(sc=None):
    sc = sc or bpy.context.scene
    ee = sc.eevee
    for obj, name, val in ((ee, "taa_render_samples", 8), (ee, "volumetric_samples", 48),
                           (ee, "use_motion_blur", False), (sc.render, "use_motion_blur", False)):
        try:
            setattr(obj, name, val)
        except Exception as e:  # noqa: BLE001
            log(f"черновик: {name}: {e}")
    sc.render.resolution_percentage = 50


def render_range(f0, f1, cam_for, frames=None, folder=None, before=None):
    """Черновик: кадры f0..f1 (или список frames) в out/draft/frames/####.png, камера — cam_for(кадр)."""
    sc = bpy.context.scene
    draft_quality(sc)
    folder = Path(folder or DRAFT / "frames")
    folder.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    todo = list(frames) if frames else list(range(f0, f1 + 1))
    for i, f in enumerate(todo):
        sc.frame_set(f)
        sc.camera = cam_for(f)
        if before:
            before(f)
        sc.render.filepath = str(folder / f"{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        if i % 10 == 0 or i == len(todo) - 1:
            log(f"рендер {f} ({i + 1}/{len(todo)}), {time.time() - t0:.0f} с")


def sheet(f0, f1, path, step=12, cols=6, folder=None):
    """Раскадровка: каждый step-й кадр диапазона, подписи с номерами."""
    folder = Path(folder or DRAFT / "frames")
    fr = [f for f in range(f0, f1 + 1, step)]
    if fr[-1] != f1:
        fr.append(f1)
    imgs = []
    for f in fr:
        p = folder / f"{f:04d}.png"
        if p.exists():
            imgs.append((f, bpy.data.images.load(str(p))))
    if not imgs:
        return
    import numpy as np
    w, h = imgs[0][1].size
    tw, th = 480, int(480 * h / w)
    rows = math.ceil(len(imgs) / cols)
    canvas = np.zeros((rows * th, cols * tw, 4), dtype=np.float32)
    canvas[..., 3] = 1.0
    for i, (f, img) in enumerate(imgs):
        img.scale(tw, th)
        px = np.empty(tw * th * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(th, tw, 4)
        _stamp(px, f)
        r, cidx = divmod(i, cols)
        y0 = (rows - 1 - r) * th
        canvas[y0:y0 + th, cidx * tw:(cidx + 1) * tw] = px
        bpy.data.images.remove(img)
    out = bpy.data.images.new("лист", cols * tw, rows * th)
    out.pixels.foreach_set(canvas.ravel())
    sc = bpy.context.scene
    old = (sc.render.image_settings.file_format, sc.view_settings.view_transform)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 88
    sc.view_settings.view_transform = "Standard"
    out.save_render(str(path), scene=sc)
    sc.render.image_settings.file_format, sc.view_settings.view_transform = old
    bpy.data.images.remove(out)


_DIGITS = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
           "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
           "8": "111101111101111", "9": "111101111001111"}


def _stamp(px, number, scale=4):
    """Номер кадра в левом верхнем углу (цифры 3×5 точек)."""
    h = px.shape[0]
    x = 8
    px[h - 8 - 7 * scale:h - 4, 4:8 + len(str(number)) * 4 * scale] = (0, 0, 0, 1)
    for ch in str(number):
        bits = _DIGITS[ch]
        for r in range(5):
            for cidx in range(3):
                if bits[r * 3 + cidx] == "1":
                    y1 = h - 8 - r * scale
                    px[y1 - scale:y1, x + cidx * scale:x + (cidx + 1) * scale] = (1, 1, 0.3, 1)
        x += 4 * scale




# ════════════════════════════ город целиком (карта для S8 и дальний план S9–S10) ════════════════════════════
#
# Весь Нижний Новгород в тех же осях, что и локация (метры от павильона, X вдоль набережной): рельеф из
# ../data/dem_nn.npz (Волга и Ока — самые низкие места рельефа), улицы roads.json,
# маршруты автобусов route_ways.json, остановки stop_nodes.json. Там, где стоит подробная локация
# (прямоугольники HOLE), рельеф вырезан и плавно опущен к её уровню.

import numpy as np  # noqa: E402
from mathutils import Matrix  # noqa: E402

NN_DATA = HERE.parent / "data"
_G = location.SITE
_O_LAT, _O_LON = _G["origin"]["lat"], _G["origin"]["lon"]
_KX, _KY = _G["kx"], _G["ky"]
_RC, _RS = math.cos(math.radians(_G["rot_deg"])), math.sin(math.radians(_G["rot_deg"]))
TX0, TX1, TY0, TY1 = -24000.0, 13000.0, -19000.0, 14000.0      # прямоугольник карты в осях локации
STEP = 75.0                                                     # шаг сетки рельефа
MW = 2048                                                       # ширина маски воды в пикселях
HOLE = [(-500.0, 500.0, -460.0, -27.0), (-420.0, 420.0, -27.0, 140.0)]   # где стоит подробная локация
WATER_Z = location.WATER_Z
WATER_H = 63.0                                                  # высота над морем, ниже которой в рельефе — река
LANDMARKS = [(-1314.0, 545.0, 320.0), (-1638.0, 1228.0, 450.0)]   # собор и стадион на Стрелке: тут без коробок
CITY_C = (-6000.0, -2600.0)                                     # середина города для общего плана


def to_local(lat, lon):
    e = (np.asarray(lon, dtype=np.float64) - _O_LON) * _KX
    n = (np.asarray(lat, dtype=np.float64) - _O_LAT) * _KY
    return e * _RC + n * _RS, -e * _RS + n * _RC


def to_geo(x, y):
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    e, n = x * _RC - y * _RS, x * _RS + y * _RC
    return _O_LAT + n / _KY, _O_LON + e / _KX


def _load(name):
    import json
    return json.loads((NN_DATA / name).read_text(encoding="utf-8"))


def _inside_hole(x, y, margin=0.0):
    x, y = np.asarray(x), np.asarray(y)
    out = np.zeros(np.broadcast(x, y).shape, dtype=bool)
    for x0, x1, y0, y1 in HOLE:
        out |= (x > x0 - margin) & (x < x1 + margin) & (y > y0 - margin) & (y < y1 + margin)
    return out


def _hole_dist(x, y):
    d = None
    for x0, x1, y0, y1 in HOLE:
        dx = np.maximum(np.maximum(x0 - x, x - x1), 0.0)
        dy = np.maximum(np.maximum(y0 - y, y - y1), 0.0)
        dd = np.hypot(dx, dy)
        d = dd if d is None else np.minimum(d, dd)
    return d


LM_LAND_Z = WATER_Z + 5.0


def landmark_land():
    """Контур суши Стрелки и Канавина из landmarks.py (в осях локации) или None."""
    global LANDMARKS, LM_LAND_Z
    try:
        import landmarks
    except Exception:  # noqa: BLE001
        return None
    LM_LAND_Z = getattr(landmarks, "LAND_Z", LM_LAND_Z)
    pl = getattr(landmarks, "PLACES", {})
    if "cathedral" in pl and "stadium" in pl:
        LANDMARKS = [(pl["cathedral"][0], pl["cathedral"][1], 320.0), (pl["stadium"][0], pl["stadium"][1], 450.0)]
    ll = getattr(landmarks, "LAND_LL", None)
    if not ll:
        return None
    x, y = to_local([p[0] for p in ll], [p[1] for p in ll])
    return np.stack([x, y], 1)


def _in_poly(x, y, poly):
    """Точки внутри многоугольника (чёт-нечет), x и y — массивы одной формы."""
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    out = np.zeros(x.shape, dtype=bool)
    n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        cond = (y0 > y) != (y1 > y)
        xi = x0 + (y - y0) * (x1 - x0) / ((y1 - y0) or 1e-9)
        out ^= cond & (x < xi)
    return out


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


_CITY = {}


def city_data():
    """Рельеф, маска воды, улицы, маршруты с расстоянием по графу, остановки. Считается один раз."""
    if _CITY:
        return _CITY
    t0 = time.time()
    C = _CITY
    # ── рельеф ──
    z = np.load(NN_DATA / "dem_nn.npz")
    dm = z["dm"].astype(np.float32) / 10.0
    zoom, tx0, ty0 = int(z["z"]), int(z["tx0"]), int(z["ty0"])
    good = dm[dm > 0]
    dm[dm <= 0] = float(np.percentile(good, 2))

    def dem_at(x, y):
        lat, lon = to_geo(x, y)
        n = 2 ** zoom
        px = ((lon + 180.0) / 360.0 * n - tx0) * 256 - 0.5
        lr = np.radians(lat)
        py = ((1 - np.log(np.tan(lr) + 1 / np.cos(lr)) / np.pi) / 2 * n - ty0) * 256 - 0.5
        h, w = dm.shape
        px, py = np.clip(px, 0, w - 1.001), np.clip(py, 0, h - 1.001)
        i, j = np.floor(py).astype(int), np.floor(px).astype(int)
        fy, fx = py - i, px - j
        a, b = dm[i, j], dm[i, j + 1]
        c, d = dm[i + 1, j], dm[i + 1, j + 1]
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

    # ── вода: Волга и Ока — самые низкие места рельефа (их зеркало ~60 м, берега выше 63 м).
    #    Многоугольники water.json обрезаны рамкой выгрузки и не замыкаются, поэтому вода берётся из рельефа.
    PX = (TX1 - TX0) / MW
    MH = int(round((TY1 - TY0) / PX))
    gy, gx = np.mgrid[0:MH, 0:MW]
    Hm = dem_at(TX0 + (gx + 0.5) * PX, TY0 + (gy + 0.5) * PX)
    soft = np.clip((WATER_H + 0.6 - Hm) / 1.2, 0.0, 1.0).astype(np.float32)
    mask = (Hm < WATER_H).astype(np.uint8)
    C["mask"], C["mask_soft"], C["PX"], C["MH"] = mask, soft, PX, MH

    def water_at(x, y):
        c = np.clip(((np.asarray(x) - TX0) / PX).astype(int), 0, MW - 1)
        r = np.clip(((np.asarray(y) - TY0) / PX).astype(int), 0, MH - 1)
        return mask[r, c] > 0

    C["water_at"] = water_at
    h_w = float(np.median(Hm[mask > 0]))
    # ── сетка высот ──
    xs = np.arange(TX0, TX1 + 0.1, STEP)
    ys = np.arange(TY0, TY1 + 0.1, STEP)
    X, Y = np.meshgrid(xs, ys)
    H = dem_at(X, Y)
    Wt = water_at(X, Y)
    Z = np.maximum(H - h_w + WATER_Z + 1.2, WATER_Z + 1.2)
    w = _smooth(_hole_dist(X, Y) / 420.0)
    Z = np.where(Wt, WATER_Z - 0.3, -0.6 + (Z + 0.6) * w)
    # Стрелку и Канавино строит landmarks.py (своя низкая земля): там рельеф опускаем под неё
    lp = landmark_land()
    if lp is not None:
        inside = _in_poly(X, Y, lp)
        Z = np.where(inside, np.minimum(Z, LM_LAND_Z - 1.0), Z)
        C["lm_poly"] = lp
    C.update(xs=xs, ys=ys, X=X, Y=Y, Z=Z.astype(np.float32), W=Wt, h_w=h_w)
    log(f"город: рельеф {Z.shape}, уровень воды {h_w:.1f} м, воды {Wt.mean() * 100:.0f} %, {time.time() - t0:.1f} с")

    # ── улицы ──
    roads = []
    for el in _load("roads.json")["elements"]:
        g = el["geometry"]
        x, y = to_local([q["lat"] for q in g], [q["lon"] for q in g])
        roads.append(np.stack([x, y], 1))
    C["roads"] = roads
    # ── маршруты: граф по общим точкам, расстояние от остановки ──
    rw = _load("route_ways.json")
    ways, idx, nodes = [], {}, []
    for w_ in rw.values():
        g = [p for p in w_["g"] if 56.15 < p[0] < 56.5 and 43.6 < p[1] < 44.25]
        if len(g) < 2:
            continue
        ids = []
        for la, lo in g:
            k = (round(la, 5), round(lo, 5))
            if k not in idx:
                idx[k] = len(nodes)
                nodes.append(k)
            ids.append(idx[k])
        ways.append(ids)
    nodes = np.array(nodes)
    nx_, ny_ = to_local(nodes[:, 0], nodes[:, 1])
    P = np.stack([nx_, ny_], 1)
    adj = {}
    for ids in ways:
        for a, b in zip(ids, ids[1:]):
            if a != b:
                wgt = float(np.hypot(*(P[a] - P[b])))
                adj.setdefault(a, []).append((b, wgt))
                adj.setdefault(b, []).append((a, wgt))
    kd = kdtree.KDTree(len(P))
    for i, (x, y) in enumerate(P):
        kd.insert((x, y, 0.0), i)
    kd.balance()
    # концы путей, не попавшие на общий узел, сшиваются с ближайшим (до 25 м)
    for ids in ways:
        own = set(ids)
        for e in (ids[0], ids[-1]):
            for _, j, d in kd.find_n((P[e][0], P[e][1], 0.0), 4):
                if j not in own and d < 25.0:
                    adj.setdefault(e, []).append((j, d))
                    adj.setdefault(j, []).append((e, d))
                    break
    src = kd.find((STOP_ROAD[0], STOP_ROAD[1], 0.0))[1]
    dist = {src: 0.0}
    heap = [(0.0, src)]
    while heap:
        d, a = heapq.heappop(heap)
        if d > dist.get(a, 1e18):
            continue
        for b, wgt in adj.get(a, ()):
            nd = d + wgt
            if nd < dist.get(b, 1e18):
                dist[b] = nd
                heapq.heappush(heap, (nd, b))
    D = np.array([dist.get(i, 1.35 * float(np.hypot(*P[i]))) for i in range(len(P))])
    C["routes"] = [(P[ids], D[ids]) for ids in ways]
    C["route_kd"], C["route_D"] = kd, D
    log(f"город: маршрутов {len(ways)}, узлов {len(P)}, без пути {len(P) - len(dist)}, "
        f"даль по графу до {D.max() / 1000:.1f} км")
    # ── «застроенность»: плотность улиц и маршрутов, размытая на ~250 м (свечение города на карте) ──
    pts = []
    for p in roads + [r[0] for r in C["routes"]]:
        d = p[1:] - p[:-1]
        seg = np.hypot(d[:, 0], d[:, 1])
        for i in np.nonzero(seg > 1.0)[0]:
            t = np.arange(0, seg[i], 20.0) / seg[i]
            pts.append(p[i] + d[i][None] * t[:, None])
    pts = np.vstack(pts)
    cc = np.clip(((pts[:, 0] - TX0) / PX).astype(int), 0, MW - 1)
    rr = np.clip(((pts[:, 1] - TY0) / PX).astype(int), 0, MH - 1)
    U = np.zeros((MH, MW), dtype=np.float32)
    np.add.at(U, (rr, cc), 1.0)

    def box(a, r):
        for ax in (0, 1):
            cs = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in (0, 1)], mode="edge"), axis=ax)
            a = (np.take(cs, np.arange(2 * r + 1, cs.shape[ax]), axis=ax) -
                 np.take(cs, np.arange(0, cs.shape[ax] - 2 * r - 1), axis=ax)) / (2 * r + 1)
        return a

    U = box(box(U, 16), 16)
    U = np.clip(U / np.percentile(U[U > 0], 80), 0, 1) * (mask == 0)
    C["urban"] = U.astype(np.float32)
    # ── остановки ──
    st = [v[:2] for v in _load("stop_nodes.json").values() if 56.15 < v[0] < 56.5 and 43.6 < v[1] < 44.25]
    st = np.array(st)
    sx, sy = to_local(st[:, 0], st[:, 1])
    C["stops"] = np.stack([sx, sy], 1)
    log(f"город: улиц {len(roads)}, остановок {len(st)}, всего {time.time() - t0:.1f} с")
    return C


def terrain_z(x, y):
    """Высота карты города (с вырезом и спуском к локации) в точках x, y."""
    C = city_data()
    xs, ys, Z = C["xs"], C["ys"], C["Z"]
    fx = np.clip((np.asarray(x, dtype=np.float64) - TX0) / STEP, 0, len(xs) - 1.001)
    fy = np.clip((np.asarray(y, dtype=np.float64) - TY0) / STEP, 0, len(ys) - 1.001)
    j, i = np.floor(fx).astype(int), np.floor(fy).astype(int)
    tx, ty = fx - j, fy - i
    return ((Z[i, j] * (1 - tx) + Z[i, j + 1] * tx) * (1 - ty) + (Z[i + 1, j] * (1 - tx) + Z[i + 1, j + 1] * tx) * ty)


def _np_obj(name, verts, faces, c, mat=None, uvs=None):
    """Меш из массивов: verts (N,3), faces (M,k); uvs — {имя: (M*k, 2)} по углам граней."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts, dtype=np.float64).tolist(), [], np.asarray(faces).tolist())
    for lname, uv in (uvs or {}).items():
        layer = me.uv_layers.new(name=lname)
        layer.data.foreach_set("uv", np.asarray(uv, dtype=np.float32).ravel())
    if mat is not None:
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    c.objects.link(o)
    return o


def _mask_image():
    C = city_data()
    name = "Маска воды города"
    img = bpy.data.images.get(name)
    if img:
        return img
    m = C["mask"].astype(np.float32)
    img = bpy.data.images.new(name, MW, C["MH"], alpha=False, float_buffer=False)
    px = np.ones(m.size * 4, dtype=np.float32)
    px[0::4] = C["mask_soft"].ravel()
    px[1::4] = C["urban"].ravel()
    px[2::4] = 0.0
    img.pixels.foreach_set(px)
    path = kit.OUT / "cache" / "city_mask.png"           # вода (R) и застроенность (G) — файлом, чтобы жило в .blend
    path.parent.mkdir(parents=True, exist_ok=True)
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    img = bpy.data.images.load(str(path))
    img.name = name
    img.colorspace_settings.name = "Non-Color"
    return img


def terrain_material():
    m = bpy.data.materials.get("Город земля")
    if m:
        return m
    m = bpy.data.materials.new("Город земля")
    m.use_nodes = True
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    q = N(nt)
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "карта"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _mask_image()
    tex.interpolation = "Linear"
    tex.extension = "EXTEND"
    nt.links.new(uvn.outputs[0], tex.inputs[0])
    sepc = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex.outputs["Color"], sepc.inputs[0])
    wet = q.m("MULTIPLY", q.m("SUBTRACT", sepc.outputs[0], 0.35), 3.4, clamp=True)
    urb = sepc.outputs[1]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.004
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    snow = q.m("MULTIPLY", q.m("SUBTRACT", noise.outputs[0], 0.3), 1.6, clamp=True)
    land = q.mix(snow, (0.035, 0.037, 0.045), (0.11, 0.115, 0.13))          # тонкий снег пятнами
    nt.links.new(q.mix(wet, land, (0.003, 0.005, 0.009)), b.inputs["Base Color"])
    nt.links.new(q.m("ADD", 0.9, q.m("MULTIPLY", wet, -0.8)), b.inputs["Roughness"])
    # город светится снизу тёплым (снег отражает фонари), лес и поля тёмные, вода темнее всего
    glowc = q.m("MULTIPLY", q.m("POWER", urb, 1.3), q.m("ADD", 0.35, q.m("MULTIPLY", snow, 1.3)))
    b.inputs["Emission Color"].default_value = (1.0, 0.6, 0.32, 1.0)
    nt.links.new(q.m("MULTIPLY", glowc, 0.11), b.inputs["Emission Strength"])
    return m


def _flat_emit(name, color, strength, soft=False):
    """Свет-подложка: излучение (soft — круглое пятно по UV «uv» от −1 до 1, складывается с фоном)."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt, em = _additive(name)
    em.inputs["Color"].default_value = (*color, 1.0)
    if soft:
        q = N(nt)
        u, v = q.uv("uv")
        r2 = q.m("ADD", q.m("MULTIPLY", u, u), q.m("MULTIPLY", v, v))
        k = q.m("POWER", q.m("SUBTRACT", 1.0, r2, clamp=True), 2.0)
        nt.links.new(q.m("MULTIPLY", k, strength), em.inputs["Strength"])
    else:
        em.inputs["Strength"].default_value = strength
    return m


def _wall_material():
    m = bpy.data.materials.get("Город стены")
    if m:
        return m
    m = bpy.data.materials.new("Город стены")
    m.use_nodes = True
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    q = N(nt)
    u, v = q.uv("стена")
    cu, cv = q.m("FLOOR", q.m("DIVIDE", u, 3.3)), q.m("FLOOR", q.m("DIVIDE", v, 3.0))
    fu, fv = q.m("FRACT", q.m("DIVIDE", u, 3.3)), q.m("FRACT", q.m("DIVIDE", v, 3.0))
    win = q.m("MULTIPLY", q.m("MULTIPLY", q.m("GREATER_THAN", fu, 0.28), q.m("LESS_THAN", fu, 0.72)),
              q.m("MULTIPLY", q.m("GREATER_THAN", fv, 0.32), q.m("LESS_THAN", fv, 0.78)))
    win = q.m("MULTIPLY", win, q.m("GREATER_THAN", v, 2.4))
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(cu, comb.inputs[0])
    nt.links.new(cv, comb.inputs[1])
    nt.links.new(q.m("FLOOR", q.m("DIVIDE", q.m("ADD", sep.outputs[0], q.m("MULTIPLY", sep.outputs[1], 1.7)), 23.0)),
                 comb.inputs[2])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    nt.links.new(comb.outputs[0], wn.inputs["Vector"])
    lit = q.m("MULTIPLY", win, q.m("GREATER_THAN", wn.outputs["Value"], 0.64))
    warm = q.mix(q.m("GREATER_THAN", q.m("FRACT", q.m("MULTIPLY", wn.outputs["Value"], 13.0)), 0.75),
                 (1.0, 0.58, 0.26), (0.95, 0.82, 0.66))
    nt.links.new(q.mix(win, (0.05, 0.05, 0.056), (0.012, 0.014, 0.02)), b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    nt.links.new(warm, b.inputs["Emission Color"])
    nt.links.new(q.m("MULTIPLY", lit, 2.4), b.inputs["Emission Strength"])
    return m


def _width(d, k, lo, hi):
    return np.clip(np.asarray(d) * k, lo, hi)


def _ribbons(polys, wfun, lift_k=0.0025, step=40.0, skip_hole=True):
    """Ленты вдоль полилиний по рельефу. polys — [(pts (n,2), dist (n,))].
    Возвращает вершины, грани, uv (расстояние вдоль, поперёк −1..1), R (до остановки) по углам."""
    V, F, UV = [], [], []
    n = 0
    for pts, dist in polys:
        seg = np.hypot(*(pts[1:] - pts[:-1]).T)
        k = np.maximum(1, np.ceil(seg / step).astype(int))
        P, Dd = [pts[:1]], [dist[:1]]
        for i in range(len(seg)):
            t = (np.arange(1, k[i] + 1) / k[i])[:, None]
            P.append(pts[i] + (pts[i + 1] - pts[i]) * t)
            Dd.append(dist[i] + (dist[i + 1] - dist[i]) * t[:, 0])
        P, Dd = np.vstack(P), np.concatenate(Dd)
        if len(P) < 2:
            continue
        keep = ~_inside_hole(P[:, 0], P[:, 1], 6.0) if skip_hole else np.ones(len(P), bool)
        tg = np.gradient(P, axis=0)
        L = np.hypot(tg[:, 0], tg[:, 1])
        L[L == 0] = 1.0
        nr = np.stack([-tg[:, 1] / L, tg[:, 0] / L], 1)
        R = np.hypot(P[:, 0] - STOP[0], P[:, 1] - STOP[1])
        w = wfun(R) / 2
        z = terrain_z(P[:, 0], P[:, 1]) + 0.5 + R * lift_k
        A = np.column_stack([P - nr * w[:, None], z])
        B = np.column_stack([P + nr * w[:, None], z])
        good = np.nonzero(keep[:-1] & keep[1:])[0]
        for i in good:
            V += [A[i], A[i + 1], B[i + 1], B[i]]
            F.append((n, n + 1, n + 2, n + 3))
            UV += [(Dd[i], -1.0), (Dd[i + 1], -1.0), (Dd[i + 1], 1.0), (Dd[i], 1.0)]
            n += 4
    return np.array(V), np.array(F), np.array(UV)


def city_terrain(c):
    C = city_data()
    X, Y, Z = C["X"], C["Y"], C["Z"]
    ny, nx = X.shape
    V = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
    ii, jj = np.meshgrid(np.arange(ny - 1), np.arange(nx - 1), indexing="ij")
    a = (ii * nx + jj).ravel()
    F = np.stack([a, a + 1, a + nx + 1, a + nx], 1)
    cx = (X[:-1, :-1] + STEP / 2).ravel()
    cy = (Y[:-1, :-1] + STEP / 2).ravel()
    F = F[~_inside_hole(cx, cy)]
    fv = F.ravel()
    uv = np.column_stack([(V[fv, 0] - TX0) / (TX1 - TX0), (V[fv, 1] - TY0) / (TY1 - TY0)])
    o = _np_obj("Город рельеф", V, F, c, terrain_material(), {"карта": uv})
    try:
        o.data.shade_smooth()
    except Exception:  # noqa: BLE001
        pass
    return o


def city_streets(c):
    """Улицы — тусклые тёплые ленты, фонари — мягкие точки вдоль них."""
    C = city_data()
    polys = [(p, np.zeros(len(p))) for p in C["roads"]]
    V, F, UV = _ribbons(polys, lambda R: _width(R, 0.0045, 3.5, 30.0), lift_k=0.002, step=60.0)
    o = _np_obj("Город улицы", V, F, c, _flat_emit("Город улицы", (1.0, 0.56, 0.24), 0.15), {"uv": UV})
    o.visible_shadow = False
    rnd = np.random.default_rng(7)
    pts = []
    for p in C["roads"] + [r[0] for r in C["routes"]]:
        d = p[1:] - p[:-1]
        seg = np.hypot(d[:, 0], d[:, 1])
        for i in np.nonzero(seg > 1.0)[0]:
            k = int(seg[i] // 55) + (1 if rnd.random() < (seg[i] % 55) / 55 else 0)
            if k == 0:
                continue
            t = (np.arange(k) + rnd.random(k)) / k
            q = p[i] + d[i] * t[:, None]
            nrm = np.array([-d[i][1], d[i][0]]) / seg[i]
            side = rnd.choice((-1.0, 1.0), k) * rnd.uniform(9, 16, k)
            pts.append(q + nrm[None] * side[:, None])
    pts = np.vstack(pts)
    pts = pts[~_inside_hole(pts[:, 0], pts[:, 1], 20.0) & ~C["water_at"](pts[:, 0], pts[:, 1])]
    R = np.hypot(pts[:, 0] - STOP[0], pts[:, 1] - STOP[1])
    s = _width(R, 0.0028, 1.4, 20.0) * rnd.uniform(0.7, 1.2, len(R))
    z = terrain_z(pts[:, 0], pts[:, 1]) + 0.6 + R * 0.0022
    off = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], dtype=float)
    V = (pts[:, None, :] + off[None] * s[:, None, None]).reshape(-1, 2)
    V = np.column_stack([V, np.repeat(z, 4)])
    F = np.arange(len(V)).reshape(-1, 4)
    o2 = _np_obj("Город фонари", V, F, c, _flat_emit("Город фонари", (1.0, 0.62, 0.30), 3.0, soft=True),
                 {"uv": np.tile(off, (len(pts), 1))})
    o2.visible_shadow = False
    log(f"город: фонарей {len(pts)}")
    return o, o2


def city_buildings(c, radius=None):
    """Кварталы: коробки домов у улиц и маршрутов, повёрнуты вдоль ближайшей улицы; крыши в снегу."""
    C = city_data()
    rnd = random.Random(31)
    kd_pts, tang = [], []
    for p in C["roads"] + [r[0] for r in C["routes"]]:
        d = p[1:] - p[:-1]
        seg = np.hypot(d[:, 0], d[:, 1])
        for i in np.nonzero(seg > 1.0)[0]:
            t = np.arange(0, seg[i], 22.0)
            kd_pts.append(p[i] + d[i][None] * (t / seg[i])[:, None])
            tang.append(np.repeat((d[i] / seg[i])[None], len(t), 0))
    kd_pts, tang = np.vstack(kd_pts), np.vstack(tang)
    kd = kdtree.KDTree(len(kd_pts))
    for i, (x, y) in enumerate(kd_pts):
        kd.insert((float(x), float(y), 0.0), i)
    kd.balance()
    g = 64.0
    gx, gy = np.meshgrid(np.arange(TX0 + 200, TX1 - 200, g), np.arange(TY0 + 200, TY1 - 200, g))
    sx = (gx + np.random.default_rng(3).uniform(-0.35, 0.35, gx.shape) * g).ravel()
    sy = (gy + np.random.default_rng(4).uniform(-0.35, 0.35, gy.shape) * g).ravel()
    ok = ~C["water_at"](sx, sy)
    Rst = np.hypot(sx - STOP[0], sy - STOP[1])
    inside = _inside_hole(sx, sy, 15.0)
    ok &= ~inside | ((Rst > 350.0) & (sy < location.KERB_S - 25.0))
    if radius:
        ok &= Rst < radius
    for lx, ly, lr in LANDMARKS:
        ok &= np.hypot(sx - lx, sy - ly) > lr
    if "lm_poly" in C:
        ok &= ~_in_poly(sx, sy, C["lm_poly"])
    sx, sy, inside = sx[ok], sy[ok], inside[ok]
    walls_v, walls_f, walls_uv, roof_v = [], [], [], []
    count = 0
    for x, y, ins in zip(sx, sy, inside):
        _, i, dr = kd.find((float(x), float(y), 0.0))
        if dr < 16.0 or rnd.random() > 0.92 * math.exp(-dr / 240.0):
            continue
        t = tang[i]
        if rnd.random() < 0.2:
            t = np.array([-t[1], t[0]])
        nrm = np.array([-t[1], t[0]])
        L, D = rnd.uniform(16, 44), rnd.uniform(11, 17)
        if math.hypot(x, y) < 3500:
            h = rnd.choice((10, 13, 13, 16, 16, 19, 22, 27))
        else:
            h = rnd.choice((9, 15, 15, 15, 27, 27, 30, 45, 15, 18))
        p0 = np.array([x, y])
        cs = np.array([p0 - t * L / 2 - nrm * D / 2, p0 + t * L / 2 - nrm * D / 2, p0 + t * L / 2 + nrm * D / 2,
                       p0 - t * L / 2 + nrm * D / 2])
        if C["water_at"](cs[:, 0], cs[:, 1]).any():
            continue
        if ins:
            z0, z1 = -0.3, -0.3 + h
        else:
            z0 = float(terrain_z(cs[:, 0], cs[:, 1]).min()) - 0.8
            z1 = z0 + h + 0.8
        n = len(walls_v)
        per = 0.0
        for k in range(4):
            a, b = cs[k], cs[(k + 1) % 4]
            seg = float(np.hypot(*(b - a)))
            walls_v += [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)]
            walls_uv += [(per, 0.0), (per + seg, 0.0), (per + seg, z1 - z0), (per, z1 - z0)]
            walls_f.append((n + 4 * k, n + 4 * k + 1, n + 4 * k + 2, n + 4 * k + 3))
            per += seg
        roof_v += [(q[0], q[1], z1) for q in cs]
        count += 1
    o = _np_obj("Город дома", walls_v, walls_f, c, _wall_material(), {"стена": walls_uv})
    rf = np.arange(len(roof_v)).reshape(-1, 4)
    o2 = _np_obj("Город крыши", roof_v, rf, c, location.flat("Город крыши", (0.34, 0.35, 0.38), rough=0.95,
                                                                            emit=(0.9, 0.75, 0.6), strength=0.05))
    log(f"город: домов {count}")
    return o, o2


def city_routes(c):
    """Маршруты автобусов: ленты с расстоянием по графу от нашей остановки; загораются волной."""
    C = city_data()
    rnd = random.Random(12)
    V, F, UV = _ribbons(C["routes"], lambda R: _width(R, 0.0105, 3.0, 85.0), lift_k=0.003, step=45.0)
    nf = len(F)
    base = np.floor(UV[0::4, 0] / 900.0)                 # куски маршрутов ~900 м: свой оттенок и направление
    sd = (np.abs(np.sin(base * 12.9898 + np.round(V[0::4, 0] / 2500.0) * 78.233)) * 43758.5453) % 1.0
    seeds = np.repeat(sd, 4)
    par2 = np.column_stack([np.repeat(np.where(sd < 0.5, -1.0, 1.0), 4), np.ones(nf * 4)])
    o = _np_obj("Город маршруты", V, F, c, flow_material(1400.0, "Поток города", k=18.0, chan="город"),
                {"uv": UV, "par": np.column_stack([UV[:, 0], seeds]), "par2": par2})
    o.visible_shadow = False
    S = C["stops"]
    S = S[~_inside_hole(S[:, 0], S[:, 1], 10.0)]
    kd, Dn = C["route_kd"], C["route_D"]
    M = _Strips()
    for x, y in S:
        _, i, d = kd.find((float(x), float(y), 0.0))
        Rg = float(Dn[i] + d)
        R = math.hypot(x - STOP[0], y - STOP[1])
        rad = float(np.clip(0.0065 * R, 2.0, 48.0))
        z = float(terrain_z(x, y)) + 0.8 + R * 0.0032
        seed = rnd.random()
        n = 10
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            M.quad([(x, y, z), (x, y, z), (x + rad * math.cos(a0), y + rad * math.sin(a0), z),
                    (x + rad * math.cos(a1), y + rad * math.sin(a1), z)],
                   [(0.0, 0.0), (0.0, 0.0), (1.0, 0.0), (1.0, 0.0)], [(Rg, seed)] * 4, [(1.0, 1.0)] * 4)
    o2 = M.obj("Город остановки", stop_material("Остановка города", chan="город", k=18.0), c)
    log(f"город: граней маршрутов {nf}, остановок {len(S)}")
    return o, o2


def beacon(c):
    """Кольца над нашей остановкой на общем плане: пульсируют на доли, гаснут при наезде (канал «маяк»)."""
    m, nt, em = _additive("Маяк остановки")
    q = N(nt)
    ck = _clock_node(nt)
    a, _ = q.uv("uv")
    ring = q.m("POWER", q.m("SUBTRACT", 1.0, q.m("ABSOLUTE", q.m("SUBTRACT", q.m("MULTIPLY", a, 2.0), 1.0)), clamp=True), 2.0)
    I = q.m("MULTIPLY", ring, q.m("MULTIPLY", ck.outputs["маяк"], q.m("ADD", 1.0, q.m("MULTIPLY", ck.outputs["пульс"], 2.0))))
    em.inputs["Color"].default_value = (1.0, 0.72, 0.38, 1.0)
    nt.links.new(q.m("MULTIPLY", I, 9.0), em.inputs["Strength"])
    S = _Strips()
    n = 48
    for r0, r1, z in ((260.0, 360.0, 3.0), (80.0, 125.0, 3.2)):
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            S.quad([(STOP[0] + r0 * math.cos(a0), STOP[1] + r0 * math.sin(a0), z),
                    (STOP[0] + r1 * math.cos(a0), STOP[1] + r1 * math.sin(a0), z),
                    (STOP[0] + r1 * math.cos(a1), STOP[1] + r1 * math.sin(a1), z),
                    (STOP[0] + r0 * math.cos(a1), STOP[1] + r0 * math.sin(a1), z)],
                   [(0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (0.0, 0.0)], [(0.0, 0.0)] * 4, [(1.0, 1.0)] * 4)
    return S.obj("Маяк остановки", m, c)


def city(root=None, parts=("terrain", "streets", "buildings", "routes")):
    """Карта города в сцене. Возвращает коллекцию «Город»."""
    c = kit.coll("Город", parent=root)
    t0 = time.time()
    city_data()
    if "terrain" in parts:
        city_terrain(c)
    if "streets" in parts:
        city_streets(c)
    if "buildings" in parts:
        city_buildings(c)
    if "routes" in parts:
        city_routes(c)
    log(f"город собран за {time.time() - t0:.1f} с")
    return c


def hide_far_bank():
    """Полоса «дальнего берега» локации перекрыла бы настоящую Волгу карты — в сценах с картой её нет."""
    for name in ("Дальний берег",):
        o = bpy.data.objects.get(name)
        if o:
            o.hide_render = True
            o.hide_viewport = True


def key_hidden(obj, keys):
    """keys — [(кадр, скрыт?)]: видимость в рендере ключами."""
    for f, h in keys:
        obj.hide_render = h
        obj.keyframe_insert("hide_render", frame=f)


def fog_keys(keys):
    """Плотность морозной дымки локации ключами: [(кадр, плотность)]."""
    m = bpy.data.materials.get("Дымка")
    if not m:
        return
    for n in m.node_tree.nodes:
        if n.bl_idname == "ShaderNodeVolumeScatter":
            for f, v in keys:
                n.inputs["Density"].default_value = v
                n.inputs["Density"].keyframe_insert("default_value", frame=f)


# ════════════════════════════ режиссура S8 ════════════════════════════
#
# 606–681  весь город сверху: удар, по маршрутам от нашей остановки разбегается волна, загораются
#          только линии автобусов, на доли по ним бегут вспышки; камера медленно опускается.
# 682–727  резкий наезд: камера падает к остановке «Рождественская улица», разворачивается вдоль
#          набережной и приземляется ровно в начальную точку плана A сцены S9 (ride.cam_a(0)).

ZOOM0 = BEATS[5] if len(BEATS) > 5 else F0 + 76          # 682 — доля, с которой начинается наезд
D_HOLD = (19500.0, 16500.0)                               # расстояние камеры до цели на общем плане
PITCH0 = math.radians(-84.0)
PSI_N = math.atan2(_RC, _RS)                              # направление на север в осях локации


def _ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def _reach(f):
    """Радиус, до которого волна уже зажгла улицы у остановки (м)."""
    k = f - F0
    return 0.0 if k < 0 else 780.0 * (1 - math.exp(-k / 26.0)) + 9.0 * k


# Разгон после удара: город сначала «застыл в пробке» (линии еле тлеют, ничего не бежит), потом на каждую
# долю такта движение по маршрутам ускоряется, и загорается всё больше линий (от нашей остановки наружу).
# Ступени — по долям S8 (timing.beats_in): 606 удар, 622, 637, 652, 667 — разгон, с 682 — наезд.
RAMP_SPEED = [0.0, 0.35, 1.3, 3.2, 7.0]                # скорость штрихов (канал «ход» за кадр) после долей 622…667
RAMP_REACH = [0.0, 2200.0, 7000.0, 15000.0, 34000.0]   # докуда зажглись маршруты, м по графу


def _ramp(f, levels, ease_frames):
    """Ступени levels на долях BEATS[0..]: после каждой доли значение плавно (ease_frames) идёт к следующей."""
    v = levels[0]
    for i, b in enumerate(BEATS[1:len(levels)]):
        if f >= b:
            v = levels[i] + (levels[i + 1] - levels[i]) * _ease((f - b) / ease_frames)
    return v


def _city_reach(f):
    """Расстояние по маршрутам, докуда загорелись линии (м)."""
    return -500.0 if f < BEATS[1] else _ramp(f, RAMP_REACH, 11.0)


def speed_s8(f):
    if f < ZOOM0:
        return _ramp(f, RAMP_SPEED, 6.0)
    return RAMP_SPEED[-1] - (RAMP_SPEED[-1] - 1.1) * _ease((f - ZOOM0) / (F1 - ZOOM0))   # к стыку — как в S9


def travel_s8(f):
    """Путь штрихов (канал «ход») к кадру f — ride.py продолжает его же."""
    s = 0.0
    for k in range(F0, f):
        s += speed_s8(k)
    return s


def zoom_g(f):
    """Доля наезда 0..1 (по логарифму расстояния): резкий старт на доле, мягкая посадка."""
    s = min(1.0, max(0.0, (f - ZOOM0) / (F1 - ZOOM0)))
    return 1 - (1 - s) ** 1.8


def pulse_s8(f):
    v = 0.0
    for i, b in enumerate(BEATS):
        if f >= b and i > 0:                          # на ударе город ещё стоит; дальше доли всё сильнее
            v = max(v, min(1.0, 0.25 + 0.2 * i) * math.exp(-(f - b) / 4.5))
    return v


def band_s8(f):                                      # вспышка доли бежит от остановки по маршрутам
    last = max([b for b in BEATS[1:] if b <= f], default=None)
    return -1000.0 if last is None else (f - last) * (20.0 + 6.0 * BEATS.index(last)) - 30.0


def bright_s8(f):                                    # у земли ленты тише, к стыку с S9 — как там (0,2)
    return 1.0 - 0.8 * _ease((zoom_g(f) - 0.55) / 0.45)


def _bake_s8():
    def ring(f):
        k = f - F0
        return -100.0 if k < 0 else 36000.0 * (1 - math.exp(-k / 13.0))

    def force(f):
        return 0.0 if f < F0 else 1.4 * math.exp(-(f - F0) / 22.0)

    def mark(f):
        return _ease((f - F0 - 6) / 14.0) * (1 - _ease(zoom_g(f) / 0.35))

    a, b = F0 - 2, F1 + 2
    bake("ход", travel_s8, a, b)
    bake("охват", _reach, a, b)
    bake("город", _city_reach, a, b)
    bake("пульс", pulse_s8, a, b)
    bake("доля", band_s8, a, b)
    bake("кольцо", ring, a, b)
    bake("сила", force, a, b)
    bake("яркость", bright_s8, a, b)
    bake("маяк", mark, a, b)
    bake("хвост", lambda f: -1000.0, a, b)
    bake("фон", lambda f: 0.0 if f < F0 else 1.0 - _ease((zoom_g(f) - 0.4) / 0.5), a, b)


def _key_cam(cam, f, loc, look, lens, roll=0.0):
    """Ключ камеры: положение, взгляд на точку, линза (без тряски)."""
    cam.location = loc
    kit.aim(cam, look)
    if roll:
        cam.rotation_euler.rotate_axis("Z", roll)
    cam.data.lens = lens
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)
    cam.data.keyframe_insert("lens", frame=f)


def _fwd(theta, psi):
    return Vector((math.cos(theta) * math.cos(psi), math.cos(theta) * math.sin(psi), math.sin(theta)))


def _ang_lerp(a, b, t):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return a + d * t


def cam_pose_s8(f):
    """(положение, цель, линза, расстояние, направление, курс, наклон) камеры S8 на кадре f."""
    import ride
    loc1, look1, lens1 = ride.cam_a(0.0)
    loc1, look1 = Vector(loc1), Vector(look1)
    v1 = look1 - loc1
    D1 = v1.length
    th1 = math.asin(v1.z / D1)
    ps1 = math.atan2(v1.y, v1.x)
    C0 = Vector((CITY_C[0], CITY_C[1], 0.0))
    if f < ZOOM0:
        t = min(1.0, max(0.0, (f - F0) / (ZOOM0 - F0)))
        D = D_HOLD[0] + (D_HOLD[1] - D_HOLD[0]) * (1 - (1 - t) ** 2)
        D *= 1 - 0.035 * math.exp(-max(0, f - F0) / 3.0)      # толчок удара: камера коротко «падает» к карте
        fw = _fwd(PITCH0, PSI_N)
        return C0 - fw * D, C0, 24.0, D, fw, PSI_N, PITCH0
    g = zoom_g(f)
    D = math.exp(math.log(D_HOLD[1]) + (math.log(D1) - math.log(D_HOLD[1])) * g)
    T = C0.lerp(look1, _ease(g / 0.5))
    th = PITCH0 + (th1 - PITCH0) * _ease((g - 0.55) / 0.45)
    ps = _ang_lerp(PSI_N, ps1, _ease((g - 0.2) / 0.75))
    lens = 24.0 + (lens1 - 24.0) * _ease((g - 0.5) / 0.5)
    fw = _fwd(th, ps)
    return T - fw * D, T, lens, D, fw, ps, th


def cameras(root=None):
    """Одна камера S8: общий план города и резкий наезд к остановке."""
    c = kit.coll("Камеры S8", parent=root)
    cam = kit.camera("S8 город", (0, 0, 300), (0, 0, 0), lens=24.0, c=c)
    prev = None
    for f in range(F0 - 1, F1 + 2):
        loc, T, lens, D, fw, ps, th = cam_pose_s8(min(f, F1))
        cam.location = loc
        if f >= F1:
            kit.aim(cam, T)                               # ровно как план A в S9
        else:
            up = Vector((-math.sin(th) * math.cos(ps), -math.sin(th) * math.sin(ps), math.cos(th)))
            r = fw.cross(up).normalized()
            u = r.cross(fw)
            M = Matrix((r, u, -fw)).transposed()
            cam.rotation_euler = M.to_euler("XYZ", prev) if prev else M.to_euler("XYZ")
        prev = cam.rotation_euler.copy()
        cam.data.lens = lens
        cam.data.clip_start = max(0.05, D * 0.004)
        cam.data.clip_end = max(6000.0, D * 3.0)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        for p in ("lens", "clip_start", "clip_end"):
            cam.data.keyframe_insert(p, frame=f)
    return {"city": cam}


def cam_for(cams):
    return lambda f: cams["city"]


def markers(cuts):
    """Склейки маркерами шкалы времени: [(кадр, камера)] — чтобы .blend проигрывался с монтажом."""
    sc = bpy.context.scene
    for f, cam in cuts:
        mk = sc.timeline_markers.new(cam.name, frame=f)
        mk.camera = cam


def _flash():
    """Вспышка удара: кадр 606 приходит из белого (вставки S7 кончаются вспышкой); к стыку — экспозиция S9."""
    vs = bpy.context.scene.view_settings
    for f, v in ((F0 - 1, 3.2), (F0, 3.2), (F0 + 2, 1.6), (F0 + 7, 0.5), (F0 + 12, 0.4), (BARS[1] - 1, 0.4),
                 (BARS[1], 0.95), (BARS[1] + 6, 0.4), (ZOOM0, 0.4), (F1 - 6, 0.25), (F1 + 2, 0.25)):
        vs.exposure = v
        vs.keyframe_insert("exposure", frame=f)


def moon(root=None, keys=None):
    """Слабый лунный свет для рельефа карты (без теней); keys — [(кадр, сила)]."""
    d = bpy.data.lights.new("Луна", "SUN")
    d.color = (0.62, 0.7, 1.0)
    d.use_shadow = False
    d.angle = math.radians(2.0)
    try:
        d.volume_factor = 0.0
    except Exception:  # noqa: BLE001
        pass
    o = bpy.data.objects.new("Луна", d)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = (math.radians(58), 0.0, math.radians(-35))
    for f, e in (keys or [(0, 0.35)]):
        d.energy = e
        d.keyframe_insert("energy", frame=f)
    return o


def city_wave(c):
    """Кольцо ударной волны над городом (канал «кольцо», сила — «сила»)."""
    me = bpy.data.meshes.new("Волна над городом")
    s, z = 40000.0, 650.0
    me.from_pydata([(-s, -s, z), (s, -s, z), (s, s, z), (-s, s, z)], [], [(0, 1, 2, 3)])
    me.materials.append(wave_material("Волна над городом", 1.2, 0.0, noise_scale=0.00035, w0=120.0, wk=0.05))
    o = bpy.data.objects.new("Волна над городом", me)
    c.objects.link(o)
    o.visible_shadow = False
    return o


def build(with_people=True):
    """Сцена S8 целиком. Возвращает словарь камер."""
    sc = kit.setup(preview=True)
    sc.frame_start, sc.frame_end = F0, F1
    root = location.build(crowd=False)
    hide_far_bank()
    for e in getattr(location, "ERRORS", []):
        log("локация: " + e)
    # светлая суша Стрелки из landmarks.py сверху читается бледным пятном; в S8 её заменяет рельеф карты
    lm = bpy.data.objects.get("Стрелка и Канавино")
    if lm:
        lm.hide_render = True
    try:
        sc.eevee.volumetric_end = 500.0
    except Exception as e:  # noqa: BLE001
        log(f"S8: volumetric_end: {e}")
    fog_keys([(F0, 0.0), (F1 - 26, 0.0), (F1 - 6, 0.003), (F1 + 2, 0.003)])
    snow = bpy.data.objects.get("Снегопад")
    if snow:
        key_hidden(snow, [(F0 - 2, True), (F1 - 24, False)])
    gc = city(root)
    build_flows(main_beam=False)
    beacon(gc)
    wv = city_wave(gc)
    key_hidden(wv, [(F0 - 2, False), (ZOOM0 + 8, True)])
    moon(root, [(F0, 0.5), (ZOOM0 + 18, 0.5), (F1 - 8, 0.0)])
    _bake_s8()
    _flash()
    cams = cameras()
    if with_people:
        try:
            import ride
            ride.populate(F0 - 2)
        except Exception:  # noqa: BLE001
            import traceback
            log("люди и автобус S8 не собраны:\n" + traceback.format_exc())
    glow(strength=0.55, threshold=2.0)
    markers([(F0, cams["city"])])
    sc.camera = cams["city"]
    return cams


def render_draft(cams, frames=None):
    with kit.gpu_slot("Город S8"):
        render_range(F0, F1, cam_for(cams), frames=frames)


def main():
    import traceback
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("", encoding="utf-8")
    done = LOG.with_name("flows_done.txt")
    if done.exists():
        done.unlink()
    try:
        t0 = time.time()
        cams = build(with_people="--nopeople" not in args)
        log(f"сборка {time.time() - t0:.1f} с")
        if "--nosave" not in args:
            bpy.ops.wm.save_as_mainfile(filepath=str(kit.OUT / "flows.blend"))
        test = [a for a in args if a.startswith("--test=")]
        if test:
            frames = [int(x) for x in test[0].split("=")[1].split(",")]
            with kit.gpu_slot("Город S8 проверка"):
                render_range(F0, F1, cam_for(cams), frames=frames, folder=kit.OUT / "check" / "flows")
        elif "--norender" not in args:
            render_draft(cams)
            sheet(F0, F1, DRAFT / "sheet_S8.jpg")
        log("OK")
    except Exception:  # noqa: BLE001
        log(traceback.format_exc())
    done.write_text("done", encoding="utf-8")


if __name__ == "__main__":
    main()
