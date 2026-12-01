"""Снимает кадры моушн-ролика из motion/<name>.html и собирает MP4.

    python motion/render.py teaser --stills 1,2.2,5,9.5     — отдельные кадры + контактный лист
    python motion/render.py teaser                          — все кадры → «06 Видео/Тизер.mp4» + «Тизер (для чата).mp4»
    python motion/render.py teaser --encode-only            — только пересобрать MP4 из готовых кадров и звука
"""
import argparse
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
OUT = HERE / "out"
sys.path.insert(0, str(BRAND / "tools"))
from paths import VIDEOS  # noqa: E402
TITLES = {"teaser": "Тизер", "showcase": "Шоурил", "teaser30": "Тизер 30 (личная версия)", "about": "О проекте (с голосом)", "brief": "Сводка (с голосами)", "brief_solo": "Сводка (один голос)"}
FPS = 30
DURS = {"teaser30": 30.0, "brief": 40.0, "brief_solo": 40.0}            # остальные ролики — по 20 с


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def open_page(p, name, port):
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-vsync", "--force-color-profile=srgb"])
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.goto(f"http://127.0.0.1:{port}/motion/{name}.html")
    try:
        page.wait_for_function("window.READY === true", timeout=120000)
    except Exception:
        raise SystemExit("страница не загрузилась: " + "; ".join(errors))
    return browser, page, errors


def shoot(page, t, path):
    page.evaluate(f"renderFrame({t:.5f})")
    page.screenshot(path=str(path), type="png", clip={"x": 0, "y": 0, "width": 1920, "height": 1080})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--stills")
    ap.add_argument("--encode-only", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if a.encode_only:
        encode(a.name)
        return
    port = free_port()
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(BRAND)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            browser, page, errors = open_page(p, a.name, port)
            if a.stills:
                times = [float(x) for x in a.stills.split(",")]
                sdir = OUT / f"{a.name}_stills"
                sdir.mkdir(exist_ok=True)
                files = []
                for t in times:
                    f = sdir / f"t{t:05.2f}.png"
                    shoot(page, t, f)
                    files.append(f)
                cols = 4
                tw, th = 480, 270
                rows = (len(files) + cols - 1) // cols
                sheet = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
                for i, f in enumerate(files):
                    sheet.paste(Image.open(f).convert("RGB").resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
                sheet.save(OUT / f"{a.name}_sheet.png")
                print("кадры:", len(files), "| ошибки JS:", errors or "нет")
                return
            fdir = OUT / f"{a.name}_frames"
            shutil.rmtree(fdir, ignore_errors=True)
            fdir.mkdir()
            n = int(FPS * DURS.get(a.name, 20.0))
            t0 = time.time()
            for i in range(n):
                shoot(page, i / FPS, fdir / f"{i:04d}.png")
                if i % 100 == 0:
                    print(f"кадр {i}/{n}  {time.time() - t0:.0f} c", flush=True)
            browser.close()
            print("ошибки JS:", errors or "нет")
    finally:
        server.terminate()

    encode(a.name)


def encode(name):
    """Кадры + звук → «06 Видео»: полное качество и облегчённая версия для чата."""
    VIDEOS.mkdir(parents=True, exist_ok=True)
    title = TITLES.get(name, name)
    wav = OUT / f"{name}.wav"
    full, light = VIDEOS / f"{title}.mp4", VIDEOS / f"{title} (для чата).mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(OUT / f"{name}_frames" / "%04d.png")]
    if wav.exists():
        cmd += ["-i", str(wav), "-c:a", "aac", "-b:a", "256k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(full)]
    subprocess.run(cmd, check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(full), "-c:v", "libx264", "-preset", "slow", "-crf", "24",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(light)], check=True)
    for f in (full, light):
        print("готово:", f, f"{f.stat().st_size / 1e6:.1f} МБ")


if __name__ == "__main__":
    main()
