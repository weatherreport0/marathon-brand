"""Карта высот для рельефного стола: квадрат около 10×10 км вокруг Стрелки.

Берёт data/dem_nn.npz (SRTM, высоты в дециметрах, тайлы веб-Меркатора z12),
чистит выбросы на стыках тайлов так же, как постер p21, вырезает квадрат
с центром на слиянии Оки и Волги и пишет сетку высот в метрах.

    python relief_prep.py   →   3d/tex/relief_nn.npy (+ relief_nn.json)
"""
import json
import math
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates, median_filter

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OUT = HERE / "tex" / "relief_nn.npy"

STRELKA = (56.3346, 43.9763)      # слияние Оки и Волги
HALF_PX = 240                     # полсторона квадрата в пикселях тайлов (~21 м) → ~10 км
N = 481                           # узлов сетки по стороне: как в исходных данных


def main():
    d = np.load(DATA / "dem_nn.npz")
    z, tx0, ty0 = int(d["z"]), int(d["tx0"]), int(d["ty0"])
    elev = d["dm"] / 10.0
    bad = (elev < 20) | (elev > 320)  # редкие выбросы на стыках тайлов
    elev = np.where(bad, median_filter(elev, 7), elev)

    n = 2 ** z
    lat, lon = STRELKA
    cy = ((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n - ty0) * 256
    cx = ((lon + 180) / 360 * n - tx0) * 256
    # строка 0 — север (+Y в Blender), столбец 0 — запад
    ys = np.linspace(cy - HALF_PX, cy + HALF_PX, N)
    xs = np.linspace(cx - HALF_PX, cx + HALF_PX, N)
    gy, gx = np.meshgrid(ys, xs, indexing="ij")
    h = map_coordinates(elev, [gy, gx], order=1)
    h = gaussian_filter(h, 2.2)  # сильнее сглаживаем: иначе террасы рассыпаются на островки
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.save(OUT, h.astype(np.float32))
    m_per_px = 40075016.686 * math.cos(math.radians(lat)) / (256 * n)
    info = {
        "size_km": round(2 * HALF_PX * m_per_px / 1000, 2),
        "min_m": round(float(h.min()), 1), "max_m": round(float(h.max()), 1),
        "p5_m": round(float(np.percentile(h, 5)), 1), "p25_m": round(float(np.percentile(h, 25)), 1),
    }
    OUT.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(info)


if __name__ == "__main__":
    main()
