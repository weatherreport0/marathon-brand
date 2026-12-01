"""Выгрузка SVG в PNG через headless Chrome со шрифтами бренда.

Использование:
    python tools/render.py svg/logo.svg export/logo.png [--scale 2] [--bg #0B0B0C]
"""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

BRAND = Path(__file__).resolve().parent.parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

# каждый файл из fonts/ подключается под именем файла: fonts/Montserrat.ttf -> font-family: Montserrat
FONT_CSS = "\n".join(
    f"@font-face {{ font-family: '{f.stem}'; src: url('{f.as_uri()}'); font-weight: 100 900; }}"
    for f in sorted((BRAND / "fonts").glob("*.ttf"))
)


def size_of(svg: str):
    w = re.search(r'<svg[^>]*\swidth="([\d.]+)', svg)
    h = re.search(r'<svg[^>]*\sheight="([\d.]+)', svg)
    if not (w and h):
        raise SystemExit("У SVG должны быть атрибуты width и height")
    return int(float(w.group(1))), int(float(h.group(1)))


def render(svg_path: Path, png_path: Path, scale: float = 1, bg: str = "transparent"):
    svg = svg_path.read_text(encoding="utf-8")
    w, h = size_of(svg)
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>{FONT_CSS}
html,body{{margin:0;padding:0;background:{bg};overflow:hidden}} svg{{display:block}}</style></head>
<body>{svg}</body></html>"""
    png_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([
            CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            f"--user-data-dir={Path(tmp) / 'profile'}",
            "--default-background-color=00000000",
            # окно новой headless-версии Chrome съедает часть высоты под интерфейс,
            # поэтому берём окно с запасом и потом обрезаем снимок
            f"--window-size={w + 100},{h + 300}", f"--force-device-scale-factor={scale}",
            "--virtual-time-budget=3000",
            f"--screenshot={png_path.resolve()}", page.as_uri(),
        ], check=True, capture_output=True)
    with Image.open(png_path) as im:
        im.crop((0, 0, round(w * scale), round(h * scale))).save(png_path)
    print(f"{svg_path.name} -> {png_path} ({int(w * scale)}x{int(h * scale)})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("svg", type=Path)
    ap.add_argument("png", type=Path)
    ap.add_argument("--scale", type=float, default=1)
    ap.add_argument("--bg", default="transparent")
    a = ap.parse_args()
    render(a.svg, a.png, a.scale, a.bg)
