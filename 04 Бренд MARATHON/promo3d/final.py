"""Чистовой рендер 2560×1440 из готовых сцен out/<сцена>.blend → out/final/frames/####.png (глобальные номера).

    blender-launcher.exe -b --python final.py [-- street sky flows ride]
Лог с оценкой оставшегося времени: out/final/_final.log; по окончании — out/final/_done.
Уже отрендеренные кадры пропускаются (можно перезапускать). S7 (вставки) не рендерится — вырезан при сборке.
Камера кадра — по маркерам шкалы времени, как в модулях сцен.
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
import timing as T  # noqa: E402

W, H, SPP = 2560, 1440, 64
DST = kit.OUT / "final" / "frames"
SCENES = {"street": ("S1a", "S4"), "sky": ("S5", "S6"), "flows": ("S8", "S8"), "ride": ("S9", "S10")}
lines = []


def log(*a):
    lines.append(" ".join(str(x) for x in a))
    (DST.parent / "_final.log").write_text("\n".join(lines), encoding="utf-8")


def camera_at(sc, f):
    ms = sorted((m for m in sc.timeline_markers if m.camera and m.frame <= f), key=lambda m: m.frame)
    return ms[-1].camera if ms else sc.camera


def main():
    DST.mkdir(parents=True, exist_ok=True)
    (DST.parent / "_done").unlink(missing_ok=True)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    names = [n for n in SCENES if not argv or n in argv]
    jobs = []
    for n in names:
        f0, f1 = T.frames(SCENES[n][0])[0], T.frames(SCENES[n][1])[1]
        todo = [f for f in range(f0, f1 + 1) if not (DST / f"{f:04d}.png").exists()]
        jobs.append((n, todo))
    total = sum(len(t) for _, t in jobs)
    log(f"кадров к рендеру: {total} ({', '.join(f'{n} {len(t)}' for n, t in jobs)}), {W}×{H}, {SPP} сэмплов")
    done, t_start = 0, time.time()
    try:
        for name, todo in jobs:
            if not todo:
                continue
            bpy.ops.wm.open_mainfile(filepath=str(kit.OUT / f"{name}.blend"))
            import location
            location.limit_shadows()
            sc = bpy.context.scene
            sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
            sc.eevee.taa_render_samples = SPP
            sc.render.use_motion_blur = True
            sc.render.image_settings.file_format = "PNG"
            sc.render.image_settings.color_mode = "RGB"
            with kit.gpu_slot(f"чистовик {name}"):
                for f in todo:
                    sc.frame_set(f)
                    sc.camera = camera_at(sc, f)
                    sc.render.filepath = str(DST / f"{f:04d}.png")
                    bpy.ops.render.render(write_still=True)
                    done += 1
                    if done % 10 == 0 or done == total:
                        el = time.time() - t_start
                        left = el / done * (total - done)
                        log(f"{name} кадр {f}: {done}/{total}, прошло {el / 60:.1f} мин, осталось ≈ {left / 60:.0f} мин")
        log("OK")
    except Exception:  # noqa: BLE001
        log("ERROR\n" + traceback.format_exc())
    (DST.parent / "_done").write_text("1")


if __name__ == "__main__":
    main()
