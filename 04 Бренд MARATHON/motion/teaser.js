// ТИЗЕР MΛRΛTHON PROJECT, 20 c, 120 BPM. Склейки и удары — на долях такта (кратны 0.5 c).
"use strict";
// в тизере все надписи русские (кроме греческого слоя), поэтому и «шум» расшифровки без латиницы
GLYPHS = "ΛΔΣΩΞΨΦΘЖЩШЮЯФДЛБГЦЧЭ#%&*+=<>/0123456789";

const HITS = [2, 8, 12, 12.5, 13, 13.5, 14, 17];            // удары: тряска, вспышка, расслоение
const CUTS = [2, 4, 4.5, 5, 5.5, 6, 8, 10, 12, 12.5, 13, 13.5, 14, 17];
const [dotsC, dotsX] = makeCanvas(18, 18);
dotsX.fillStyle = "rgba(18,19,23,0.16)"; dotsX.beginPath(); dotsX.arc(9, 9, 2.2, 0, 7); dotsX.fill();
function dots(alpha = 1) { ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = ctx.createPattern(dotsC, "repeat"); ctx.fillRect(0, 0, W, H); ctx.restore(); }
function blink(t, rate = 4) { return Math.floor(t * rate) % 2 === 0; }

// ---------- 0–2: загрузка ----------
const BOOT = [["> СКАН СИСТЕМЫ .......... ", "[ДА]", .35, .85, C.marble],
              ["> СВЯЗЬ ................. ", "[ЕСТЬ]", .9, 1.35, C.marble],
              ["> ИСТОЧНИК СИГНАЛА ...... ", "ΜΑΡΑΘΩΝ", 1.4, 1.9, C.terra]];
function boot(t) {
  bg(C.black);
  BOOT.forEach(([a, b, t0, t1, col], i) => {
    const p = seg(t, t0, t1);
    if (p <= 0) return;
    const s = typed(a + b, p), y = 470 + i * 66, o = { size: 36, ls: 2 };
    txt(s.slice(0, a.length), 250, y, { ...o, color: C.lime });
    if (s.length > a.length) txt(s.slice(a.length), 250 + textWidth(a, o), y, { ...o, color: col });
    const next = BOOT[i + 1];
    const current = !next || t < next[2];
    if (current && blink(t)) { ctx.fillStyle = C.lime; ctx.fillRect(250 + textWidth(s, o) + 8, y - 32, 20, 38); }
  });
  txt("ЗАГРУЗКА [01]", 80, 104, { size: 20, color: C.dim, ls: 4, alpha: seg(t, .25, .45) });
  txt("Λ-490", W - 80, 104, { size: 20, color: C.dim, ls: 4, align: "right", alpha: seg(t, .25, .45) });
  // полоса загрузки
  const bp = E.outCubic(seg(t, .3, 1.95));
  ctx.fillStyle = C.line; ctx.fillRect(250, 700, 900, 6);
  ctx.fillStyle = C.lime; ctx.fillRect(250, 700, 900 * bp, 6);
  txt(`${Math.round(bp * 100)}%`, 1170, 708, { size: 20, color: C.dim });
}

// ---------- 2–4: исток ----------
function origin(t) {
  const l = t - 2;
  bg(C.void);
  cover(IMG.amphClose, 1.0 + .13 * E.inOutCubic(seg(l, 0, 2)), .48, .5);
  const g = ctx.createLinearGradient(0, H * .45, 0, H);
  g.addColorStop(0, "rgba(18,19,23,0)"); g.addColorStop(1, "rgba(18,19,23,.85)");
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  const p = E.outExpo(seg(l, .12, .7));
  ctx.save(); ctx.beginPath(); ctx.rect(0, 560, W, 330); ctx.clip();
  const big = { f: "PlayfairDisplay", w: 500, size: 330, color: C.marble };
  txt("490", 112, 860 + (1 - p) * 320, big);
  const p2 = E.outExpo(seg(l, .22, .8));
  txt("ДО Н. Э.", 112 + textWidth("490", big) + 48, 860 + (1 - p2) * 320, { ...big, size: 140 });
  ctx.restore();
  txt(scramble("ΜΑΡΑΘΩΝ → ΑΘΗΝΑΙ", seg(l, .45, 1.1), 4), 124, 924, { size: 30, color: C.lime, ls: 10 });
  if (l > .25) sticker("МУЗЕЙ МЕТРОПОЛИТЕН · 14.130.12", 112, 160, C.lime, C.void, 22, seg(l, .25, .35));
  reg(W - 150, 190, "ИСТОК [НАЙДЕН]", C.marble, true, seg(l, .6, .75));
}

