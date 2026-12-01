"""Общий набор для 3D-устройств MΛRΛTHON: формы, материалы, камера, свет, рендер.

Все устройства серии берут отсюда одинаковые алюминий, стекло, свет
и изометрическую камеру — так картинки выглядят как одна линейка.
"""
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"
MONT = FONTS / "Montserrat-ExtraBold.ttf"
MONO = FONTS / "JetBrainsMono-Medium.ttf"

# ---------------------------------------------------------------- палитра бренда
LIME = "#C4F01A"
TERRA = "#D2602A"
MARBLE = "#ECE8DF"
VOID = "#121317"
PANEL = "#1A1B20"

# ---------------------------------------------------------------- качество
# Финальный кадр: 2400 px, до 1024 сэмплов с адаптивной остановкой.
FINAL_SIZE = 2400
FINAL_SAMPLES = 1024
BEVEL_SEG = 8  # сегменты фасок: больше — мягче блики на рёбрах


def srgb(hexstr, a=1.0):
    h = hexstr.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*lin, a)


# ---------------------------------------------------------------- служебное
def coll(name, clear=True):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    if clear:
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    return c


def link(obj, c):
    c.objects.link(obj)
    return obj


def smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True


def bevel(obj, width, seg=None, angle=35):
    for m in [m for m in obj.modifiers if m.name == "Bevel"]:
        obj.modifiers.remove(m)
    m = obj.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = seg or BEVEL_SEG
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angle)
    m.harden_normals = True
    m.miter_outer = "MITER_ARC"
    smooth(obj)
    return m


def cut(obj, cutter, name):
    m = obj.modifiers.new(name, "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "EXACT"
    m.object = cutter
    cutter.hide_render = True
    cutter.display_type = "WIRE"
    try:
        cutter.hide_set(True)
    except RuntimeError:
        pass
    return m


def clear_booleans(obj):
    for m in [m for m in obj.modifiers if m.type == "BOOLEAN"]:
        obj.modifiers.remove(m)


def offset_poly(pts, d):
    """Сдвинуть выпуклый многоугольник (против часовой) внутрь на d."""
    n = len(pts)
    lines = []
    for i in range(n):
        a, b = Vector(pts[i]), Vector(pts[(i + 1) % n])
        t = (b - a).normalized()
        lines.append((a + Vector((-t.y, t.x)) * d, t))
    out = []
    for i in range(n):
        p1, t1 = lines[i - 1]
        p2, t2 = lines[i]
        den = t1.x * t2.y - t1.y * t2.x
        if abs(den) < 1e-9:  # соседние стороны на одной прямой
            out.append((p2.x, p2.y))
            continue
        s = ((p2.x - p1.x) * t2.y - (p2.y - p1.y) * t2.x) / den
        q = p1 + t1 * s
        out.append((q.x, q.y))
    return out


def rrect(w, h, r, cx=0.0, cy=0.0, seg=10):
    """Прямоугольник со скруглёнными углами, обход против часовой."""
    pts = []
    for k, (sx, sy) in enumerate(((1, -1), (1, 1), (-1, 1), (-1, -1))):
        ox, oy = cx + sx * (w / 2 - r), cy + sy * (h / 2 - r)
        a0 = -math.pi / 2 + k * math.pi / 2
        for i in range(seg + 1):
            a = a0 + (math.pi / 2) * i / seg
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return pts


def octagon(w, ch, cx=0.0, cy=0.0):
    h = w / 2
    p = [(-h + ch, -h), (h - ch, -h), (h, -h + ch), (h, h - ch),
         (h - ch, h), (-h + ch, h), (-h, h - ch), (-h, -h + ch)]
    return [(x + cx, y + cy) for x, y in p]


def prism(name, pts, z0, z1, c):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vb = [bm.verts.new((x, y, z0)) for x, y in pts]
    vt = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me), c)


def ring(name, outer, inner, z0, z1, c):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    n = len(outer)
    ob = [bm.verts.new((x, y, z0)) for x, y in outer]
    ot = [bm.verts.new((x, y, z1)) for x, y in outer]
    ib = [bm.verts.new((x, y, z0)) for x, y in inner]
    it = [bm.verts.new((x, y, z1)) for x, y in inner]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ot[i], ot[j], it[j], it[i]))
        bm.faces.new((ob[j], ob[i], ib[i], ib[j]))
        bm.faces.new((ob[i], ob[j], ot[j], ot[i]))
        bm.faces.new((ib[j], ib[i], it[i], it[j]))
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me), c)


