// ШОУРИЛ «MΛRΛTHON — VISUAL SYSTEM», 20 c, 120 BPM. Десять сцен по такту (2 c), переходы — лаймовая шторка.
"use strict";

const SCENES = ["GRID", "TYPE", "COLOR", "LOGO", "ICONS", "IMAGE", "DATA", "ORBIT", "POSTERS", "SYSTEM"];
const LIGHT = new Set([6]);                                   // сцены со светлым фоном: интерфейс тёмный
const [dotsC, dotsX] = makeCanvas(18, 18);
dotsX.fillStyle = "rgba(18,19,23,0.16)"; dotsX.beginPath(); dotsX.arc(9, 9, 2.2, 0, 7); dotsX.fill();

// ---------- 0: сетка и заголовок ----------
function sGrid(l) {
  bg(C.void);
  ctx.save(); ctx.strokeStyle = C.line; ctx.lineWidth = 1.5;
  for (let k = 1; k < 12; k++) {
    const p = E.outExpo(seg(l, .05 + k * .03, .65 + k * .03)), x = k * W / 12;
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H * p); ctx.stroke();
  }
  for (let k = 1; k < 8; k++) {
    const p = E.outExpo(seg(l, .15 + k * .04, .75 + k * .04)), y = k * H / 8;
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W * p, y); ctx.stroke();
  }
  ctx.restore();
  ctx.save(); ctx.strokeStyle = C.steel; ctx.lineWidth = 2;
  for (let i = 1; i < 12; i++) for (let j = 1; j < 8; j++) {
    const a = seg(l, .5 + (i + j) * .015, .7 + (i + j) * .015);
    if (a <= 0) continue;
    const x = i * W / 12, y = j * H / 8, r = 7 * E.outBack(a);
    ctx.beginPath(); ctx.moveTo(x - r, y); ctx.lineTo(x + r, y); ctx.moveTo(x, y - r); ctx.lineTo(x, y + r); ctx.stroke();
  }
  ctx.restore();
  const lp = E.outBack(seg(l, .95, 1.4));
  if (lp > 0) {
    ctx.save(); ctx.translate(1480, 300 + 380 * (1 - lp) * .2); ctx.scale(3.8 * lp, 3.8 * lp); ctx.fillStyle = C.terra; ctx.fill(LAMBDA); ctx.restore();
  }
  txt(scramble("VISUAL", seg(l, .3, .95), 3), 152, 520, { f: "Tektur", w: 800, size: 230, color: C.marble });
  txt(scramble("SYSTEM", seg(l, .45, 1.1), 5), 152, 750, { f: "Tektur", w: 800, size: 230, color: C.lime });
  txt(typed("MΛRΛTHON PROJECT · BRANDBOOK v2.0", seg(l, .85, 1.35)), 162, 830, { size: 28, color: C.dim, ls: 4 });
}

// ---------- 1: шрифты ----------
const TYPE = [["TEKTUR 800 — BRAND", "ΔΡΟΜΟΣ 42.195", "Tektur", 800, 196, C.lime, 330],
              ["PLAYFAIR DISPLAY 500 — TITLES", "530 BC · ATHENS", "PlayfairDisplay", 500, 196, C.marble, 600],
              ["MONTSERRAT 800 — INTERFACE", "ACCEPT CONTRACT", "Montserrat", 800, 132, C.marble, 810],
              ["JETBRAINS MONO — DATA", "SYS SCAN [YES] . . . . . . . OK..", "JetBrainsMono", 400, 70, C.dim, 960]];