// ---------- 4–6: забег ----------
function run(t) {
  const l = t - 4, k = Math.min(3, Math.floor(l / BEAT)), lt = l - k * BEAT;
  bg(C.void);
  const im = [IMG.runA, IMG.runB, IMG.runC, IMG.runD][k];
  cover(im, 1.1 - .1 * E.outCubic(seg(lt, 0, .5)), .5, .5, 1, (k % 2 ? -1 : 1) * 60 * (1 - E.outExpo(seg(lt, 0, .5))));
  ctx.save(); ctx.globalAlpha = .35; ctx.strokeStyle = C.marble; ctx.lineWidth = 2;
  for (let i = 0; i < 16; i++) {
    const y = 140 + hash(i + k * 20) * (H - 280), len = 240 + hash(i * 3 + k) * 520;
    const x = ((lt * 4200 + hash(i * 5) * W * 2) % (W + 900)) - 450;
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + len, y); ctx.stroke();
  }
  ctx.restore();
  const km = 42.195 * E.inOutCubic(seg(l, .05, 1.92));
  ctx.fillStyle = C.void; ctx.fillRect(100, 660, 760, 250);
  txt("КМ", 140, 735, { f: "Tektur", w: 800, size: 48, color: C.lime, ls: 2 });
  txt(km.toFixed(3).padStart(6, "0"), 128, 878, { w: 700, size: 156, color: C.marble });
  txt("/ 42.195", 840, 735, { size: 24, color: C.dim, align: "right" });
  sticker(`КАДР 0${k + 1}`, W - 280, 160, C.void, C.marble, 22);
  txt("ΔΡΟΜΟΣ", W - 112, 922, { f: "Tektur", w: 800, size: 64, color: k === 1 ? C.void : C.lime, ls: 8, align: "right" });
  flash(C.lime, .25 * pulse(t, 4 + k * BEAT, .1));
}

// ---------- 6–8: весть ----------
function message(t) {
  const l = t - 6, ox = 230, oy = 860;
  bg(C.void);
  const grow = E.outExpo(seg(l, 0, .7));
  ctx.save(); ctx.lineCap = "round";
  for (let i = 0; i < 54; i++) {
    const a = (-93 + i * 1.75 + l * 2.2) * Math.PI / 180, big = i % 6 === 0;
    ctx.strokeStyle = big ? C.terra : C.lime; ctx.globalAlpha = big ? .9 : .3; ctx.lineWidth = big ? 3 : 2;
    ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ox + Math.cos(a) * 2700 * grow, oy + Math.sin(a) * 2700 * grow); ctx.stroke();
  }
  ctx.setLineDash([4, 12]); ctx.strokeStyle = C.marble; ctx.lineWidth = 1.5;
  for (let k = 0; k < 9; k++) {
    const r = (l * 760 + k * 230) % 2100;
    ctx.globalAlpha = .4 * (1 - r / 2100); ctx.beginPath(); ctx.arc(ox, oy, r, 0, Math.PI * 2); ctx.stroke();
  }
  ctx.restore();
  ctx.fillStyle = C.lime; ctx.beginPath(); ctx.arc(ox, oy, 16 + 6 * Math.sin(l * 18), 0, 7); ctx.fill();
  for (const [s, y, size, a, x] of [["ВЕСТЬ", 470, 300, .1, 180], ["АФИНЫ", 660, 190, .28, 400]]) {
    const p = E.outExpo(seg(l, a, a + .45));
    ctx.save(); ctx.beginPath(); ctx.rect(0, y - size * .82, W, size * 1.02); ctx.clip();
    txt(s, x, y + (1 - p) * size, { f: "PlayfairDisplay", w: 500, size, color: C.marble });
    ctx.restore();
  }
  // стрелка рисуется линиями: в шрифте она слишком витиеватая
  const ap = E.outExpo(seg(l, .28, .7));
  if (ap > 0) {
    ctx.save(); ctx.strokeStyle = C.lime; ctx.lineWidth = 12; ctx.lineCap = "square";
    const x0 = 190, x1 = lerp(190, 360, ap), y0 = 596;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y0); ctx.moveTo(x1 - 40, y0 - 40); ctx.lineTo(x1, y0); ctx.lineTo(x1 - 40, y0 + 40); ctx.stroke();
    ctx.restore();
  }
  const done = l >= 1.3;
  if (l > .6) sticker(done ? "[ДОСТАВЛЕНО]" : "[ОТПРАВКА..]", 186, 712, done ? C.lime : C.terra, C.void, 26);
  txt(typed("ΝΕΝΙΚΗΚΑΜΕΝ", seg(l, 1.4, 1.9)), 190, 830, { size: 40, color: C.lime, ls: 14 });
  txt("ОТКУДА  38.1550° С.Ш.  23.9630° В.Д.", ox + 70, oy + 8, { size: 20, color: C.lime, ls: 2, alpha: seg(l, .3, .5) });
  txt("КУДА    37.9838° С.Ш.  23.7275° В.Д.", ox + 70, oy + 40, { size: 20, color: C.dim, ls: 2, alpha: seg(l, .4, .6) });
  flash(C.lime, .3 * pulse(t, 7.3, .12));
}

