"""Живой мост: Blender с окном выполняет команды, которые Claude кладёт в папку.

Запуск (окно Blender откроется как обычно):
    blender --python "04 Бренд MARATHON/3d/bridge.py"

Каждые 0,3 с мост смотрит в 3d/_live/inbox. Найдя файл *.py, выполняет его
внутри Blender, пишет вывод и ошибки в 3d/_live/outbox/<имя>.log
и переносит сам файл в 3d/_live/done. Так сцена собирается у вас на глазах.
"""
import contextlib
import io
import shutil
import sys
import traceback
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
LIVE = HERE / "_live"
INBOX, OUTBOX, DONE = LIVE / "inbox", LIVE / "outbox", LIVE / "done"
for d in (INBOX, OUTBOX, DONE):
    d.mkdir(parents=True, exist_ok=True)

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

NS = {"bpy": bpy, "__name__": "__live__"}


def _redraw():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            area.tag_redraw()


def _poll():
    for job in sorted(INBOX.glob("*.py")):
        out = io.StringIO()
        ok = True
        try:
            code = job.read_text(encoding="utf-8")
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                exec(compile(code, str(job), "exec"), NS)
        except Exception:
            ok = False
            out.write(traceback.format_exc())
        (OUTBOX / (job.stem + ".log")).write_text(
            ("OK\n" if ok else "ERROR\n") + out.getvalue(), encoding="utf-8")
        shutil.move(str(job), str(DONE / job.name))
        _redraw()
        return 0.05  # следующий файл почти сразу, чтобы окно успело обновиться
    return 0.3


(LIVE / "ready.txt").write_text("bridge up\n", encoding="utf-8")
bpy.app.timers.register(_poll, first_interval=1.0, persistent=True)
print("[bridge] слушаю", INBOX)