def cyl(name, r, z0, z1, x, y, c, verts=96):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=z1 - z0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, (z0 + z1) / 2))
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me), c)


def sphere(name, r, x, y, z, c, seg=64):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, z))
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me), c)
    smooth(ob)
    return ob


def box(name, sx, sy, sz, x, y, z, c):
    """Брусок с центром в (x, y, z). Вращать — только если x=y=z=0 и место задано через location."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, z))
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me), c)


def quad(name, w, h, cx, cy, z, c):
    """Плоскость с развёрткой 0..1 — под картинку экрана."""
    me = bpy.data.meshes.new(name)
    v = [(cx - w / 2, cy - h / 2, z), (cx + w / 2, cy - h / 2, z),
         (cx + w / 2, cy + h / 2, z), (cx - w / 2, cy + h / 2, z)]
    me.from_pydata(v, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for li, co in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = co
    return link(bpy.data.objects.new(name, me), c)


def text_obj(name, body, font, size, x, y, z, rot, c, mat_, extrude=0.003):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.font = bpy.data.fonts.load(str(font), check_existing=True)
    cu.size = size
    cu.extrude = extrude
    cu.resolution_u = 24
    cu.align_y = "BOTTOM_BASELINE"
    ob = link(bpy.data.objects.new(name, cu), c)
    ob.location = (x, y, z)
    ob.rotation_euler = rot if isinstance(rot, tuple) else (0, 0, rot)
    cu.materials.append(mat_)
    return ob


# ---------------------------------------------------------------- материалы
def mat(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-300, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m, nt, bsdf


def out_node(nt):
    # в русском интерфейсе узлы называются по-русски — ищем по типу
    return next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")


def mix_rgb(nt, blend="MIX"):
    """Узел Mix в режиме цвета; вернёт (узел, вход A, вход B, выход).

    У Mix одноимённые входы A/B есть для чисел, векторов и цветов — берём цветовые.
    """
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    a = next(s for s in n.inputs if s.name == "A" and s.type == "RGBA")
    b = next(s for s in n.inputs if s.name == "B" and s.type == "RGBA")
    out = next(s for s in n.outputs if s.name == "Result" and s.type == "RGBA")
    return n, a, b, out


def setv(bsdf, key, val):
    if key in bsdf.inputs:
        bsdf.inputs[key].default_value = val


def _brushed(nt, b, base_rough=0.26, spread=0.10, strength=0.06):
    """Шлифовка: тонкие штрихи вдоль X в шероховатости и рельефе."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.6, 320.0, 0.6)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 12.0
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = 0.002
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], b.inputs["Normal"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = base_rough
    rr.inputs["To Max"].default_value = base_rough + spread
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs[0], b.inputs["Roughness"])


