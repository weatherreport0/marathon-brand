"""Информационные листы MΛRΛTHON PROJECT, 1080×1350, из JSON-описаний.

Каждый файл templates/sheets/*.json — один лист. Поля:
    type    transmission | contract | checkpoint | exfiltrated
    code    короткий код листа, например "C-01"
    label   надпись над заголовком (по умолчанию — из типа)
    title   заголовок по-русски
    text    основной текст по-русски
    fields  строки [иконка, ЯРЛЫК, значение]; иконки — из svg/icons.svg
    button  текст кнопки внизу (необязательно)
    km      прогресс проекта в километрах (из 42.195)
    gain    сколько километров добавил этот этап (для exfiltrated)
Запуск: python templates/make_sheets.py            — все листы
        python templates/make_sheets.py c01_example — один лист
Результат: PNG — в «05 Картинки/Шаблоны листов», SVG — в templates/out
"""
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent
sys.path.insert(0, str(BRAND / "concepts"))
sys.path.insert(0, str(BRAND / "key"))
from make_concepts import COMMON_DEFS, DIM, LIME, MARBLE, TERRA, VOID, logo, reg  # noqa: E402
from make_key import EXTRA_DEFS, crt  # noqa: E402
sys.path.insert(0, str(BRAND / "tools"))
from paths import SHEETS_DIR  # noqa: E402

W, H = 1080, 1350
PANEL = "#1A1B20"
FONTS = {"serif": "PlayfairDisplay", "mono": "JetBrainsMono", "wide": "Montserrat", "brand": "Tektur"}

TYPES = {
    "transmission": {"chip": "TRANSMISSION", "label": "INCOMING TRANSMISSION", "accent": LIME},
    "contract": {"chip": "CONTRACT", "label": "PRIORITY CONTRACT", "accent": LIME},
    "checkpoint": {"chip": "CHECKPOINT", "label": "CHECKPOINT AHEAD", "accent": TERRA},
    "exfiltrated": {"chip": "EXFILTRATED", "label": "SEGMENT CLEARED", "accent": LIME},
}


# ---------- измерение текста настоящими шрифтами ----------
@lru_cache(None)
def _font(name):
    f = TTFont(BRAND / "fonts" / f"{name}.ttf")
    return f.getBestCmap(), f["hmtx"].metrics, f["head"].unitsPerEm


def text_width(text, family, size):
    cmap, hmtx, upm = _font(family)
    total = 0
    for ch in text:
        glyph = cmap.get(ord(ch))
        total += hmtx[glyph][0] if glyph in hmtx else upm * 0.6
    return total * size / upm


def wrap(text, family, size, max_w):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            trial = f"{cur} {word}".strip()
            if text_width(trial, family, size) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def fit_title(title, max_w, max_lines=3, start=88, smallest=54):
    """Подбирает кегль заголовка так, чтобы он влез в max_lines строк."""
    size = start
    while size > smallest:
        lines = wrap(title.upper(), FONTS["serif"], size, max_w)
        if len(lines) <= max_lines:
            return size, lines
        size -= 4
    return size, wrap(title.upper(), FONTS["serif"], size, max_w)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_doc(content):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f'<defs>{COMMON_DEFS}{EXTRA_DEFS}'
            f'<pattern id="hazard" width="24" height="24" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="12" height="24" fill="{TERRA}"/></pattern></defs>{content}</svg>')


# ---------- общие куски ----------
def bottom_band(km):
    return (f'<rect x="0" y="{H - 80}" width="{W}" height="80" fill="{VOID}"/>'
            f'<text x="60" y="{H - 30}" font-family="Tektur" font-weight="800" font-size="30" letter-spacing="3" fill="{LIME}">MΛRΛTHON PROJECT</text>'
            f'<text x="{W / 2 + 70}" y="{H - 31}" text-anchor="middle" font-family="JetBrainsMono" font-size="20" letter-spacing="2" fill="{DIM}">KM {km:04.1f}/42.195</text>'
            f'<text x="{W - 60}" y="{H - 31}" text-anchor="end" font-family="JetBrainsMono" font-size="22" letter-spacing="6" fill="{TERRA}">ΔΡΟΜΟΣ</text>')


def chip(x, y, label, code, accent):
    w = text_width(label, "Tektur", 30) * 1.0 + 44
    fg = VOID if accent == TERRA else LIME
    bg = TERRA if accent == TERRA else VOID
    cw = text_width(code, "JetBrainsMono", 24) + 36
    return (f'<rect x="{x}" y="{y}" width="{w:.0f}" height="58" fill="{bg}"/>'
            f'<text x="{x + 22}" y="{y + 40}" font-family="Tektur" font-weight="800" font-size="30" letter-spacing="1" fill="{fg}">{label}</text>'
            f'<rect x="{x + w + 8:.0f}" y="{y}" width="{cw:.0f}" height="58" fill="{MARBLE}"/>'
            f'<text x="{x + w + 26:.0f}" y="{y + 38}" font-family="JetBrainsMono" font-size="24" letter-spacing="1" fill="{VOID}">{esc(code)}</text>')


