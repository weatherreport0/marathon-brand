"""Замер времени чистового рендера по готовым сценам out/<сцена>.blend.

    blender-launcher.exe -b --python bench.py
→ out/check/bench/_bench.log (время кадров) и кадры out/check/bench/<сцена>_<кадр>_<режим>.png

Режимы: 1080p и 1440p при 64 сэмплах с размытием движения, плюс 1080p при 32 сэмплах без размытия.
Первый кадр сцены рендерится «на прогрев» (компиляция шейдеров) и в замер не идёт.
"""
import sys
import time
import traceback
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import kit  # noqa: E402

OUT = kit.OUT / "check" / "bench"
SCENES = {"street": [30, 260, 330], "sky": [400, 470], "flows": [640, 700], "ride": [780, 870]}
MODES = [("1080", 1920, 1080, 64, True), ("1440", 2560, 1440, 64, True), ("1080s32", 1920, 1080, 32, False)]
lines = []


def log(*a):
    lines.append(" ".join(str(x) for x in a))
    (OUT / "_bench.log").write_text("\n".join(lines), encoding="utf-8")


def camera_at(sc, f):
    ms = sorted((m for m in sc.timeline_markers if m.camera and m.frame <= f), key=lambda m: m.frame)
    return ms[-1].camera if ms else sc.camera


def shot(sc, f, path):
    sc.frame_set(f)
    sc.camera = camera_at(sc, f)
    sc.render.filepath = str(path)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - t


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "_done").unlink(missing_ok=True)
    try:
        for name, frames in SCENES.items():
            if "--only" in sys.argv and name not in sys.argv:
                continue
            t0 = time.time()
            bpy.ops.wm.open_mainfile(filepath=str(kit.OUT / f"{name}.blend"))
            import location
            location.limit_shadows()
            sc = bpy.context.scene
            sc.render.image_settings.file_format = "PNG"
            log(f"[{name}] открыт за {time.time() - t0:.1f} с")
            with kit.gpu_slot(f"замер {name}"):
                sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 25
                sc.eevee.taa_render_samples = 4
                log(f"[{name}] прогрев {shot(sc, frames[0], OUT / '_warm.png'):.1f} с")
                for tag, w, h, spp, mb in MODES:
                    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
                    sc.eevee.taa_render_samples = spp
                    sc.render.use_motion_blur = mb
                    ts = [shot(sc, f, OUT / f"{name}_{f:04d}_{tag}.png") for f in frames]
                    log(f"[{name}] {tag}: " + ", ".join(f"{f}: {t:.1f} с" for f, t in zip(frames, ts))
                        + f" | среднее {sum(ts) / len(ts):.1f} с")
    except Exception:  # noqa: BLE001
        log("ERROR\n" + traceback.format_exc())
    (OUT / "_done").write_text("1")


if __name__ == "__main__":
    main()