def materials():
    M = {}

    m, nt, b = mat("ALU")  # шлифованный алюминий
    setv(b, "Base Color", (0.78, 0.79, 0.80, 1))
    setv(b, "Metallic", 1.0)
    setv(b, "Anisotropic", 0.55)
    _brushed(nt, b)
    M["alu"] = m

    m, nt, b = mat("ALU_BEAD")  # пескоструйный алюминий, светлее и матовее
    setv(b, "Base Color", (0.86, 0.87, 0.88, 1))
    setv(b, "Metallic", 1.0)
    setv(b, "Roughness", 0.42)
    M["alu_bead"] = m

    m, nt, b = mat("GRAPHITE")  # тёмный анодированный металл
    setv(b, "Base Color", srgb("#2A2C31"))
    setv(b, "Metallic", 0.85)
    _brushed(nt, b, 0.34, 0.08, 0.04)
    M["graphite"] = m

    m, nt, b = mat("GLASS_LIME")  # матовое лаймовое стекло
    setv(b, "Base Color", srgb("#DDF77E"))
    setv(b, "Transmission Weight", 1.0)
    setv(b, "Roughness", 0.14)
    setv(b, "IOR", 1.47)
    setv(b, "Coat Weight", 0.8)
    setv(b, "Coat Roughness", 0.03)
    setv(b, "Emission Color", srgb(LIME))
    setv(b, "Emission Strength", 0.25)
    vol = nt.nodes.new("ShaderNodeVolumeAbsorption")
    vol.inputs["Color"].default_value = srgb(LIME)
    vol.inputs["Density"].default_value = 1.2
    nt.links.new(vol.outputs[0], out_node(nt).inputs["Volume"])
    M["glass"] = m

    m, nt, b = mat("LIME_LIGHT")  # подсветка и светодиоды
    setv(b, "Base Color", srgb(LIME))
    setv(b, "Emission Color", srgb(LIME))
    setv(b, "Emission Strength", 12.0)
    M["light"] = m

    m, nt, b = mat("TERRA")  # терракотовый анодированный металл
    setv(b, "Base Color", srgb(TERRA))
    setv(b, "Metallic", 0.55)
    setv(b, "Roughness", 0.32)
    setv(b, "Coat Weight", 0.3)
    M["terra"] = m

    m, nt, b = mat("PRINT")  # тёмная печать по металлу
    setv(b, "Base Color", srgb(VOID))
    setv(b, "Roughness", 0.55)
    M["print"] = m

    m, nt, b = mat("PRINT_LIGHT")  # светлая печать по тёмному
    setv(b, "Base Color", srgb(MARBLE))
    setv(b, "Roughness", 0.5)
    M["print_light"] = m

    m, nt, b = mat("MARBLE")
    setv(b, "Base Color", srgb(MARBLE))
    setv(b, "Roughness", 0.45)
    M["marble"] = m

    m, nt, b = mat("RUBBER")
    setv(b, "Base Color", srgb("#0E0F12"))
    setv(b, "Roughness", 0.55)
    setv(b, "Coat Weight", 0.25)
    M["rubber"] = m

    m, nt, b = mat("GRILLE")  # сетка динамика: ровные ряды отверстий
    setv(b, "Base Color", srgb("#0B0C0E"))
    setv(b, "Roughness", 0.6)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (15, 15, 15)
    vr = nt.nodes.new("ShaderNodeTexVoronoi")
    vr.voronoi_dimensions = "2D"  # в 3D размер отверстий зависел бы от высоты сетки
    vr.inputs["Randomness"].default_value = 0.0
    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = 0.3
    bp = nt.nodes.new("ShaderNodeBump")
    bp.invert = True
    bp.inputs["Strength"].default_value = 0.8
    bp.inputs["Distance"].default_value = 0.01
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], vr.inputs["Vector"])
    nt.links.new(vr.outputs["Distance"], lt.inputs[0])
    nt.links.new(lt.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], b.inputs["Normal"])
    # металлическая пластина светлее, отверстия почти чёрные — ряды видны
    mix, ma, mb, mo = mix_rgb(nt)
    ma.default_value = srgb("#4A4C52")
    mb.default_value = (0.002, 0.002, 0.003, 1)
    nt.links.new(lt.outputs[0], mix.inputs["Factor"])
    nt.links.new(mo, b.inputs["Base Color"])
    setv(b, "Metallic", 0.8)
    setv(b, "Roughness", 0.4)
    M["grille"] = m

    m, nt, b = mat("LIME_PLASTIC")  # глянцевый лаймовый пластик клавиш
    setv(b, "Base Color", srgb(LIME))
    setv(b, "Roughness", 0.42)
    setv(b, "Specular IOR Level", 0.25)  # слабый блик: большая верхняя лампа не выбеливает грань
    setv(b, "Emission Color", srgb(LIME))
    setv(b, "Emission Strength", 0.08)  # лёгкое свечение, чтобы лайм не темнел в тени
    M["lime_plastic"] = m

    m, nt, b = mat("CLEAR_GLASS")  # прозрачное стекло над ЖК-экраном
    setv(b, "Base Color", (1, 1, 1, 1))
    setv(b, "Transmission Weight", 1.0)
    setv(b, "Roughness", 0.0)
    setv(b, "IOR", 1.5)
    M["clear_glass"] = m

    m, nt, b = mat("FROST")  # матовое бесцветное стекло (световые полосы)
    setv(b, "Base Color", (0.95, 0.96, 0.95, 1))
    setv(b, "Transmission Weight", 1.0)
    setv(b, "Roughness", 0.32)
    setv(b, "IOR", 1.47)
    M["frost"] = m

    m, nt, b = mat("PAPER")  # бумага без печати: намотка на валиках, квиток
    setv(b, "Base Color", srgb("#D9D5CB"))
    setv(b, "Roughness", 0.85)
    M["paper"] = m

    m, nt, b = mat("SCREEN_GLASS")  # чёрное стекло экрана поверх картинки
    setv(b, "Base Color", (0, 0, 0, 1))
    setv(b, "Roughness", 0.02)
    setv(b, "Transmission Weight", 1.0)
    setv(b, "IOR", 1.5)
    M["screen_glass"] = m
    return M


