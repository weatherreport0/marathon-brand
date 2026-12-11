"""Живой мост для промо-ролика: Blender с окном выполняет команды из promo3d/_live/inbox.

Запуск (окно Blender откроется как обычно):
    blender-launcher.exe --python "04 Бренд MARATHON/promo3d/bridge.py"

Каждые 0,3 с мост ищет в _live/inbox файлы *.py, выполняет их внутри Blender,
пишет вывод в _live/outbox/<имя>.log (первая строка OK или ERROR)
и переносит файл в _live/done. Пример команды:
    import importlib, kit, location; importlib.reload(kit); importlib.reload(location); location.build()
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
        return 0.05
    return 0.3


(LIVE / "ready.txt").write_text("bridge up\n", encoding="utf-8")
bpy.app.timers.register(_poll, first_interval=1.0, persistent=True)
print("[promo bridge] слушаю", INBOX)
