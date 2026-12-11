"""Плотная толпа в переполненном ПАЗе: расстановка по свободной площади салона и сборка пассажиров.

    import crowd_pack
    slots = crowd_pack.pack(seed=5, fixed=[...], holes=[(x, y, r)])   # места стоящих, оси автобуса
    src = crowd_pack.build(coll, slots, seats, log)                     # пассажиры в осях автобуса

Тело стоящего — капсула в плане: отрезок вдоль плеч (полудлина HALF) с радиусом R_BODY,
то есть 0,48 м в плечах и 0,28 м в глубину (пуховик). Капсулы не пересекаются между собой,
не задевают стоек, перегородок, сидений (вместе с ногами сидящих) и зоны, которую заметают
створки дверей при открытии и закрытии. Ступни целиком на одном уровне: пол, ступень колодца
или короб арки — человек не стоит поперёк ступени.

Расстановка жадная по мелкой сетке с перебором поворотов: так набивается проход в два ряда
(лицом к окнам и к сиденьям) плюс боком в просветах — как в час пик.
"""
import math
import random

import bus

R_BODY, HALF = 0.14, 0.10          # капсула тела
GAP = 0.005                        # допуск между телами (пуховики сжаты)
STEP = 0.035                       # шаг сетки кандидатов, м


# ---------------------------------------------------------------- геометрия салона
def floor_z(x, y):
    """Уровень опоры в точке салона: ступень колодца, короб арки или пол."""
    for x0, x1 in bus.DOOR_X.values():
        if x0 <= x <= x1 and y < -bus.HW + bus.WELL_D:
            return bus.Z_STEP1
    return bus.ground_z(x, y)


def _rects():
    """Запретные прямоугольники (x0, x1, y0, y1)."""
    r = []
    for s in bus.SEATS:
        x, y, _ = s["pos"]
        x1 = x + 0.52
        if s["side"] == "R":                                         # ноги сидящего упираются в перегородку двери
            x1 = min([x1] + [xs - 0.012 for xs in bus.STANCH_DOOR if x < xs < x1])
        r.append((x - 0.34, x1, y - 0.235, y + 0.235))               # сиденье, спинка и ноги сидящего
    for xs in bus.STANCH_DOOR:                                       # перегородки у дверей
        r.append((xs - 0.015, xs + 0.015, -bus.HW, bus.RAIL_Y_R - 0.02))
    r.append((bus.PART_X - 0.015, 9.0, -9.0, 9.0))                   # кабина
    r.append((-9.0, bus.BENCH_X + 0.24, -9.0, 9.0))                  # задний диван
    w = bus.HW - bus.WALL - 0.10                                     # запас на локти, рюкзаки и сумки
    r.append((-9.0, 9.0, w, 9.0))
    r.append((-9.0, bus.DOOR_X["rear"][0], -9.0, -w))
    r.append((bus.DOOR_X["rear"][1], bus.DOOR_X["front"][0], -9.0, -w))
    r.append((bus.DOOR_X["front"][1], 9.0, -9.0, -w))
    r.append((-9.0, 9.0, -9.0, -bus.HW + bus.LEAF_T + 0.02))        # закрытая створка
    return r


def _posts():
    """Стойки: (x, y, r)."""
    out = [(x, bus.RAIL_Y_L, 0.03) for x in bus.STANCH_L]
    out += [(x, bus.RAIL_Y_R, 0.03) for x in bus.STANCH_R]
    return out


def _leaf_sweep():
    """Точки, которые проходит створка каждой двери (с запасом на толщину и ручку)."""
    pts = []
    for key, (x0, x1) in bus.DOOR_X.items():
        xa, xb = x0 + 0.01, x1 - 0.01
        for i in range(21):
            loc, phi = bus.door_pose(i / 20.0, key)
            c, s = math.cos(phi), math.sin(phi)
            for j in range(13):
                for yy in (-bus.HW + 0.02, -bus.HW + bus.LEAF_T + 0.03):
                    px = xa + (xb - xa) * j / 12.0
                    pts.append((c * px - s * yy + loc[0], s * px + c * yy + loc[1], 0.035))
    return pts


AREAS = [   # (x0, x1, y0, y1, тег) — где можно стоять
    (-3.80, bus.PART_X, -0.66, 0.26, "проход"),
    (bus.DOOR_X["front"][0], bus.DOOR_X["front"][1], -bus.HW + 0.06, -0.40, "колодец 1"),
    (bus.DOOR_X["rear"][0], bus.DOOR_X["rear"][1], -bus.HW + 0.06, -0.40, "колодец 2"),
    (bus.DOOR_X["front"][1], bus.PART_X, -bus.HW + 0.06, -0.60, "у кабины"),
    (bus.BENCH_X + 0.24, bus.DOOR_X["rear"][0], -bus.HW + 0.06, bus.HW - 0.06, "задняя площадка"),
]


# ---------------------------------------------------------------- капсулы
def capsule(x, y, phi):
    """Отрезок плеч капсулы: лицо смотрит по (cos φ, sin φ), плечи поперёк."""
    sx, sy = -math.sin(phi) * HALF, math.cos(phi) * HALF
    return (x - sx, y - sy), (x + sx, y + sy)


def _seg_pt(a, b, p):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0.0 if L < 1e-12 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(ax + t * dx - p[0], ay + t * dy - p[1])


def _seg_seg(a, b, c, d):
    return min(_seg_pt(a, b, c), _seg_pt(a, b, d), _seg_pt(c, d, a), _seg_pt(c, d, b))