def screen_material(image_path, strength=1.6):
    """Экран: картинка светится сама, сверху тонкий глянец."""
    m, nt, b = mat("SCREEN_" + Path(image_path).stem)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(image_path), check_existing=True)
    tex.interpolation = "Cubic"
    setv(b, "Base Color", (0, 0, 0, 1))
    setv(b, "Roughness", 0.08)
    setv(b, "Coat Weight", 1.0)
    setv(b, "Coat Roughness", 0.02)
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    setv(b, "Emission Strength", strength)
    return m


def lcd_material(image_path):
    """ЖК-экран: картинка не светится, а отражает свет, как настоящий сегментный экран."""
    m, nt, b = mat("LCD_" + Path(image_path).stem)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(image_path), check_existing=True)
    tex.interpolation = "Cubic"
    # свет сцены рассчитан на алюминий; без затемнения экран выходит почти белым
    dim, da, db, do = mix_rgb(nt, "MULTIPLY")
    dim.inputs["Factor"].default_value = 1.0
    db.default_value = (0.42, 0.42, 0.42, 1)
    nt.links.new(tex.outputs["Color"], da)
    nt.links.new(do, b.inputs["Base Color"])
    setv(b, "Roughness", 0.65)
    setv(b, "Emission Color", (0.66, 0.69, 0.62, 1))
    setv(b, "Emission Strength", 0.02)  # лёгкая подсветка, чтобы экран не был серым пятном
    return m


def paper_material(image_path):
    """Бумага с печатью: матовая, чуть темнее картинки, чтобы не выгорала под светом."""
    m, nt, b = mat("PAPER_" + Path(image_path).stem)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(image_path), check_existing=True)
    tex.interpolation = "Cubic"
    dim, da, db, do = mix_rgb(nt, "MULTIPLY")
    dim.inputs["Factor"].default_value = 1.0
    db.default_value = (0.82, 0.82, 0.82, 1)
    nt.links.new(tex.outputs["Color"], da)
    nt.links.new(do, b.inputs["Base Color"])
    setv(b, "Roughness", 0.85)
    return m


def give(obj, m):
    obj.data.materials.clear()
    obj.data.materials.append(m)


# ---------------------------------------------------------------- сцена
def viewport(shading="MATERIAL", camera=True):
    try:
        wins = bpy.context.window_manager.windows
    except AttributeError:
        return
    for win in wins:
        for area in win.screen.areas:
            if area.type != "VIEW_3D":
                continue
            sp = area.spaces.active
            sp.shading.type = shading
            sp.overlay.show_floor = False
            sp.overlay.show_axis_x = sp.overlay.show_axis_y = False
            if camera and bpy.context.scene.camera:
                sp.region_3d.view_perspective = "CAMERA"