function sType(l) {
  bg(C.void);
  TYPE.forEach(([label, s, f, w, size, color, y], k) => {
    const a = k * .5, p = E.outExpo(seg(l, a, a + .42));
    if (p <= 0) return;
    txt(label, 160, y - size * .82 - 14, { size: 18, color: C.lime, ls: 4, alpha: seg(l, a + .1, a + .3) });
    ctx.save(); ctx.beginPath(); ctx.rect(0, y - size, 160 + (W - 160) * p, size * 1.25); ctx.clip();
    txt(s, 160 - 80 * (1 - p), y, { f, w, size, color, ls: lerp(18, 0, p) });
    ctx.restore();
    ctx.fillStyle = C.lime; ctx.fillRect(160 + (W - 320) * p - 6, y - size * .9, 6, size * 1.05 * (1 - seg(l, a + .4, a + .5)));
  });
}

// ---------- 2: цвет ----------
const SW = [["LIME", "#C4F01A", C.void, 45], ["OBSIDIAN", "#121317", C.marble, 25], ["PANEL", "#1A1B20", C.marble, 8],
            ["MARBLE", "#ECE8DF", C.void, 10], ["ASH", "#8E8F94", C.void, 5], ["TERRACOTTA", "#D2602A", C.void, 7]];
function sColor(l) {
  bg(C.void);
  const m = E.inOutExpo(seg(l, 1.0, 1.6));
  let x = 0;
  SW.forEach(([name, hex, fg, pct], i) => {
    const w = lerp(W / 6, W * pct / 100, m);
    const h = H * E.outExpo(seg(l, i * .07, i * .07 + .6));
    ctx.fillStyle = hex; ctx.fillRect(x, H - h, w + 1, h);
    if (name === "OBSIDIAN") { ctx.strokeStyle = C.steel; ctx.lineWidth = 2; ctx.strokeRect(x + 1, H - h + 1, w - 2, h); }
    ctx.save(); ctx.beginPath(); ctx.rect(x, 0, w, H); ctx.clip();
    const a = seg(l, i * .07 + .35, i * .07 + .6);
    txt(name, x + 34, H - 190, { f: "Tektur", w: 800, size: 40, color: fg, alpha: a });
    txt(scramble(hex, seg(l, i * .07 + .4, i * .07 + .85), i + 2), x + 36, H - 140, { size: 24, color: fg, alpha: a, ls: 2 });
    txt(`${pct}%`, x + 36, H - 104, { size: 20, color: fg, alpha: m, ls: 2 });
    ctx.restore();
    x += w;
  });
}

