"""Объёмный снег локации: валы у бордюров, груды у столбов, покров газона, шапки на блоках и крышах.

    import snow
    snow.build(root)          # вызывает location.build(); сам по себе требует уже собранной геометрии места

Всё — обычные сетки с шумовым смещением (без модификаторов и частиц): мягкие края уходят под землю,
высота гуляет по шуму. Материал «Снег объёмный»: подповерхностное рассеяние, редкие блёстки-грани,
слой «грязь» (атрибут вершин) — серая мокрая каша со стороны дороги. Полигонов немного (~70 тыс.).
"""
import math
import random

import bpy
from mathutils import Vector, noise

import kit

_MATS = {}


# ---------------------------------------------------------------- сетка с атрибутом «грязь»
class SnowMesh:
    def __init__(self):
        self.v, self.f, self.d, self.ice = [], [], [], []
        self.solid = set()          # грани замкнутых кусков: их нормали не трогаем

    def grid(self, rows, closed=False):
        """rows — список рядов одинаковой длины, точка ряда: (x, y, z, грязь[, лёд])."""
        n0 = len(self.v)
        w = len(rows[0])
        for r in rows:
            for p in r:
                self.v.append(p[:3])
                self.d.append(p[3])
                self.ice.append(p[4] if len(p) > 4 else 0.0)
        for i in range(len(rows) - 1):
            for j in range(w - 1 + (1 if closed else 0)):
                j2 = (j + 1) % w
                a, b = n0 + i * w + j, n0 + i * w + j2
                self.f.append((a, b, b + w, a + w))

    def solid_part(self, verts, faces, dirt=0.0, ice=0.0):
        """Замкнутый кусок (ком, глыба) с готовыми гранями."""
        n0 = len(self.v)
        self.v += verts
        self.d += [dirt] * len(verts)
        self.ice += [ice] * len(verts)
        for f in faces:
            self.solid.add(len(self.f))
            self.f.append(tuple(n0 + i for i in f))

    def obj(self, name, c, mat, sharp=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        # нормали вверх: ряды могут идти в любую сторону
        flip = [p.index for p in me.polygons if p.normal.z < -0.05 and p.index not in self.solid]
        if flip:
            for i in flip:
                me.polygons[i].flip()
            me.update()
        for nm, vals in (("грязь", self.d), ("лёд", self.ice)):
            at = me.attributes.new(nm, "FLOAT", "POINT")
            at.data.foreach_set("value", vals)
        for p in me.polygons:
            p.use_smooth = True
        if sharp:                                   # угловатые сколы: острые рёбра по углу
            try:
                me.set_sharp_from_angle(angle=math.radians(sharp))
            except Exception:  # noqa: BLE001
                pass
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        c.objects.link(o)
        return o


def _n(x, y, s=1.0, seed=0.0):
    """Шум 0..1 в плоскости."""
    return 0.5 + 0.5 * noise.noise(Vector((x * s + seed * 17.1, y * s - seed * 9.3, seed * 3.7)))


def _fbm(x, y, z=0.0, s=3.0):
    return noise.fractal(Vector((x * s, y * s, z * s)), 0.6, 2.1, 3) * 0.5


# ---------------------------------------------------------------- материал
def material():
    if "snow" in _MATS:
        return _MATS["snow"]
    m = bpy.data.materials.new("Снег объёмный")
    m.use_nodes = True
    nt = m.node_tree
    b = kit.first(nt, "ShaderNodeBsdfPrincipled")
    N = kit.node

    tc = N(nt, "ShaderNodeTexCoord", -1600, 0)
    mp = N(nt, "ShaderNodeMapping", -1400, 0)
    mp.inputs["Scale"].default_value = (0.45, 0.45, 0.45)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    folder = kit.POLYHAVEN / "snow_02"

    def tex(key, cs):
        t = N(nt, "ShaderNodeTexImage", -1150, 0)
        t.image = kit.image(next(folder.glob(f"*{key}*")), cs)
        t.projection = "BOX"
        t.projection_blend = 0.3
        nt.links.new(mp.outputs[0], t.inputs["Vector"])
        return t

    col = tex("diff", "sRGB")
    rough = tex("rough", "Non-Color")
    nor = tex("nor_gl", "Non-Color")
    nm = N(nt, "ShaderNodeNormalMap", -800, -400)
    nm.inputs["Strength"].default_value = 0.8
    nt.links.new(nor.outputs["Color"], nm.inputs["Color"])

    # грязь: атрибут вершин, разбитый шумом
    at = N(nt, "ShaderNodeAttribute", -1150, 400)
    at.attribute_name = "грязь"
    nz = N(nt, "ShaderNodeTexNoise", -1150, 650)
    nz.inputs["Scale"].default_value = 1.6
    nz.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    dm = N(nt, "ShaderNodeMapRange", -900, 500)
    dm.inputs["From Min"].default_value, dm.inputs["From Max"].default_value = 0.35, 0.65
    nt.links.new(nz.outputs["Fac"], dm.inputs["Value"])
    dirt = N(nt, "ShaderNodeMath", -700, 450)
    dirt.operation, dirt.use_clamp = "MULTIPLY", True
    nt.links.new(at.outputs["Fac"], dirt.inputs[0])
    add = N(nt, "ShaderNodeMath", -560, 450)
    add.operation, add.use_clamp = "MULTIPLY_ADD", True
    nt.links.new(dm.outputs[0], add.inputs[0])
    add.inputs[1].default_value = 0.9
    add.inputs[2].default_value = 0.45
    nt.links.new(add.outputs[0], dirt.inputs[1])

    clean = N(nt, "ShaderNodeMix", -600, 150)
    clean.data_type, clean.blend_type = "RGBA", "MULTIPLY"
    clean.inputs["Factor"].default_value = 1.0
    nt.links.new(col.outputs["Color"], clean.inputs[6])
    clean.inputs[7].default_value = (0.93, 0.95, 1.0, 1.0)
    dcol = N(nt, "ShaderNodeMix", -380, 200)
    dcol.data_type = "RGBA"
    nt.links.new(dirt.outputs[0], dcol.inputs["Factor"])
    nt.links.new(clean.outputs[2], dcol.inputs[6])
    dcol.inputs[7].default_value = (0.17, 0.165, 0.16, 1.0)
    icol = N(nt, "ShaderNodeMix", -200, 250)
    icol.data_type = "RGBA"
    icef = N(nt, "ShaderNodeMath", -380, 380)
    icef.operation = "MULTIPLY"
    icef.inputs[1].default_value = 0.75
    nt.links.new(icef.outputs[0], icol.inputs["Factor"])
    nt.links.new(dcol.outputs[2], icol.inputs[6])
    icol.inputs[7].default_value = (0.16, 0.18, 0.21, 1.0)
    nt.links.new(icol.outputs[2], b.inputs["Base Color"])

    # блёстки: редкие ячейки Вороного — гладкая грань под случайным углом
    vor = N(nt, "ShaderNodeTexVoronoi", -1150, -700)
    vor.inputs["Scale"].default_value = 220.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    sep = N(nt, "ShaderNodeSeparateColor", -900, -700)
    nt.links.new(vor.outputs["Color"], sep.inputs[0])
    spk = N(nt, "ShaderNodeMath", -700, -700)
    spk.operation = "GREATER_THAN"
    spk.inputs[1].default_value = 0.975
    nt.links.new(sep.outputs[0], spk.inputs[0])
    nd = N(nt, "ShaderNodeMath", -560, -760)            # на грязи блёсток нет
    nd.operation, nd.use_clamp = "SUBTRACT", True
    nt.links.new(spk.outputs[0], nd.inputs[0])
    nt.links.new(dirt.outputs[0], nd.inputs[1])
    tilt = N(nt, "ShaderNodeVectorMath", -700, -950)
    tilt.operation = "SUBTRACT"
    nt.links.new(vor.outputs["Color"], tilt.inputs[0])
    tilt.inputs[1].default_value = (0.5, 0.5, 0.3)
    geo = N(nt, "ShaderNodeNewGeometry", -700, -1150)
    nadd = N(nt, "ShaderNodeVectorMath", -500, -1000)
    nadd.operation = "MULTIPLY_ADD"
    nt.links.new(tilt.outputs[0], nadd.inputs[0])
    nadd.inputs[1].default_value = (1.6, 1.6, 1.6)
    nt.links.new(geo.outputs["Normal"], nadd.inputs[2])
    nn = N(nt, "ShaderNodeVectorMath", -340, -1000)
    nn.operation = "NORMALIZE"
    nt.links.new(nadd.outputs[0], nn.inputs[0])
    nmix = N(nt, "ShaderNodeMix", -200, -700)
    nmix.data_type = "VECTOR"
    nt.links.new(nd.outputs[0], nmix.inputs["Factor"])
    nt.links.new(nm.outputs["Normal"], nmix.inputs[4])
    nt.links.new(nn.outputs[0], nmix.inputs[5])
    nt.links.new(nmix.outputs[1], b.inputs["Normal"])

    # шероховатость: снег матовый, грязь мокрая, блёстки гладкие
    r1 = N(nt, "ShaderNodeMapRange", -800, -150)
    r1.inputs["To Min"].default_value, r1.inputs["To Max"].default_value = 0.5, 0.85
    nt.links.new(rough.outputs["Color"], r1.inputs["Value"])
    r2 = N(nt, "ShaderNodeMix", -560, -150)
    r2.data_type = "FLOAT"
    nt.links.new(dirt.outputs[0], r2.inputs["Factor"])
    nt.links.new(r1.outputs[0], r2.inputs[2])
    r2.inputs[3].default_value = 0.22
    r3 = N(nt, "ShaderNodeMix", -380, -150)
    r3.data_type = "FLOAT"
    nt.links.new(nd.outputs[0], r3.inputs["Factor"])
    nt.links.new(r2.outputs[0], r3.inputs[2])
    r3.inputs[3].default_value = 0.04
    # ледяная корка (атрибут «лёд»): гладкая, тёмная, серо-голубая, почти без рассеяния
    ia = N(nt, "ShaderNodeAttribute", -560, -260)
    ia.attribute_name = "лёд"
    r4 = N(nt, "ShaderNodeMix", -200, -150)
    r4.data_type = "FLOAT"
    nt.links.new(ia.outputs["Fac"], r4.inputs["Factor"])
    nt.links.new(r3.outputs[0], r4.inputs[2])
    r4.inputs[3].default_value = 0.06
    nt.links.new(r4.outputs[0], b.inputs["Roughness"])

    # подповерхностное рассеяние (на грязи слабее)
    sw = N(nt, "ShaderNodeMath", -380, -400)
    sw.operation, sw.use_clamp = "MULTIPLY_ADD", True
    nt.links.new(dirt.outputs[0], sw.inputs[0])
    sw.inputs[1].default_value = -0.45
    sw.inputs[2].default_value = 0.5
    sw2 = N(nt, "ShaderNodeMath", -200, -400)
    sw2.operation, sw2.use_clamp = "MULTIPLY_ADD", True
    sw2.inputs[1].default_value = -0.45
    nt.links.new(sw.outputs[0], sw2.inputs[2])
    nt.links.new(sw2.outputs[0], b.inputs["Subsurface Weight"])
    b.inputs["Subsurface Radius"].default_value = (0.75, 0.9, 1.2)
    b.inputs["Subsurface Scale"].default_value = 0.035
    b.inputs["Specular IOR Level"].default_value = 0.55
    nt.links.new(ia.outputs["Fac"], icef.inputs[0])
    nt.links.new(ia.outputs["Fac"], sw2.inputs[0])
    _MATS["snow"] = m
    return m


# ---------------------------------------------------------------- формы
def ridge(sm, pts, width, height, ground, seed=0.0, step=0.22, segs=8, dirt=(0.0, 0.0), skew=0.0,
          taper=0.8, var=0.45, bump=0.018):
    """Вал вдоль ломаной pts [(x, y)]. Профиль — мягкий горб, края уходят под землю на 2 см.
    dirt — грязь (левый край, правый край) относительно хода ломаной; skew сдвигает гребень к краю."""
    path = [Vector((p[0], p[1], 0.0)) for p in pts]
    samples = []
    for a, b in zip(path, path[1:]):
        L = (b - a).length
        n = max(1, int(L / step))
        for i in range(n):
            samples.append(a + (b - a) * (i / n))
    samples.append(path[-1])
    total = sum((b - a).length for a, b in zip(path, path[1:]))
    s, rows = 0.0, []
    for k, p in enumerate(samples):
        if k:
            s += (p - samples[k - 1]).length
        q = samples[min(k + 1, len(samples) - 1)] - samples[max(k - 1, 0)]
        t = Vector((q.x, q.y, 0.0)).normalized()
        nrm = Vector((-t.y, t.x, 0.0))
        end = min(1.0, s / taper, (total - s) / taper) if taper else 1.0
        end = end * end * (3 - 2 * end)
        hv = height * (1.0 - var + var * _n(p.x, p.y, 0.45, seed)) * end
        wv = width * (0.85 + 0.3 * _n(p.x, p.y, 0.7, seed + 5)) * (0.55 + 0.45 * end)
        row = []
        for j in range(segs + 1):
            u = -1.0 + 2.0 * j / segs                     # −1 левый край, +1 правый
            uu = (u - skew) / (1.0 - skew if u > skew else 1.0 + skew)
            prof = max(0.0, 1.0 - uu * uu) ** 0.75
            off = nrm * (u * wv / 2)
            x, y = p.x + off.x, p.y + off.y
            z = ground(x, y) + hv * prof - 0.02 * (1 - prof)
            z += bump * (_fbm(x, y, s=4.0) + 1.5 * _fbm(x, y, 0.5, s=1.2)) * prof
            dd = dirt[0] + (dirt[1] - dirt[0]) * (u + 1) / 2
            row.append((x, y, z, dd))
        rows.append(row)
    sm.grid(rows)


def _lin(pts, x):
    """Кусочно-линейная интерполяция по точкам [(x, значение)] (значение — число или кортеж)."""
    if x <= pts[0][0]:
        return pts[0][1]
    for (xa, va), (xb, vb) in zip(pts, pts[1:]):
        if x <= xb:
            t = (x - xa) / max(1e-6, xb - xa)
            return tuple(a + (b - a) * t for a, b in zip(va, vb))
    return pts[-1][1]


def kerb_windrow(sm, x0, x1, kerb, side, ground, road_z, seed, h=(0.05, 0.40), out_max=0.7, keep=None,
                 inner=(0.18, 0.45), gaps=0.28):
    """Вал снега в углу между тротуаром и бордюром: снег сгребли с тротуара и отвалил плуг.
    side=+1 — тротуар на +Y от грани бордюра kerb (северная сторона), −1 — на −Y.
    Высота по длине 5–40 см с провалами почти до нуля; по длине — плоские сколы-грани (следы лопаты),
    сечение угловатое: гребень у бордюра, оплывшее плечо и срез плуга со стороны дороги,
    внизу у дороги ледяная корка и грязь. out_max(x) — насколько вал может выйти на дорогу (м)."""
    rnd = random.Random(int(seed * 1000) + 7)
    if x1 - x0 < 1.0:
        return []
    # опорные сечения через 0.25–0.7 м: между ними вал плоский — грани
    keys, x = [], x0
    while x < x1:
        n1 = _n(x, 0.0, 0.35, seed)
        n2 = _n(x, 0.0, 1.3, seed + 2)
        hh = h[0] + (h[1] - h[0]) * min(1.0, max(0.0, 2.0 * (0.55 * n1 + 0.45 * n2) - 0.6)) * rnd.uniform(0.55, 1.15)
        if _n(x, 0.0, 0.09, seed + 4) < gaps:                 # вал почти исчез (раскопали, проход)
            hh = h[0] * rnd.uniform(0.3, 0.9)
        if rnd.random() < 0.12:                               # выемка от лопаты
            hh *= rnd.uniform(0.35, 0.6)
        if keep:
            hh = min(hh, keep(x)[0])
        om = min(out_max(x) if callable(out_max) else out_max, 0.25 + 1.5 * hh)
        keys.append((x, (hh,
                         rnd.uniform(0.0, 0.2),                # гребень от грани бордюра в сторону тротуара
                         rnd.uniform(*inner),                  # насколько вал лежит на тротуаре
                         rnd.uniform(0.35, 0.75),              # плечо — доля высоты
                         om * rnd.uniform(0.5, 1.0),           # выход на дорогу
                         rnd.uniform(0.0, 1.0))))              # срез плуга: крутизна
        x += rnd.uniform(0.25, 0.7)
    keys.append((x1, keys[-1][1]))
    # концы — на нет
    keys[0] = (keys[0][0], (0.0,) + keys[0][1][1:])
    keys[-1] = (keys[-1][0], (0.0,) + keys[-1][1][1:])
    rows = []
    xs = [k[0] for k in keys]
    for i, xk in enumerate(xs):
        sub = [xk] if i == len(xs) - 1 else [xk, xk + (xs[i + 1] - xk) * 0.5]
        for x in sub:
            hh, crest, inn, sh, out, cut = _lin(keys, x)
            # профиль: (смещение от грани бордюра к тротуару, доля высоты) — ломаная, сверху вниз по смещению
            c1 = min(crest, inn - 0.08)
            prof = [(inn, None), (max(inn * 0.6, c1 + 0.04), 0.5 + 0.3 * cut), (c1, 1.0), (-0.04, 0.82),
                    (-out * 0.35, sh + 0.1), (-out * 0.6, sh * 0.8), (-out * (0.75 + 0.1 * cut), 0.12 + 0.15 * (1 - cut)),
                    (-out * 0.92, 0.03), (-out, None)]
            row = []
            wob = 0.06 * _fbm(x, kerb, 3.0, s=1.1)              # кромка вала гуляет поперёк
            for off, rel in prof:
                if off < -0.05:
                    off = min(-0.05, off + wob * (-off / max(0.05, out)))
                y = kerb + side * off
                g = ground(x, y)
                if rel is None:
                    z = g - 0.02
                else:
                    z = road_z + hh * rel
                    if z < g + 0.004:                       # на тротуаре низкий вал — только тонкий слой
                        z = g + (min(0.03, hh * 0.3) * rel if off >= 0 else -0.004)
                z += 0.012 * _fbm(x, y, s=6.0) + 0.02 * _fbm(x, y, 1.0, s=1.7) * (rel or 0)
                dirt = 0.15 if off >= 0 else min(1.0, 0.35 + 0.8 * (-off / max(0.05, out)))
                ice = 0.9 * _n(x, y, 2.5, seed + 9) if (off < 0 and (rel or 0) < 0.05) else 0.0
                row.append((x, y, z, dirt, ice))
            rows.append(row)
    sm.grid(rows)
    return keys


_ICO = None


def _ico():
    global _ICO
    if _ICO is None:
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        _ICO = ([tuple(v.co) for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces])
        bm.free()
    return _ICO


def chunk(sm, x, y, z, size, rnd, dirt=0.3, ice=0.0, flat=0.6):
    """Ком или глыба снега: сплюснутый неровный многогранник, на треть в земле."""
    verts, faces = _ico()
    a = rnd.uniform(0, 2 * math.pi)
    ca, sa = math.cos(a), math.sin(a)
    sx, sy, sz = size * rnd.uniform(0.8, 1.4), size * rnd.uniform(0.7, 1.1), size * flat * rnd.uniform(0.7, 1.1)
    out = []
    for vx, vy, vz in verts:
        k = rnd.uniform(0.72, 1.2)
        px, py, pz = vx * sx * k, vy * sy * k, vz * sz * k
        out.append((x + px * ca - py * sa, y + px * sa + py * ca, z + pz + sz * 0.35))
    sm.solid_part(out, faces, dirt, ice)


def mound(sm, cx, cy, ground, r, h, seed=0.0, hole=0.0, rings=6, segs=18, sx=1.0, sy=1.0, dirt=0.0):
    """Груда снега: купол (hole=0) или кольцо вокруг столба (hole — радиус столба)."""
    rows = []
    for i in range(rings + 1):
        t = i / rings
        row = []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            ca, sa = math.cos(a), math.sin(a)
            rr = (hole + (r - hole) * t) * (0.8 + 0.4 * _n(ca * 2 + cx, sa * 2 + cy, 1.0, seed))
            x, y = cx + ca * rr * sx, cy + sa * rr * sy
            if hole:
                prof = (1.0 - t) ** 1.6                    # у столба выше, к краю сходит на нет
            else:
                prof = max(0.0, 1.0 - t * t) ** 0.7
            z = ground(x, y) + h * prof * (0.75 + 0.5 * _n(x, y, 2.0, seed + 3)) - 0.02 * (1 - prof)
            z += 0.012 * _fbm(x, y, s=5.0) * prof
            row.append((x, y, z, dirt))
        rows.append(row)
    if not hole:
        rows.insert(0, [(cx, cy, rows[0][0][2], dirt)] * segs)
    sm.grid(rows, closed=True)


def blanket(sm, x0, x1, ylo, yhi, ground, thick, step=0.3, seed=0.0, edge=0.25, lumps=0.05, dirt=0.0):
    """Покров на полосе x0..x1 между ylo(x) и yhi(x): толщина гуляет, у краёв сходит под землю."""
    nx = max(2, int((x1 - x0) / step))
    rows = []
    for i in range(nx + 1):
        x = x0 + (x1 - x0) * i / nx
        a, b = ylo(x), yhi(x)
        ny = max(3, int(abs(b - a) / step))
        ny = min(ny, 40)
        rows.append((x, a, b))
    ny = max(3, min(40, int(max(abs(r[2] - r[1]) for r in rows) / step)))
    out = []
    for x, a, b in rows:
        row = []
        for j in range(ny + 1):
            t = j / ny
            y = a + (b - a) * t
            de = min(t, 1 - t) * abs(b - a)
            k = min(1.0, de / edge)
            k = k * k * (3 - 2 * k)
            th = thick * (0.55 + 0.9 * _n(x, y, 0.8, seed)) + lumps * max(0.0, _fbm(x, y, s=1.3))
            z = ground(x, y) + th * k - 0.02 * (1 - k)
            row.append((x, y, z, dirt))
        out.append(row)
    sm.grid(out)


def pillow(sm, x0, x1, y0, y1, z, h, over=0.04, n=(10, 4), seed=0.0, droop=0.03):
    """Шапка снега на плоском верхе (блок, крыша, урна): подушка с нависающим краем."""
    nx, ny = n
    rows = []
    for i in range(nx + 1):
        u = i / nx
        row = []
        for j in range(ny + 1):
            v = j / ny
            x = x0 - over + (x1 - x0 + 2 * over) * u
            y = y0 - over + (y1 - y0 + 2 * over) * v
            e = min(u, 1 - u) * (x1 - x0) * 2, min(v, 1 - v) * (y1 - y0) * 2
            k = min(1.0, min(e) / max(0.05, 2.5 * h))
            k = math.sin(k * math.pi / 2) ** 0.8
            border = i in (0, nx) or j in (0, ny)
            zz = z + (h * k * (0.8 + 0.4 * _n(x, y, 1.5, seed)) if not border else -droop)
            row.append((x, y, zz, 0.0))
        rows.append(row)
    sm.grid(rows)


# ---------------------------------------------------------------- сборка
def build(root, L=None):
    """L — модуль локации (по умолчанию location; при запуске location.py как скрипта это __main__)."""
    if L is None:
        import location as L
    c = kit.coll("Снег объёмный", parent=root)
    mat = material()
    rnd = random.Random(31)
    gz = L.ground_z
    road = lambda x, y: L.ROAD_Z                                   # noqa: E731
    kn, ks = L.KERB_N, L.KERB_S
    objs = []

    # 1. валы в углу между тротуаром и бордюром (снег с тротуара + отвал плуга), комья и глыбы
    sm = SnowMesh()
    rk = SnowMesh()
    z0 = L.ROAD_Z
    s0, s1 = L.STOP_ZONE

    def out_n(x):          # где ходит ПАЗ (подход к остановке по крайней полосе) — вал не дальше 0.3 м на дорогу
        return 0.3 if -9.0 < x < 48.0 else 0.7

    def lumps(keys, kerb, side, out_f, dens, dmax=0.22):
        for x, (hh, crest, inn, sh, out, cut) in keys[1:-1]:
            if abs(x) > 130 or rnd.random() > dens:
                continue
            for _ in range(rnd.randint(1, 3)):
                xx = x + rnd.uniform(-0.3, 0.3)
                if rnd.random() < 0.5:                       # глыба на гребне: отвал плуга, сколы лопаты
                    off = rnd.uniform(-0.08, crest)
                    zc = z0 + hh * rnd.uniform(0.6, 0.9)
                    size = rnd.uniform(0.05, dmax * 0.8) * (0.5 + hh * 2.0)
                else:                                        # комья скатились к дороге
                    off = -rnd.uniform(0.0, min(out_f(xx), out) * 0.95)
                    zc = z0
                    size = min(rnd.uniform(0.03, dmax) * (0.6 + hh * 2.0), 0.5 * min(out_f(xx), 0.7))
                chunk(rk, xx, kerb + side * off, zc, size, rnd,
                      dirt=rnd.uniform(0.1, 0.6), ice=rnd.choice((0.0, 0.0, 0.0, 0.25)))

    # северный бордюр: восточнее площадки и за переходом, западнее площадки
    for a_, b_ in ((s1 + 0.3, 59.0), (69.5, 160.0), (-160.0, -9.6)):
        keys = kerb_windrow(sm, a_, b_, kn, 1, gz, z0, seed=1.0 + a_ * 0.01, out_max=out_n,
                            inner=(0.3, 0.55), keep=lambda x: (0.3 if -9.0 < x < 48.0 else 1.0,))
        lumps(keys, kn, 1, out_n, 0.8)
    # на краю площадки, где не стоит толпа и не открываются двери: низкие груды
    for a_, b_ in ((s0 + 0.2, -9.6), (4.2, s1 - 0.1)):
        keys = kerb_windrow(sm, a_, b_, kn, 1, gz, z0, seed=8.0 + a_ * 0.01, h=(0.04, 0.22), out_max=0.28,
                            inner=(0.1, 0.32), gaps=0.35)
        lumps(keys, kn, 1, lambda x: 0.28, 0.5, dmax=0.12)
    # у дверей и камеры S2a — только мокрая каша в лотке и мелкие комья (ниже 8 см)
    ridge(sm, [(-9.6, kn - 0.12), (4.2, kn - 0.12)], 0.26, 0.05, road, seed=2.0,
          dirt=(0.95, 0.8), segs=5, step=0.18, var=0.8, bump=0.03)
    for _ in range(60):
        xx = rnd.uniform(-7.0, 4.2)
        chunk(rk, xx, kn - rnd.uniform(0.04, 0.24), z0, rnd.uniform(0.02, 0.06), rnd,
              dirt=rnd.uniform(0.6, 1.0), ice=rnd.choice((0.0, 0.5, 1.0)))
    # южный бордюр
    side = [(-160.0, L.SIDE_STREETS[0][0] - 1.0), (L.SIDE_STREETS[0][1] + 1.0, 59.0), (69.5, L.SIDE_STREETS[1][0] - 1.0),
            (L.SIDE_STREETS[1][1] + 1.0, 160.0)]
    for a_, b_ in side:
        keys = kerb_windrow(sm, a_, b_, ks, -1, gz, z0, seed=3.0 + a_ * 0.01, out_max=0.7)
        lumps(keys, ks, -1, lambda x: 0.7, 0.3)
    objs.append(sm.obj("Снег валы у бордюров", c, mat, sharp=32))
    objs.append(rk.obj("Снег комья", c, mat, sharp=40))

    # 2. газоны: покров, отвал с тротуара вдоль бровки, валик у велодорожки
    sm = SnowMesh()
    for x0, x1, s in ((L.STOP_ZONE[1] + 0.02, 140.0, 4.0), (-140.0, L.STOP_ZONE[0] - 0.02, 5.0)):
        blanket(sm, x0, x1, lambda x: L.walk_n(x) + 0.1, lambda x: L.cyc_s(x) - 0.05, gz, 0.07, step=0.28, seed=s,
                edge=0.18, lumps=0.07)
        ridge(sm, _line(x0 + 0.25, x1, lambda x: L.walk_n(x) + 0.42),
              0.75, 0.24, gz, seed=s + 1, dirt=(0.25, 0.0), skew=-0.2, step=0.3)
    objs.append(sm.obj("Снег газонов", c, mat))

    # откос к нижнему променаду — покров покрупнее
    sm = SnowMesh()
    blanket(sm, -140.0, 140.0, lambda x: L.y_top(x) + 0.1,
            lambda x: L.y_top(x) + L.slope_w(x) - 0.1, gz, 0.08, step=0.6, seed=7.0, edge=0.4, lumps=0.08)
    objs.append(sm.obj("Снег откоса", c, mat))

    # 3. у бетонных блоков парапета: шапки-подушки и намёт у подножия со стороны плитки
    sm = SnowMesh()
    for (x0, x1, y0, y1, z) in L.BLOCK_TOPS:
        if -150 < x0 < 150:
            pillow(sm, x0, x1, y0, y1, z, 0.07 + 0.03 * rnd.random(), over=0.035,
                   n=(max(3, int((x1 - x0) / 0.25)), 3), seed=x0)
    objs.append(sm.obj("Снег на блоках", c, mat))
    # намёт вдоль подножия парапета со стороны плитки: сплошной, выше у самих блоков
    sm = SnowMesh()
    for a, b in ((-150.0, L.STEPS[0] - 1.0), (L.STEPS[1] + 1.0, 150.0)):
        ridge(sm, _line(a, b, lambda x: L.block_s(x) - 0.06, step=1.0), 0.5, 0.13, gz, seed=9.0,
              segs=6, step=0.2, skew=0.55, var=0.6, taper=0.5)
    objs.append(sm.obj("Снег у блоков", c, mat))

    # 4. груды у столбов, урн, знака, деревьев
    sm = SnowMesh()
    for (x, y, r, kind) in L.POLES:
        if abs(x) > 160:
            continue
        if kind in ("lamp", "pole") and abs(x) < 120 and y < L.y_top(x):
            for _ in range(rnd.randint(1, 3)):                 # комья вокруг столба
                a = rnd.uniform(0, 2 * math.pi)
                d = r + rnd.uniform(0.25, 0.6)
                xx, yy = x + math.cos(a) * d, y + math.sin(a) * d
                chunk(sm, xx, yy, gz(xx, yy), rnd.uniform(0.04, 0.1), rnd, dirt=0.1)
        if kind == "lamp":
            mound(sm, x, y, gz, 0.8, 0.36, seed=x, hole=r, dirt=0.15 if y < 0 else 0.0, sx=rnd.uniform(0.9, 1.4))
        elif kind == "tree":
            mound(sm, x, y, gz, 0.6, 0.16, seed=x, hole=r)
        elif kind == "urn":
            mound(sm, x, y, gz, r + 0.16, 0.07, seed=x, hole=r)
        elif (x, y) == tuple(L.SIGN_XY):
            mound(sm, x, y, gz, 0.65, 0.32, seed=x, hole=r, sx=1.3)
        else:
            mound(sm, x, y, gz, 0.5, 0.22, seed=x, hole=r)
    # бесформенные груды на газоне и у ступеней
    for k in range(26):
        x = rnd.uniform(L.STOP_ZONE[1] + 1.5, 70.0) if k % 2 else rnd.uniform(-70.0, L.STOP_ZONE[0] - 1.5)
        y = (L.walk_n(x) + L.cyc_s(x)) / 2 + rnd.uniform(-0.3, 0.3)
        mound(sm, x, y, gz, rnd.uniform(0.35, 0.8), rnd.uniform(0.1, 0.22), seed=k, sx=rnd.uniform(1.0, 1.8))
    for x in (L.STOP_ZONE[0] + 0.25, L.STOP_ZONE[1] - 0.25):
        mound(sm, x, L.cyc_s(x) - 0.32, gz, 0.45, 0.18, seed=x, sx=0.8, sy=1.2)
    objs.append(sm.obj("Снег груды", c, mat, sharp=40))

    # 5. остановка: подушка на крыше павильона, намёт у задней стенки, шапки урн
    sm = SnowMesh()
    x0, x1, y0, y1, z = L.PAVILION_ROOF
    pillow(sm, x0, x1, y0, y1, z, 0.09, over=0.05, n=(30, 8), seed=4.0, droop=0.05)
    px, py = L.ANCHORS["pavilion"][:2]
    ridge(sm, [(px - 3.2, py + 0.93), (px + 3.2, py + 0.93)], 0.4, 0.12, gz, seed=6.0, segs=5, skew=-0.55, step=0.2)
    for (ux, uy) in L.URNS:
        pillow(sm, ux - 0.17, ux + 0.17, uy - 0.17, uy + 0.17, 0.74, 0.05, over=0.03, n=(4, 4), seed=ux)
    objs.append(sm.obj("Снег остановки", c, mat))

    for o in objs:
        o.visible_shadow = False if o.name.startswith("Снег откоса") else True
    return c


def _line(x0, x1, yf, step=2.0):
    n = max(1, int((x1 - x0) / step))
    return [(x0 + (x1 - x0) * i / n, yf(x0 + (x1 - x0) * i / n)) for i in range(n + 1)]