def setup_scene(target_z=0.35, ortho=7.2):
    """Пустая сцена, камера в изометрии, Cycles только на видеокарте."""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
                break
            except TypeError:
                continue
        # только видеокарта: с процессором в паре кадр считается дольше
        # (замер на RTX 5070 + Ryzen 7 9800X3D: 11,5 с против 7,1 с)
        gpu = [d for d in prefs.devices if d.type == prefs.compute_device_type]
        for d in prefs.devices:
            d.use = d in gpu or not gpu
        sc.cycles.device = "GPU" if gpu else "CPU"
    except Exception as e:  # нет видеокарты — считаем на процессоре
        print("GPU:", e)
    cy = sc.cycles
    cy.samples = 128
    cy.use_adaptive_sampling = True
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    cy.denoising_use_gpu = True
    cy.preview_samples = 32
    cy.use_preview_denoising = True
    cy.preview_denoiser = "OPTIX"
    cy.preview_denoising_use_gpu = True
    # свет: стекло требует много проходов, яркие точки-«светлячки» срезаем
    cy.max_bounces = 16
    cy.glossy_bounces = 8
    cy.transmission_bounces = 16
    cy.transparent_max_bounces = 16
    cy.sample_clamp_indirect = 6.0
    cy.blur_glossy = 0.5
    # сохранять данные между рендерами нельзя: при правке сцены в окне Blender
    # новые материалы и картинки тогда не попадают в следующий рендер
    sc.render.use_persistent_data = False
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = 1600
    # Khronos PBR Neutral сохраняет фирменные цвета: AgX уводит лайм в пастель
    # (замер на клавише счётчика: синий канал 147 у AgX против 90 у Khronos при лайме 26)
    try:
        sc.view_settings.view_transform = "Khronos PBR Neutral"
        sc.view_settings.look = "None"
    except TypeError:
        sc.view_settings.view_transform = "AgX"

    c = coll("RIG")
    tgt = link(bpy.data.objects.new("target", None), c)
    tgt.location = (0, 0, target_z)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho
    cam = link(bpy.data.objects.new("cam", cam_data), c)
    elev = math.radians(35.264)  # настоящая изометрия
    d = 30
    cam.location = (d * math.cos(elev) / math.sqrt(2), -d * math.cos(elev) / math.sqrt(2),
                    target_z + d * math.sin(elev))
    tr = cam.constraints.new("TRACK_TO")
    tr.target = tgt
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"
    sc.camera = cam
    viewport("MATERIAL")
    print("scene ok")


def studio_light():
    """Студийный свет: мягкий ключевой, контровой, заполняющий и отражения."""
    c = coll("LIGHT")
    sc = bpy.context.scene
    world = sc.world or bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.55
    hdr = Path(bpy.utils.system_resource("DATAFILES", path="studiolights/world"))
    for name in ("studio.exr", "interior.exr", "city.exr"):
        if (hdr / name).exists():
            env = nt.nodes.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(str(hdr / name), check_existing=True)
            nt.links.new(env.outputs[0], bg.inputs[0])
            break
    nt.links.new(bg.outputs[0], out.inputs[0])
    # окружение только отражается в металле и стекле, а матовые поверхности
    # (и ловец тени) не освещает — иначе от него длинные тени во весь кадр
    try:
        world.cycles_visibility.diffuse = False
    except AttributeError:
        world.visibility.diffuse = False

    def area(name, loc, size, power, color=(1, 1, 1), shadow=True):
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = size
        ld.energy = power
        ld.color = color
        ld.use_shadow = shadow
        ob = link(bpy.data.objects.new(name, ld), c)
        ob.location = loc
        tr = ob.constraints.new("TRACK_TO")
        tr.target = bpy.data.objects["target"]
        return ob

    area("key", (-5.0, -3.0, 8.0), (7, 4), 820)
    # низкие лампы светят на предмет, но тень не отбрасывают: иначе на ловце тени
    # появляются длинные полосы, которые уходят за край кадра и там обрываются
    area("rim", (4.0, 7.0, 5.0), (8, 2), 900, (0.95, 0.97, 1.0), shadow=False)
    area("fill", (8.0, -6.0, 2.5), (5, 3), 170, shadow=False)
    # большой мягкий свет сверху: ровная контактная тень вокруг всего корпуса
    area("top", (0.0, 0.0, 9.0), (9, 9), 560)
    # ловец тени: на прозрачном фоне остаётся только мягкая тень
    sh = prism("shadow", [(-9, -9), (9, -9), (9, 9), (-9, 9)], -0.001, 0.0, c)
    sh.is_shadow_catcher = True
    print("light ok")


def render(path, samples=None, size=None, threshold=0.004):
    sc = bpy.context.scene
    cy = sc.cycles
    cy.samples = samples or FINAL_SAMPLES
    cy.adaptive_threshold = threshold
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    for attr, val in (("denoising_prefilter", "ACCURATE"), ("denoising_quality", "HIGH")):
        try:
            setattr(cy, attr, val)
        except (AttributeError, TypeError):
            pass
    sc.render.resolution_x = sc.render.resolution_y = size or FINAL_SIZE
    sc.render.resolution_percentage = 100
    sc.render.filepath = str(path)
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.compression = 30
    bpy.ops.render.render(write_still=True)
    fade_shadow(path)
    print("render ->", path)