// ---------- 3: построение логотипа ----------
let LOGO_LEN = null;
function logoLengths() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); document.body.appendChild(svg);
  LOGO_LEN = LOGO.map(L => { const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", L.d); svg.appendChild(p); return p.getTotalLength(); });
  svg.remove();
}
function sLogo(l) {
  bg(C.void);
  const sc = 1.7, x0 = (W - LOGO_W * sc) / 2, y0 = 400, hh = 100 * sc;
  ctx.save(); ctx.strokeStyle = C.steel; ctx.lineWidth = 1.5; ctx.setLineDash([8, 10]);
  for (const [y, d] of [[y0, 0], [y0 + hh / 2, .08], [y0 + hh, .04]]) {
    const p = E.outExpo(seg(l, d, d + .5)); ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W * p, y); ctx.stroke();
  }
  LOGO.forEach((L, i) => {
    const p = E.outExpo(seg(l, .1 + i * .03, .5 + i * .03));
    for (const x of [x0 + L.x * sc, x0 + (L.x + L.w) * sc]) { ctx.beginPath(); ctx.moveTo(x, y0 - 60); ctx.lineTo(x, y0 - 60 + (hh + 120) * p); ctx.stroke(); }
  });
  ctx.restore();
  LOGO.forEach((L, i) => {
    const len = LOGO_LEN[i], p = E.inOutCubic(seg(l, .3 + i * .05, .95 + i * .05)), f = E.outCubic(seg(l, 1.05 + i * .02, 1.3 + i * .02));
    ctx.save(); ctx.translate(x0 + L.x * sc, y0); ctx.scale(sc, sc);
    if (f > 0) { ctx.globalAlpha = f; ctx.fillStyle = L.acc ? (l > 1.28 ? C.lime : C.marble) : C.marble; ctx.fill(L.p, "evenodd"); ctx.globalAlpha = 1; }
    ctx.setLineDash([len, len]); ctx.lineDashOffset = len * (1 - p);
    ctx.strokeStyle = L.acc ? C.lime : C.marble; ctx.lineWidth = 3.5 / sc; ctx.stroke(L.p);
    // светящаяся «головка» пера в конце линии
    if (p > 0 && p < 1) { ctx.globalAlpha = .35; ctx.lineWidth = 9 / sc; ctx.setLineDash([6 / sc, len]); ctx.lineDashOffset = -(len * p - 6 / sc); ctx.stroke(L.p); }
    ctx.restore();
  });
  const aa = seg(l, .9, 1.15);
  if (aa > 0) {
    const lx = x0 + 134 * sc, ly = y0 + hh;
    ctx.save(); ctx.globalAlpha = aa; ctx.strokeStyle = C.terra; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(lx, ly, 70, -Math.PI / 2 + .02 - 1.2, -Math.PI / 2 + .02 - (Math.PI / 2 - 1.208)); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(lx + 120, ly); ctx.stroke();
    ctx.restore();
    txt("69.2°", lx - 120, ly + 50, { size: 22, color: C.terra, alpha: aa, ls: 2 });
  }
  txt("CAP 100U", x0 - 30, y0 + 6, { size: 18, color: C.dim, align: "right", alpha: seg(l, .3, .5) });
  txt("BASE 0U", x0 - 30, y0 + hh + 6, { size: 18, color: C.dim, align: "right", alpha: seg(l, .3, .5) });
  txt("STROKE 20U", x0 + LOGO_W * sc, y0 + hh + 80, { size: 18, color: C.dim, align: "right", ls: 2, alpha: seg(l, .7, .9) });
  txt("Λ — НЕ «A»", x0, y0 + hh + 80, { size: 18, color: C.lime, ls: 2, alpha: seg(l, 1.3, 1.5) });
}

// ---------- 4: пиксельные иконки ----------
let ICON_PX = null;
function sIcons(l) {
  bg(C.void);
  if (!ICON_PX) {
    const r = rng(11);
    ICON_PX = Object.entries(DATA.icons).map(([name, rows]) => {
      const px = [], ox = Math.floor((12 - Math.max(...rows.map(s => s.length))) / 2), oy = Math.floor((12 - rows.length) / 2);
      rows.forEach((s, y) => [...s].forEach((c, x) => { if (c === "#") px.push([x + ox, y + oy, r()]); }));
      px.sort((a, b) => a[2] - b[2]);
      return { name, px, warm: ["amphora", "column", "helmet", "warning"].includes(name) };
    });
  }
  const cell = 9, col = 168, x0 = (W - col * 10) / 2 + 30;
  ICON_PX.forEach((ic, i) => {
    const c = i % 10, rr = Math.floor(i / 10);
    const wave = -18 * Math.max(0, Math.sin((l - 1.15) * 7 - c * .5)) * (l > 1.15 && l < 1.85 ? 1 : 0);
    const x = x0 + c * col, y = 330 + rr * 300 + wave;
    const p = seg(l, .05 + i * .035, .5 + i * .035), n = Math.floor(p * ic.px.length);
    ctx.fillStyle = ic.warm ? C.terra : C.lime;
    for (let k = 0; k < n; k++) ctx.fillRect(x + ic.px[k][0] * cell, y + ic.px[k][1] * cell, cell - 1, cell - 1);
    ctx.strokeStyle = C.line; ctx.lineWidth = 1; ctx.strokeRect(x - 12, y - 12, 12 * cell + 24, 12 * cell + 24);
    txt(ic.name.toUpperCase(), x + 54, y + 12 * cell + 52, { size: 16, color: C.dim, align: "center", ls: 2, alpha: seg(l, .45 + i * .035, .6 + i * .035) });
  });
}