def _seg_rect(a, b, r):
    """Расстояние от отрезка до прямоугольника (выборкой по отрезку — для коротких плеч достаточно)."""
    x0, x1, y0, y1 = r
    best = 9.0
    for k in range(5):
        t = k / 4.0
        px, py = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        dx = max(x0 - px, 0.0, px - x1)
        dy = max(y0 - py, 0.0, py - y1)
        best = min(best, math.hypot(dx, dy))
    return best


class Packer:
    def __init__(self, holes=()):
        self.rects = _rects()
        self.posts = _posts() + _leaf_sweep() + list(holes)
        self.bodies = []          # (seg_a, seg_b)

    def free(self, x, y, phi, r=R_BODY):
        a, b = capsule(x, y, phi)
        for rc in self.rects:
            if _seg_rect(a, b, rc) < r:
                return False
        for px, py, pr in self.posts:
            if abs(px - x) < 0.6 and abs(py - y) < 0.6 and _seg_pt(a, b, (px, py)) < r + pr:
                return False
        for c, d in self.bodies:
            if abs(c[0] - x) < 0.7 and abs(c[1] - y) < 0.7 and _seg_seg(a, b, c, d) < 2 * R_BODY - GAP:
                return False
        # ступни на одном уровне (носки, пятки и бока)
        z = floor_z(x, y)
        if z > bus.Z_FLOOR + 0.01:                                   # на коробах колёсных арок не стоят
            return False
        fx, fy = math.cos(phi), math.sin(phi)
        for u, v in ((0.13, 0), (-0.09, 0), (0, 0.11), (0, -0.11)):
            if abs(floor_z(x + fx * u - fy * v, y + fy * u + fx * v) - z) > 1e-3:
                return False
        return True

    def add(self, x, y, phi):
        self.bodies.append(capsule(x, y, phi))


def why(P, x, y, phi, r=R_BODY):
    """Почему место занято (для лога)."""
    a, b = capsule(x, y, phi)
    for rc in P.rects:
        if _seg_rect(a, b, rc) < r:
            return f"прямоугольник {tuple(round(v, 2) for v in rc)}"
    for px, py, pr in P.posts:
        if _seg_pt(a, b, (px, py)) < r + pr:
            return f"точка ({px:.2f}, {py:.2f}, r {pr:.2f})"
    z = floor_z(x, y)
    fx, fy = math.cos(phi), math.sin(phi)
    for u, v in ((0.13, 0), (-0.09, 0), (0, 0.11), (0, -0.11)):
        if abs(floor_z(x + fx * u - fy * v, y + fy * u + fx * v) - z) > 1e-3:
            return "ступни на разных уровнях"
    return "свободно"


def _facings(tag, y, rnd):
    if tag == "проход":
        base = [-math.pi / 2, math.pi / 2] if y < -0.2 else [math.pi / 2, -math.pi / 2]
        base += [0.0, math.pi, math.pi / 4, -3 * math.pi / 4]
    elif tag.startswith("колодец"):
        base = [math.pi / 2, math.pi / 2 + 0.5, math.pi / 2 - 0.5, 0.0, math.pi]
    else:
        base = [0.0, math.pi, math.pi / 2, -math.pi / 2]
    return [b + rnd.uniform(-0.3, 0.3) for b in base]


def pack(seed=5, fixed=(), holes=(), areas=AREAS, log=None):
    """Места стоящих: список {pos, phi, area}. fixed — заранее поставленные [(x, y, φ, тег)],
    holes — пустоты (x, y, r): место камеры и т. п."""
    rnd = random.Random(seed)
    P = Packer(holes)
    out = []
    for x, y, phi, tag in fixed:
        P.add(x, y, phi)
        out.append({"pos": (x, y, floor_z(x, y)), "phi": phi, "area": tag, "fixed": True})
    cands = []
    for x0, x1, y0, y1, tag in areas:
        nx, ny = int((x1 - x0) / STEP) + 1, int((y1 - y0) / STEP) + 1
        for i in range(nx):
            for j in range(ny):
                x = x0 + i * STEP + rnd.uniform(-0.01, 0.01)
                y = y0 + j * STEP + rnd.uniform(-0.01, 0.01)
                cands.append((x + rnd.uniform(0, 0.03), y, x, tag))
    # жадно от кабины к хвосту: так тела ложатся вплотную друг к другу
    cands.sort(key=lambda c: (-c[0], c[1]))
    for _, y, x, tag in cands:
        for phi in _facings(tag, y, rnd):
            if P.free(x, y, phi):
                P.add(x, y, phi)
                out.append({"pos": (x, y, floor_z(x, y)), "phi": phi, "area": tag, "fixed": False})
                break
    if log:
        tags = {}
        for s in out:
            tags[s["area"]] = tags.get(s["area"], 0) + 1
        free_area = sum((a[1] - a[0]) * (a[3] - a[2]) for a in areas)
        log(f"толпа в салоне: стоят {len(out)} ({tags}), свободная площадь ≈{free_area:.1f} м², "
            f"плотность {len(out) / max(free_area, 0.1):.1f} чел/м²")
    return out


def check(slots):
    """Самопроверка: минимальные зазоры между капсулами и до препятствий (для лога)."""
    P = Packer()
    worst = 9.0
    for i, s in enumerate(slots):
        a, b = capsule(s["pos"][0], s["pos"][1], s["phi"])
        for t in slots[i + 1:]:
            c, d = capsule(t["pos"][0], t["pos"][1], t["phi"])
            worst = min(worst, _seg_seg(a, b, c, d) - 2 * R_BODY)
    return worst
