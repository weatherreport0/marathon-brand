"""Рельеф материковой Греции для постера ΤΡΟΧΙΑ: Terrain Tiles на AWS (источник SRTM и др., открытые данные).

Результат: data/dem_greece.npz — высоты в дециметрах (int16), zoom и номер левого верхнего тайла.
Запуск: python tools/fetch_greece.py
"""
import io
import math
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path(__file__).resolve().parent.parent / "data"
UA = {"User-Agent": "marathon-brand-posters/1.0"}
BBOX = (36.30, 39.20, 20.90, 24.60)          # lat0, lat1, lon0, lon1: Пелопоннес, Аттика, Беотия, Фокида


def tile_xy(lat, lon, z):
    n = 2 ** z
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return (lon + 180) / 360 * n, y


def main(z=9):
    lat0, lat1, lon0, lon1 = BBOX
    tx0, ty0 = (int(v) for v in tile_xy(lat1, lon0, z))
    tx1, ty1 = (int(v) for v in tile_xy(lat0, lon1, z))
    rows = []
    for ty in range(ty0, ty1 + 1):
        row = []
        for tx in range(tx0, tx1 + 1):
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                a = np.asarray(Image.open(io.BytesIO(r.read())).convert("RGB")).astype(np.float64)
            row.append(a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768)
        rows.append(np.hstack(row))
    elev = np.vstack(rows)
    np.savez_compressed(DATA / "dem_greece.npz", dm=np.round(np.clip(elev, -3000, 3200) * 10).astype(np.int16),
                        z=z, tx0=tx0, ty0=ty0)
    print(f"dem_greece.npz: {elev.shape[1]}x{elev.shape[0]} px, {elev.min():.0f}..{elev.max():.0f} m")


if __name__ == "__main__":
    main()