// ---------- 5: обработка фото ----------
function sImage(l) {
  bg(C.void);
  const z = 1.0 + .06 * E.inOutCubic(seg(l, 0, 2));
  const layers = [["trSrc", "SRC"], ["trDuo", "DUOTONE"], ["trHalf", "HALFTONE"], ["trPix", "PIXEL 24"]];
  cover(IMG.trSrc, z);
  let label = "SRC", divider = -1;
  layers.slice(1).forEach(([key, name], i) => {
    const a = .15 + i * .45, p = E.inOutExpo(seg(l, a, a + .42));
    if (p <= 0) return;
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, W * p, H); ctx.clip(); cover(IMG[key], z); ctx.restore();
    if (p < 1) { divider = W * p; label = name; } else label = name;
  });
  if (divider >= 0) {
    ctx.fillStyle = C.lime; ctx.fillRect(divider - 3, 0, 6, H);
    sticker(label, Math.min(divider + 14, W - 300), 150, C.lime, C.void, 22);
  } else sticker(label, 80, 150, C.lime, C.void, 22);
  sticker("SRC MET 14.130.12", 80, H - 170, C.void, C.marble, 18);
}

// ---------- 6: данные города (светлая тема) ----------
function sData(l) {
  bg(C.marble);
  const [sx, sy] = DATA.city.strelka, z = 1.12 - .08 * E.inOutCubic(seg(l, 0, 2));
  ctx.save(); ctx.translate(sx, sy); ctx.scale(z, z); ctx.translate(-sx, -sy);
  drawCity(seg(l, 0, 1.6), { water: "#D6CFBF", minor: "#CBC4B5", mid: "#B4AD9E", main: "#8A8478", tram: C.terra, bridge: C.void, stop: C.void },
           { spread: .5, stopR: 2 });
  ctx.restore();
  const n = E.outCubic(seg(l, .15, 1.5));
  ctx.fillStyle = C.void; ctx.fillRect(80, 130, 620, 200);
  txt("NODE", 110, 186, { size: 22, color: C.dim, ls: 4 });
  txt(String(Math.round(4011 * n)).padStart(4, "0"), 106, 292, { w: 700, size: 104, color: C.marble });
  txt("EDGE", 430, 186, { size: 22, color: C.dim, ls: 4 });
  txt(String(Math.round(286 * n)).padStart(3, "0"), 426, 292, { w: 700, size: 104, color: C.lime });
  txt("SRC: OPENSTREETMAP", W - 80, H - 130, { size: 18, color: C.void, align: "right", ls: 2 });
}

// ---------- 7: орбита ----------
function sOrbit(l) {
  bg(C.void);
  const [iw, ih] = DATA.satSize, [px, py] = DATA.satStrelka;
  const s = Math.max(W / iw, H / ih) * (1.7 + .5 * E.inOutCubic(seg(l, 0, 2)));
  const x = clamp(W / 2 - px * s, W - iw * s, 0), y = clamp(H / 2 - py * s, H - ih * s, 0);
  ctx.drawImage(IMG.satLime, x, y, iw * s, ih * s);
  const sx = x + px * s, sy = y + py * s;
  const r = 1900 * E.inOutCubic(seg(l, 1.1, 1.85));
  if (r > 0) {
    ctx.save(); ctx.beginPath(); ctx.arc(sx, sy, r, 0, 7); ctx.clip(); ctx.drawImage(IMG.satHalf, x, y, iw * s, ih * s); ctx.restore();
    ctx.save(); ctx.strokeStyle = C.lime; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(sx, sy, r, 0, 7); ctx.stroke(); ctx.restore();
  }
  const lock = l >= 1.0, rr = lerp(280, 80, E.outExpo(seg(l, .1, 1.0)));
  ctx.save(); ctx.strokeStyle = r > 0 ? C.lime : C.void; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(0, sy); ctx.lineTo(W, sy); ctx.moveTo(sx, 0); ctx.lineTo(sx, H); ctx.stroke();
  ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(sx, sy, rr, 0, 7); ctx.stroke();
  ctx.restore();
  ctx.fillStyle = C.terra; ctx.fillRect(sx - 9, sy - 9, 18, 18);
  if (lock) sticker("VLG×OKA [LOCK]", sx + 110, sy - 150, C.void, C.lime, 24);
  sticker(r > 0 ? "HALFTONE 9 PX" : "DUOTONE", 80, 150, C.void, C.lime, 20);
  sticker(scramble("N56.3269  E44.0059", seg(l, .1, .8), 2), W - 470, 150, C.void, C.marble, 22);
}

