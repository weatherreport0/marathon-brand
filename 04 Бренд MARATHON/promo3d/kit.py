"""Общий набор промо-ролика: настройка сцены, коллекции, загрузка фактур, рендер кадра.

Модули локации, автобуса, людей и сцен импортируют kit и timing.
Время сцен — только из timing.py.
"""
import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
TEX = HERE / "tex"
POLYHAVEN = TEX / "polyhaven"
DATA = HERE / "data"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import timing as T  # noqa: E402


def eevee_id():
    ids = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if name in ids:
            return name
    raise RuntimeError(f"Eevee не найден среди движков: {sorted(ids)}")


def setup(clear=True, preview=False):
    """Сцена ролика: Eevee, 1920×1080 (или 960×540 для черновика), 24 к/с, метры, AgX."""
    if clear:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = eevee_id()
    sc.render.resolution_x, sc.render.resolution_y = T.W, T.H
    sc.render.resolution_percentage = 50 if preview else 100
    sc.render.fps, sc.render.fps_base = T.FPS, 1.0
    sc.frame_start, sc.frame_end = 0, T.LAST_FRAME
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "None"
    sc.render.use_persistent_data = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    if sc.world is None:
        sc.world = bpy.data.worlds.new("Мир")
    return sc


def coll(name, clear=True, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    elif clear:
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    return c


def link(obj, c):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    c.objects.link(obj)
    return obj


def node(nt, type_name, x=0, y=0):
    """Новый узел по типу (интерфейс русский: имена узлов не используем)."""
    n = nt.nodes.new(type_name)
    n.location = (x, y)
    return n


def first(nt, type_name):
    for n in nt.nodes:
        if n.bl_idname == type_name:
            return n
    return None


def image(path, colorspace="sRGB"):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def polyhaven_material(name, asset, scale=1.0, res="2k"):
    """PBR-материал из папки tex/polyhaven/<asset>/ (цвет, нормали, шероховатость).

    Файлы ищутся по шаблонам *diff*/*col*, *nor_gl*, *rough* — так их называет Poly Haven.
    """
    folder = POLYHAVEN / asset
    files = list(folder.glob("*"))

    def pick(*keys):
        for f in files:
            low = f.name.lower()
            if any(k in low for k in keys):
                return f
        return None

    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = first(nt, "ShaderNodeBsdfPrincipled")
    coord = node(nt, "ShaderNodeTexCoord", -1100, 0)
    mapping = node(nt, "ShaderNodeMapping", -900, 0)
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(coord.outputs["UV"], mapping.inputs["Vector"])

    def tex(path, cs, y):
        t = node(nt, "ShaderNodeTexImage", -650, y)
        t.image = image(path, cs)
        nt.links.new(mapping.outputs["Vector"], t.inputs["Vector"])
        return t

    col = pick("diff", "_col", "albedo")
    if col:
        nt.links.new(tex(col, "sRGB", 300).outputs["Color"], bsdf.inputs["Base Color"])
    rough = pick("rough")
    if rough:
        nt.links.new(tex(rough, "Non-Color", 0).outputs["Color"], bsdf.inputs["Roughness"])
    nor = pick("nor_gl", "normal")
    if nor:
        nm = node(nt, "ShaderNodeNormalMap", -300, -300)
        nt.links.new(tex(nor, "Non-Color", -300).outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def camera(name, loc, look_at, lens=24.0, c=None):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_start, cam_data.clip_end = 0.05, 3000.0
    cam = bpy.data.objects.new(name, cam_data)
    (c or bpy.context.scene.collection).objects.link(cam)
    cam.location = loc
    aim(cam, look_at)
    return cam


def aim(obj, target):
    from mathutils import Vector
    d = Vector(target) - Vector(obj.location)
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def render_frame(path, frame=None, camera_obj=None, preview=False):
    sc = bpy.context.scene
    if camera_obj is not None:
        sc.camera = camera_obj
    if frame is not None:
        sc.frame_set(frame)
    sc.render.resolution_percentage = 50 if preview else 100
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return path


def deg(x):
    return math.radians(x)


def _pid_alive(pid):
    import ctypes
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))   # QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(h)
    return code.value == 259                                         # STILL_ACTIVE


class gpu_slot:
    """Очередь на видеокарту: одновременно рендерят не больше SLOTS процессов Blender.

        with kit.gpu_slot("street S1a"):
            for f in ...: kit.render_frame(...)

    Слот — папка out/_gpu/slotN с файлом pid; слоты умерших процессов освобождаются сами.
    """
    SLOTS = 2

    def __init__(self, who=""):
        self.who, self.path = who, None

    def __enter__(self):
        import os
        import time
        root = OUT / "_gpu"
        root.mkdir(parents=True, exist_ok=True)
        while True:
            for i in range(self.SLOTS):
                p = root / f"slot{i}"
                try:
                    p.mkdir()
                except FileExistsError:
                    try:
                        pid = int((p / "pid").read_text().split()[0])
                        if not _pid_alive(pid):
                            raise ValueError
                    except (ValueError, OSError, IndexError):
                        if time.time() - p.stat().st_mtime > 20:     # мёртвый или недописанный слот
                            import shutil
                            shutil.rmtree(p, ignore_errors=True)
                    continue
                (p / "pid").write_text(f"{os.getpid()} {self.who}")
                self.path = p
                return self
            time.sleep(3)

    def __exit__(self, *exc):
        import shutil
        if self.path:
            shutil.rmtree(self.path, ignore_errors=True)
        return False