def field_rows(x, y, w, fields, accent, gap=58):
    out = []
    for i, (icon, label, value) in enumerate(fields):
        ry = y + i * gap
        out.append(f'<rect x="{x}" y="{ry - 40}" width="{w}" height="1" fill="#2C2D33"/>')
        out.append(f'<use href="#{icon}" x="{x}" y="{ry - 26}" width="24" height="24" fill="{accent}"/>')
        out.append(f'<text x="{x + 44}" y="{ry - 6}" font-family="JetBrainsMono" font-size="22" letter-spacing="1.5" fill="{DIM}">{esc(label)}</text>')
        out.append(f'<text x="{x + w}" y="{ry - 6}" text-anchor="end" font-family="JetBrainsMono" font-size="24" fill="{MARBLE}">{esc(value)}</text>')
    return "".join(out)


def button(x, y, w, text):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="84" rx="5" fill="{MARBLE}"/>'
            f'<rect x="{x + 26}" y="{y + 50}" width="24" height="20" rx="2" fill="{VOID}"/>'
            f'<text x="{x + 66}" y="{y + 70}" font-family="Montserrat" font-weight="800" font-size="30" fill="{VOID}">{esc(text.upper())}</text>')


# ---------- лист-досье: transmission / contract / checkpoint ----------
def dossier(s):
    t = TYPES[s["type"]]
    accent = t["accent"]
    px, py, pw = 60, 300, 960
    inner_x, inner_w = px + 48, pw - 96

    size, tlines = fit_title(s["title"], inner_w)
    body = wrap(s["text"], "JetBrainsMono", 28, inner_w)
    y = py + 70
    parts = [f'<text x="{inner_x}" y="{y}" font-family="JetBrainsMono" font-size="22" letter-spacing="2" fill="{DIM}">{esc(s.get("label", t["label"]))}</text>']
    y += 34
    for ln in tlines:
        y += size
        parts.append(f'<text x="{inner_x - 3}" y="{y}" font-family="PlayfairDisplay" font-weight="500" font-size="{size}" fill="{MARBLE}">{esc(ln)}</text>')
    y += 40
    for ln in body:
        y += 41
        parts.append(f'<text x="{inner_x}" y="{y}" font-family="JetBrainsMono" font-size="28" fill="{MARBLE}" opacity=".86">{esc(ln)}</text>')
    y += 92
    fields = s.get("fields", [])
    parts.append(field_rows(inner_x, y, inner_w, fields, accent))
    y += (len(fields) - 1) * 58 + 14 if fields else -60
    if s.get("button"):
        y += 30
        parts.append(button(inner_x, y, inner_w, s["button"]))
        y += 84
    ph = y - py + 44

    # крупные буквы логотипа — только если под панелью есть место, иначе торчат обрезки
    gap = (H - 80) - (py + ph)
    big_letters = logo(-40, py + ph + (gap - 220) / 2 + 6, 2.2, VOID, TERRA) if gap >= 250 else ""
    hazard = (f'<rect x="{px}" y="{py}" width="{pw}" height="14" fill="url(#hazard)"/>' if s["type"] == "checkpoint" else "")
    content = f"""
<rect width="{W}" height="{H}" fill="{LIME}"/>
<rect x="0" y="{H - 560}" width="{W}" height="480" fill="url(#dots)" opacity=".2"/>
<clipPath id="above"><rect width="{W}" height="{py}"/></clipPath>
<g clip-path="url(#above)"><g transform="translate(560,-40) scale(2.6)"><use href="#R" color="{VOID}"/></g></g>
{big_letters}
{chip(60, 60, t["chip"], s.get("code", ""), accent)}
<rect x="60" y="134" width="320" height="44" fill="{MARBLE}"/>
<text x="78" y="164" font-family="JetBrainsMono" font-size="20" letter-spacing="2" fill="{VOID}">KM {s.get("km", 0):04.1f}/42.195</text>
{reg(60, 236, s.get("scan", "SYS SCAN [YES].."), VOID)}
<g clip-path="url(#panelclip)"><rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="{VOID}"/>{hazard}</g>
{''.join(parts)}
<text transform="translate(1046,{py + 20}) rotate(90)" font-family="Tektur" font-weight="700" font-size="20" letter-spacing="4" fill="{VOID}">MΛRΛTHON × ΔΡΟΜΟΣ × 42.195 × VLG/OKA × Λ-490 ×</text>
{bottom_band(s.get("km", 0))}
{crt(.3, .2)}"""
    return svg_doc(content.replace("<g clip-path=\"url(#panelclip)\">", f'<clipPath id="panelclip"><rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8"/></clipPath><g clip-path="url(#panelclip)">', 1))