// ---------- 8: стена постеров ----------
let ORDER = null;
function sWall(l) {
  bg(C.void);
  if (!ORDER) { const r = rng(5); ORDER = DATA.img.posters.map((_, i) => [i, r()]).sort((a, b) => a[1] - b[1]).map(a => a[0]); }
  const pw = 268, ph = 335, gap = 28, cols = 5;
  ctx.save(); ctx.translate(W / 2, H / 2); ctx.rotate(-12 * Math.PI / 180);
  const z = 1.18 + .06 * E.inOutCubic(seg(l, 0, 2)); ctx.scale(z, z);
  ctx.translate(-(cols * pw + (cols - 1) * gap) / 2, -(4 * ph + 3 * gap) / 2 + lerp(220, -200, E.inOutCubic(seg(l, 0, 2))));
  DATA.img.posters.forEach((_, i) => {
    const order = ORDER.indexOf(i), p = E.outBack(seg(l, order * .028, order * .028 + .4));
    if (p <= 0) return;
    const c = i % cols, r = Math.floor(i / cols), x = c * (pw + gap), y = r * (ph + gap);
    ctx.save(); ctx.translate(x + pw / 2, y + ph / 2); ctx.scale(p, p);
    const sel = i === 7 && l > 1.0;
    ctx.globalAlpha = l > 1.0 && !sel ? .55 : 1;
    ctx.drawImage(IMG["poster" + i], -pw / 2, -ph / 2, pw, ph);
    if (sel) { ctx.strokeStyle = C.lime; ctx.lineWidth = 8; ctx.strokeRect(-pw / 2 - 8, -ph / 2 - 8, pw + 16, ph + 16); }
    ctx.restore();
  });
  ctx.restore();
  if (l > 1.0) sticker("POSTER 08 [SELECTED]", W - 470, H - 210, C.lime, C.void, 22);
  txt("20 POSTERS · 1080×1350", 80, H - 160, { size: 20, color: C.marble, ls: 3, alpha: seg(l, .4, .6) });
}

// ---------- 9: финал ----------
function sEnd(l) {
  bg(C.void);
  const sc = 1.3, x0 = (W - LOGO_W * sc) / 2, y0 = 380;
  ctx.save(); ctx.beginPath(); ctx.rect(0, y0 - 10, W, 100 * sc + 20); ctx.clip();
  logo(x0, y0, sc, C.marble, C.lime, (i) => ({ dy: (1 - E.outExpo(seg(l, i * .045, .45 + i * .045))) * 160 }));
  ctx.restore();
  txt(scramble("VISUAL SYSTEM · v2.0", seg(l, .35, .85), 8), W / 2, y0 + 100 * sc + 100, { f: "Tektur", w: 700, size: 40, ls: 14, color: C.lime, align: "center" });
  txt("SRC: THE MET OPEN ACCESS (CC0) · NASA HLS / COPERNICUS SENTINEL-2 · OPENSTREETMAP", W / 2, y0 + 100 * sc + 170,
      { size: 18, ls: 2, color: C.dim, align: "center", alpha: seg(l, .7, 1.0) });
  txt("ΔΡΟΜΟΣ", W / 2, H - 150, { size: 26, ls: 16, color: C.terra, align: "center", alpha: seg(l, .9, 1.1) });
}