// ---------- 8–10: спутник, наведение на Стрелку ----------
function now(t) {
  const l = t - 8;
  bg(C.void);
  const im = IMG.satLime, [iw, ih] = DATA.satSize, [px, py] = DATA.satStrelka;
  const s = Math.max(W / iw, H / ih) * (1 + 1.75 * E.inOutCubic(seg(l, 0, 1.75)));
  const m = E.inOutCubic(seg(l, 0, 1.3));
  let x = lerp(W / 2 - iw * s / 2, W / 2 - px * s, m), y = lerp(H / 2 - ih * s / 2, H / 2 - py * s, m);
  x = clamp(x, W - iw * s, 0); y = clamp(y, H - ih * s, 0);
  ctx.drawImage(im, x, y, iw * s, ih * s);
  const sx = x + px * s, sy = y + py * s;
  const lock = l >= 1.3, lp = E.outBack(seg(l, 1.3, 1.5));
  ctx.save(); ctx.strokeStyle = C.void; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(0, sy); ctx.lineTo(W, sy); ctx.moveTo(sx, 0); ctx.lineTo(sx, H); ctx.stroke();
  const rr = lerp(300, 74, E.outExpo(seg(l, .25, 1.3)));
  ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(sx, sy, rr, 0, 7); ctx.stroke();
  for (let i = 0; i < 12; i++) {
    const a = i / 12 * Math.PI * 2 + l * (lock ? 0 : 1.6);
    ctx.beginPath(); ctx.moveTo(sx + Math.cos(a) * (rr + 8), sy + Math.sin(a) * (rr + 8));
    ctx.lineTo(sx + Math.cos(a) * (rr + 26), sy + Math.sin(a) * (rr + 26)); ctx.stroke();
  }
  if (lock) {
    const b = 120 - 30 * lp;
    ctx.strokeStyle = C.terra; ctx.lineWidth = 6;
    for (const [dx, dy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      ctx.beginPath(); ctx.moveTo(sx + dx * b, sy + dy * (b - 34)); ctx.lineTo(sx + dx * b, sy + dy * b); ctx.lineTo(sx + dx * (b - 34), sy + dy * b); ctx.stroke();
    }
  }
  ctx.restore();
  ctx.fillStyle = C.terra; ctx.fillRect(sx - 9, sy - 9, 18, 18);
  if (lock) sticker("ВОЛГА × ОКА [ЗАХВАТ]", sx + 110, sy - 150, C.void, C.lime, 24);
  sticker("СНИМОК СО СПУТНИКА · 11.06.2024", 80, 70, C.void, C.marble, 20);
  sticker("ВЫСОТА 786 КМ", 80, 124, C.marble, C.void, 20);
  const cs = scramble("56.3269° С.Ш.  44.0059° В.Д.", seg(l, .2, .9), 2);
  sticker(cs, W - 80 - textWidth(cs, { size: 22, ls: 22 * .08 }) - 22 * 1.4, 70, C.void, C.lime, 22);
  sticker("ДАННЫЕ: NASA HLS / COPERNICUS SENTINEL-2", 80, H - 120, C.void, C.dim, 16);
  txt("52", W - 90, H - 80, { f: "Tektur", w: 800, size: 120, color: C.void, align: "right" });
  flash(C.lime, .35 * pulse(t, 9.3, .1));
}

// ---------- 10–12: город собирается из данных ----------
function network(t) {
  const l = t - 10;
  bg(C.void);
  const [sx, sy] = DATA.city.strelka;
  ctx.save();
  const z = 1.18 - .12 * E.inOutCubic(seg(l, 0, 2));
  ctx.translate(sx, sy); ctx.scale(z, z); ctx.translate(-sx, -sy);
  drawCity(seg(l, 0, 1.75), { water: "#24262D", minor: "#2E2F35", mid: "#3D3E45", main: "#5A5B62", tram: C.lime, bridge: C.marble, stop: C.lime },
           { spread: .5, stopR: 2.2 });
  ctx.fillStyle = C.terra; const q = 1 + .25 * Math.sin(l * 14); ctx.fillRect(sx - 9 * q, sy - 9 * q, 18 * q, 18 * q);
  ctx.restore();
  const n = E.outCubic(seg(l, .15, 1.6));
  ctx.fillStyle = C.void; ctx.fillRect(70, 60, 620, 210);
  txt("УЗЛЫ", 100, 120, { size: 22, color: C.dim, ls: 4 });
  txt(String(Math.round(4011 * n)).padStart(4, "0"), 96, 228, { w: 700, size: 110, color: C.marble });
  txt("СВЯЗИ", 420, 120, { size: 22, color: C.dim, ls: 4 });
  txt(String(Math.round(286 * n)).padStart(3, "0"), 416, 228, { w: 700, size: 110, color: C.lime });
  reg(W - 110, 110, "СЕТЬ [ПРОЛОЖЕНА]", C.lime, true, seg(l, 1.2, 1.4));
  txt("© УЧАСТНИКИ OPENSTREETMAP", W - 90, H - 70, { size: 18, color: C.dim, align: "right", ls: 2 });
  flash("#ffffff", .5 * seg(t, 11.8, 12) * seg(t, 11.8, 12));
}

// ---------- 12–14: удары ----------
const SLAM = [["ОДИН ГОРОД.", C.lime, C.void, 300], ["ОДНА КОМАНДА.", C.void, C.lime, 300],
              ["ОДИН МАРШРУТ.", C.lime, C.void, 300], ["42.195", C.terra, C.void, 470]];
function slam(t) {
  const l = t - 12;
  if (l >= 1.86) { bg(C.black); return; }               // тишина перед логотипом
  const k = Math.min(3, Math.floor(l / BEAT)), lt = l - k * BEAT, [word, back, fore, size] = SLAM[k];
  bg(back);
  if (back === C.lime || back === C.terra) dots(1);
  // русские слова длиннее: кегль подгоняется, чтобы слово всегда помещалось в кадр
  const fit = Math.min(size, (W - 240) / textWidth(word, { f: "Tektur", w: 800, size: 100 }) * 100);
  const sc = 1.22 - .22 * E.outExpo(seg(lt, 0, .22));
  ctx.save(); ctx.translate(W / 2, H / 2 + fit * .36); ctx.scale(sc, sc);
  txt(word, 0, 0, { f: "Tektur", w: 800, size: fit, color: fore, align: "center" });
  ctx.restore();
  const lab = [["ГОРОД [НАЙДЕН]", "ВОЛГА × ОКА"], ["КОМАНДА [В СБОРЕ]", "СВЯЗЬ [ЕСТЬ]"], ["МАРШРУТ [ПРОЛОЖЕН]", "УЗЛЫ 4011"], ["ДИСТАНЦИЯ [КМ]", "ΔΡΟΜΟΣ"]][k];
  reg(110, 110, lab[0], fore, false, 1);
  txt(lab[1], W - 90, H - 80, { size: 24, color: fore, ls: 6, align: "right" });
}

// ---------- 14–17: сборка логотипа ----------
function logoScene(t) {
  const l = t - 14;
  bg(C.void);
  ctx.save(); ctx.strokeStyle = C.line; ctx.lineWidth = 1;
  for (let i = 1; i < 12; i++) { const x = i * W / 12; ctx.globalAlpha = .55 * seg(l, i * .02, .3 + i * .02); ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
  ctx.restore();
  const rp = seg(l, 1.1, 1.7);
  if (rp > 0 && rp < 1) {
    for (let j = 5; j >= 0; j--) {
      ctx.save(); ctx.globalAlpha = j === 0 ? 1 : .45 * (1 - j / 6);
      runner(lerp(-1100, W + 400, rp) - j * 110, 150, 790, j === 0 ? C.terra : C.steel);
      ctx.restore();
    }
  }
  const sc = 1.55, lx = (W - LOGO_W * sc) / 2, ly = 400;
  ctx.save(); ctx.beginPath(); ctx.rect(0, ly - 10, W, 100 * sc + 20); ctx.clip();
  logo(lx, ly, sc, C.marble, C.lime, (i, L) => {
    const p = E.outExpo(seg(l, .05 + i * .06, .6 + i * .06));
    const color = L.acc ? (l < .95 ? (hash(Math.floor(l * 24) + i * 3) > .45 ? C.lime : C.marble) : C.lime) : C.marble;
    return { dy: (1 - p) * 200, color };
  });
  ctx.restore();
  txt(scramble("PROJECT", seg(l, .85, 1.35), 9), W / 2 + 22, ly + 100 * sc + 112, { f: "Tektur", w: 700, size: 56, ls: 44, color: C.marble, align: "center" });
  txt("СИРИУС.ЛЕТО · НИЖНИЙ НОВГОРОД", W / 2, ly + 100 * sc + 196, { size: 24, ls: 6, color: C.dim, align: "center", alpha: seg(l, 1.8, 2.2) });
  reg(110, 110, "ГОНЕЦ [В СТРОЮ]", C.lime, false, seg(l, 2, 2.2));
  reg(W - 110, H - 110, "ΔΡΟΜΟΣ", C.terra, true, seg(l, 2.1, 2.3));
}

// ---------- 17–20: финальная карточка ----------
function endCard(t) {
  const l = t - 17;
  bg(C.lime); dots(1);
  const z = 1 + .04 * E.inOutCubic(seg(l, 0, 2.4));
  ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2);
  const sc = 1.5;
  logo((W - LOGO_W * sc) / 2, 370, sc, C.void, C.terra);
  txt("PROJECT", W / 2 + 22, 370 + 100 * sc + 108, { f: "Tektur", w: 800, size: 58, ls: 44, color: C.void, align: "center" });
  ctx.restore();
  sticker("СВЯЗЬ [ЕСТЬ]", 80, 70, C.void, C.lime, 22);
  txt("ΔΡΟΜΟΣ", W - 90, 118, { size: 30, ls: 12, color: C.terra, align: "right" });
  const s = typed("КМ 00.0 / 42.195 — СТАРТ", seg(l, .3, .95));
  txt(s, 90, H - 86, { size: 30, color: C.void, ls: 3 });
  if (blink(t)) { ctx.fillStyle = C.void; ctx.fillRect(90 + textWidth(s, { size: 30, ls: 3 }) + 8, H - 114, 18, 34); }
  txt("СИРИУС.ЛЕТО · НИЖНИЙ НОВГОРОД", W - 90, H - 86, { size: 22, color: C.void, ls: 4, align: "right", alpha: seg(l, .6, .9) });
}

// ---------- кадр ----------
function renderFrame(t) {
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
  const [sx, sy] = shake(t, HITS, 26);
  ctx.save(); ctx.translate(sx, sy);
  if (t < 2) boot(t); else if (t < 4) origin(t); else if (t < 6) run(t); else if (t < 8) message(t);
  else if (t < 10) now(t); else if (t < 12) network(t); else if (t < 14) slam(t); else if (t < 17) logoScene(t); else endCard(t);
  ctx.restore();

  let g = 0;
  for (const c of CUTS) g = Math.max(g, pulse(t, c, .17));
  g = Math.max(g, .55 * pulse(t, 3, .1), .55 * pulse(t, 3.5, .1), t < 12 ? .6 * seg(t, 11.5, 12) * hash(Math.floor(t * 30)) : 0);
  glitch(g, Math.floor(t * FPS) * 13 + 5);
  let split = t < 12 ? 9 * seg(t, 11.3, 12) : 0;
  for (const h of HITS) split = Math.max(split, 18 * pulse(t, h, .24));
  rgbSplit(split);
  for (const h of [2, 8, 14, 17]) flash("#ffffff", .5 * pulse(t, h, .09));
  letterbox(132 * E.outExpo(seg(t, 2, 2.3)) * (1 - seg(t, 7.9, 8)));
  crt(t);
  if (t < .45) crtOn(t / .45);
  if (t >= 19.3) crtOff(seg(t, 19.3, 19.9));
}

window.READY = false;
loadAll([["amphClose", DATA.img.amphClose], ["runA", DATA.img.runA], ["runB", DATA.img.runB], ["runC", DATA.img.runC],
         ["runD", DATA.img.runD], ["satLime", DATA.img.satLime]]).then(() => { prepCity(); renderFrame(0); window.READY = true; });