# ---------- лист-событие: exfiltrated ----------
def event(s):
    t = TYPES[s["type"]]
    nn_map = (BRAND / "key" / "nn_map.svg").read_text(encoding="utf-8")
    km, gain = s.get("km", 0), s.get("gain", 0)
    bar_w = 960
    done = bar_w * min(km, 42.195) / 42.195
    prev = bar_w * max(km - gain, 0) / 42.195
    sub = s.get("subtitle", s["title"]).upper()
    rows = field_rows(108, 880, 864, s.get("fields", []), LIME)
    content = f"""
<rect width="{W}" height="{H}" fill="{VOID}"/>
<g transform="translate(0,90) scale(2.7)" opacity=".75">{nn_map}</g>
<rect x="0" y="90" width="{W}" height="594" fill="url(#vig)"/>
{reg(80, 60, "CREW [RETAINED]", LIME)}
{reg(W - 80, 60, f"{esc(s.get('code', ''))} [CLEARED]", LIME, right=True)}
<rect x="60" y="430" width="960" height="190" fill="{LIME}"/>
<rect x="74" y="444" width="11" height="11" fill="none" stroke="{VOID}" stroke-width="2"/><rect x="995" y="444" width="11" height="11" fill="none" stroke="{VOID}" stroke-width="2"/>
<rect x="74" y="595" width="11" height="11" fill="none" stroke="{VOID}" stroke-width="2"/><rect x="995" y="595" width="11" height="11" fill="none" stroke="{VOID}" stroke-width="2"/>
<rect x="46" y="416" width="14" height="14" fill="{LIME}"/><rect x="1020" y="620" width="14" height="14" fill="{LIME}"/>
<path d="M110,515 H200 M155,490 V540 M880,515 H970 M925,490 V540" stroke="{VOID}" stroke-width="2"/>
<text x="540" y="545" text-anchor="middle" font-family="PlayfairDisplay" font-weight="500" font-size="104" fill="{VOID}">{t["chip"]}</text>
<rect x="60" y="565" width="960" height="2" fill="{VOID}"/>
<text x="540" y="604" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="28" fill="{VOID}">{esc(sub)}</text>
<rect x="60" y="690" width="960" height="{230 + 58 * (len(s.get('fields', [])) - 1)}" rx="8" fill="{PANEL}"/>
<text x="108" y="752" font-family="JetBrainsMono" font-size="22" letter-spacing="2" fill="{DIM}">{esc(s.get("label", t["label"]))}</text>
<text x="108" y="800" font-family="JetBrainsMono" font-size="26" fill="{MARBLE}" opacity=".86">{esc(s["text"])}</text>
{rows}
<text x="60" y="1150" font-family="JetBrainsMono" font-weight="700" font-size="64" fill="{LIME}">KM {km:04.1f}</text>
<text x="1020" y="1150" text-anchor="end" font-family="JetBrainsMono" font-size="28" fill="{DIM}">+{gain:.1f} / 42.195</text>
<rect x="60" y="1180" width="{bar_w}" height="10" fill="#2C2D33"/>
<rect x="60" y="1180" width="{prev:.0f}" height="10" fill="{MARBLE}"/>
<rect x="{60 + prev:.0f}" y="1180" width="{done - prev:.0f}" height="10" fill="{LIME}"/>
<g fill="{VOID}" stroke="{LIME}" stroke-width="3">{''.join(f'<circle cx="{60 + bar_w * k / 42.195:.0f}" cy="1185" r="9"/>' for k in (10.5, 21.1, 31.6))}</g>
{bottom_band(km)}
{crt(.3, .2)}"""
    return svg_doc(content)


def build(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    doc = event(spec) if spec["type"] == "exfiltrated" else dossier(spec)
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    f = out / f"{path.stem}.svg"
    f.write_text(doc, encoding="utf-8")
    subprocess.run([sys.executable, str(BRAND / "tools" / "render.py"), str(f), str(SHEETS_DIR / f"{path.stem}.png")], check=True)


if __name__ == "__main__":
    names = sys.argv[1:]
    files = [HERE / "sheets" / f"{n}.json" for n in names] if names else sorted((HERE / "sheets").glob("*.json"))
    for p in files:
        build(p)