const SCENE_FN = [sGrid, sType, sColor, sLogo, sIcons, sImage, sData, sOrbit, sWall, sEnd];

// ---------- интерфейс монтажа поверх сцен ----------
function hud(t) {
  const k = Math.min(9, Math.floor(t / 2)), light = LIGHT.has(k), a = seg(t, .25, .55) * (1 - seg(t, 19.2, 19.45));
  const fg = light ? C.void : C.marble, acc = light ? C.terra : C.lime;
  txt(`SYS.${String(k).padStart(2, "0")}`, 80, 92, { size: 22, color: acc, ls: 3, alpha: a });
  txt(SCENES[k], 210, 92, { size: 22, color: fg, ls: 3, alpha: a });
  txt("MΛRΛTHON — VISUAL SYSTEM", W - 80, 92, { size: 18, color: light ? C.void : C.dim, ls: 3, align: "right", alpha: a });
  ctx.save(); ctx.globalAlpha = a;
  for (let i = 0; i < 10; i++) {
    const x = 80 + i * 66;
    ctx.fillStyle = light ? "rgba(18,19,23,.18)" : C.line; ctx.fillRect(x, H - 70, 60, 6);
    const p = i < k ? 1 : i === k ? (t - k * 2) / 2 : 0;
    ctx.fillStyle = i === k ? acc : fg; ctx.globalAlpha = a * (i === k ? 1 : .5); ctx.fillRect(x, H - 70, 60 * p, 6); ctx.globalAlpha = a;
  }
  ctx.restore();
  const f = Math.round(t * FPS), tc = `00:00:${String(Math.floor(f / FPS)).padStart(2, "0")}:${String(f % FPS).padStart(2, "0")}`;
  txt(tc, W - 80, H - 58, { size: 20, color: light ? C.void : C.dim, ls: 2, align: "right", alpha: a });
}

function renderFrame(t) {
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
  const k = Math.min(9, Math.floor(t / 2));
  SCENE_FN[k](t - k * 2);
  hud(t);
  // переход: лаймовая шторка закрывает кадр ровно в момент склейки
  for (let b = 2; b < 20; b += 2) {
    const p = seg(t, b - .2, b + .2);
    if (p > 0 && p < 1) {
      const x = lerp(-W, W, E.inOutCubic(p));
      ctx.fillStyle = C.lime; ctx.fillRect(x, 0, W, H);
      ctx.fillStyle = C.terra; ctx.fillRect(x + W - 10, 0, 10, H);
      txt(`SYS.${String(b / 2).padStart(2, "0")}`, x + W - 60, H / 2 + 20, { f: "Tektur", w: 800, size: 64, color: C.void, align: "right" });
    }
  }
  let g = 0, split = 0;
  for (let b = 2; b < 20; b += 2) { g = Math.max(g, .5 * pulse(t, b + .2, .14)); split = Math.max(split, 10 * pulse(t, b + .2, .16)); }
  g = Math.max(g, .4 * pulse(t, 7.3, .1));
  glitch(g, Math.floor(t * FPS) * 7 + 1);
  rgbSplit(split);
  flash(C.lime, .3 * pulse(t, 7.3, .1));
  crt(t, { grain: .14, scan: .45 });
  if (t < .45) crtOn(t / .45);
  if (t >= 19.45) crtOff(seg(t, 19.45, 19.95));
}

window.READY = false;
const LOADS = [["trSrc", DATA.img.trSrc], ["trDuo", DATA.img.trDuo], ["trHalf", DATA.img.trHalf], ["trPix", DATA.img.trPix],
               ["satLime", DATA.img.satLime], ["satHalf", DATA.img.satHalf]];
DATA.img.posters.forEach((p, i) => LOADS.push(["poster" + i, p]));
loadAll(LOADS).then(() => { prepCity(); logoLengths(); renderFrame(0); window.READY = true; });
