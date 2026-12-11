"""Скачать фактуры Poly Haven (CC0, 2K JPG) в tex/polyhaven/. Список — в tex/ИСТОЧНИКИ.md.

    python fetch_polyhaven.py
"""
import json
import re
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "tex" / "polyhaven"
HEADERS = {"User-Agent": "promo-asset-fetch/1.0"}


def assets():
    text = (HERE / "tex" / "ИСТОЧНИКИ.md").read_text(encoding="utf-8")
    return re.findall(r"^\| `([a-z0-9_]+)` \|", text, flags=re.M)


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=120).read()


def main():
    for asset in assets():
        files = json.loads(get(f"https://api.polyhaven.com/files/{asset}"))
        folder = ROOT / asset
        folder.mkdir(parents=True, exist_ok=True)
        for key in ("Diffuse", "nor_gl", "Rough"):
            url = files[key]["2k"]["jpg"]["url"]
            dst = folder / url.rsplit("/", 1)[1]
            if not dst.exists():
                dst.write_bytes(get(url))
        print(asset, "ok")


if __name__ == "__main__":
    main()
