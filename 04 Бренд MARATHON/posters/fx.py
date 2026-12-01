"""Обработка фото для постеров: двухцветный тон, полутон, пиксели, глитч-срезы, контуры."""
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def crop_cover(im, w, h, cx=0.5, cy=0.5, zoom=1.0):
    """Обрезает под размер w×h с центром (cx, cy) в долях картинки и приближением zoom."""
    iw, ih = im.size
    scale = max(w / iw, h / ih) * zoom
    nw, nh = int(iw * scale), int(ih * scale)
    im = im.resize((nw, nh), Image.LANCZOS)
    x = min(max(int(nw * cx - w / 2), 0), nw - w)
    y = min(max(int(nh * cy - h / 2), 0), nh - h)
    return im.crop((x, y, x + w, y + h))


def duotone(im, dark, light, contrast=1.0, gamma=1.0):
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    a = np.asarray(g).astype(float) / 255
    a = np.clip((a - 0.5) * contrast + 0.5, 0, 1) ** gamma
    d, l = np.array(hex_rgb(dark)), np.array(hex_rgb(light))
    out = d + (l - d) * a[..., None]
    return Image.fromarray(out.astype("uint8"))


def tritone(im, dark, mid, light, contrast=1.0):
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    a = np.clip((np.asarray(g).astype(float) / 255 - 0.5) * contrast + 0.5, 0, 1)
    d, m, l = (np.array(hex_rgb(c)) for c in (dark, mid, light))
    lo = d + (m - d) * np.clip(a * 2, 0, 1)[..., None]
    hi = m + (l - m) * np.clip(a * 2 - 1, 0, 1)[..., None]
    out = np.where((a < 0.5)[..., None], lo, hi)
    return Image.fromarray(out.astype("uint8"))


def halftone(im, cell, ink, paper, invert=False, angle=0, clean=0.0):
    """Круглые точки: чем темнее участок, тем крупнее точка. clean — доля светлых тонов, которые становятся чистой бумагой."""
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    if clean:
        a0 = np.asarray(g).astype(float) / 255
        g = Image.fromarray((np.clip(a0 / (1 - clean), 0, 1) * 255).astype("uint8"))
    if angle:
        g = g.rotate(angle, expand=True, fillcolor=255)
    w, h = g.size
    small = g.resize((w // cell, h // cell), Image.BOX)
    out = Image.new("RGB", (w, h), hex_rgb(paper))
    d = ImageDraw.Draw(out)
    a = np.asarray(small).astype(float) / 255
    if not invert:
        a = 1 - a
    for y in range(a.shape[0]):
        for x in range(a.shape[1]):
            r = cell * 0.62 * np.sqrt(a[y, x])
            if r > 0.4:
                cx, cy = x * cell + cell / 2, y * cell + cell / 2
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=hex_rgb(ink))
    if angle:
        out = out.rotate(-angle, expand=False)
        ow, oh = im.size
        out = out.crop(((w - ow) // 2, (h - oh) // 2, (w - ow) // 2 + ow, (h - oh) // 2 + oh))
    return out


def pixelate(im, block):
    w, h = im.size
    return im.resize((max(1, w // block), max(1, h // block)), Image.BOX).resize((w, h), Image.NEAREST)


def glitch(im, slices=7, max_shift=80, seed=1, tint=None, y_range=None):
    """Горизонтальные срезы со сдвигом; часть срезов можно подкрасить. y_range — где разрешены срезы."""
    rnd = random.Random(seed)
    out = im.copy()
    w, h = im.size
    y_lo, y_hi = y_range or (0, h - 20)
    for _ in range(slices):
        y = rnd.randint(y_lo, y_hi)
        hh = rnd.randint(6, max(8, h // 14))
        dx = rnd.randint(-max_shift, max_shift)
        band = im.crop((0, y, w, y + hh))
        if tint and rnd.random() < 0.5:
            band = Image.blend(band, Image.new("RGB", band.size, hex_rgb(tint)), 0.55)
        out.paste(band, (dx, y))
    return out


def threshold(im, level=128, dark="#000000", light="#FFFFFF", blur=0):
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    if blur:
        g = g.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(g) > level
    d, l = np.array(hex_rgb(dark)), np.array(hex_rgb(light))
    return Image.fromarray(np.where(a[..., None], l, d).astype("uint8"))


def contour_field(w, h, seed=3, octaves=4):
    """Гладкое поле высот из шума — для топографических линий."""
    rng = np.random.default_rng(seed)
    field = np.zeros((h, w))
    for o in range(octaves):
        n = 3 * 2 ** o
        noise = rng.random((n + 1, n + 1))
        layer = np.asarray(Image.fromarray((noise * 255).astype("uint8")).resize((w, h), Image.BICUBIC)).astype(float) / 255
        field += layer / 2 ** o
    return (field - field.min()) / (field.max() - field.min())