def fade_shadow(path, band=0.14, solid=0.95, floor=0.015):
    """Тень на прозрачном фоне плавно сходит на нет к краям кадра.

    Трогает только полупрозрачные пиксели (тень), предмет остаётся как есть.
    band — ширина полосы затухания у края, доля стороны кадра;
    floor — тень слабее этого порога (шумная дымка вдали от предмета) убирается.
    """
    import numpy as np
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    x = np.minimum(np.arange(w), np.arange(w)[::-1]) / (band * w)
    y = np.minimum(np.arange(h), np.arange(h)[::-1]) / (band * h)
    t = np.clip(np.minimum.outer(y, x), 0, 1)
    edge = t * t * (3 - 2 * t)  # плавная ступень 0 → 1
    a = px[..., 3]
    keep = np.clip((a - solid) / (1 - solid), 0, 1)  # предмет: 1, тень: 0
    shadow = np.clip((a - floor) / (1 - floor), 0, 1) * edge
    px[..., 3] = keep * a + (1 - keep) * shadow
    # alpha_mode здесь не трогать: смена режима перечитывает файл и стирает правку
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


# ---------------------------------------------------------------- проверка
def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _dist_to_hull(c, hull):
    """Расстояние от точки до выпуклого контура; 0, если точка внутри."""
    n = len(hull)
    inside = n >= 3
    best = float("inf")
    for i in range(n):
        a, b = hull[i], hull[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        if ex * (c[1] - a[1]) - ey * (c[0] - a[0]) < 0:
            inside = False
        L = ex * ex + ey * ey or 1e-12
        t = max(0.0, min(1.0, ((c[0] - a[0]) * ex + (c[1] - a[1]) * ey) / L))
        best = min(best, math.hypot(c[0] - a[0] - t * ex, c[1] - a[1] - t * ey))
    return 0.0 if inside else best


def _outline_xy(obj, top):
    """Выпуклый контур объекта на виде сверху (только то, что выше top)."""
    if obj.type == "MESH":
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        mw = obj.matrix_world
        pts = [(p.x, p.y) for p in (mw @ v.co for v in me.vertices) if p.z >= top - 0.005]
        ev.to_mesh_clear()
    else:
        from mathutils import Vector as V
        pts = [(p.x, p.y) for p in (obj.matrix_world @ V(c) for c in obj.bound_box)]
    return _hull([(round(x, 5), round(y, 5)) for x, y in pts])


def check_clearance(top, margin=0.06, prefix="screw_", cutters=(), skip=()):
    """Зазор от каждого винта до деталей на верхней грани, по их настоящим контурам.

    Вогнутые детали (например, Λ) берутся по выпуклой оболочке — это строже реального.
    Пересечения и зазоры меньше margin печатает и возвращает списком.
    """
    bpy.context.view_layer.update()
    screws = [o for o in bpy.data.objects if o.name.startswith(prefix) and "hex" not in o.name]
    others = []
    for o in bpy.data.objects:
        if o.type not in ("MESH", "FONT") or o.name.startswith(prefix) or o.name in skip:
            continue
        if o.name.startswith("cut_") and o.name not in cutters:
            continue
        hull = _outline_xy(o, top)
        if len(hull) >= 2:
            others.append((o.name, hull))
    bad, gaps = [], {}
    for s in screws:
        h = _outline_xy(s, top)
        cx = sum(p[0] for p in h) / len(h)
        cy = sum(p[1] for p in h) / len(h)
        r = max(math.hypot(p[0] - cx, p[1] - cy) for p in h)
        near = min(((round(_dist_to_hull((cx, cy), hull) - r, 3), name) for name, hull in others))
        gaps[s.name] = near
        for name, hull in others:
            gap = _dist_to_hull((cx, cy), hull) - r
            if gap < margin:
                bad.append((s.name, name, round(gap, 3)))
    print("clearance (ближайшая деталь):", gaps)
    print("clearance:", "OK" if not bad else bad)
    return bad
