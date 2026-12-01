// ТИЗЕР-30 MΛRΛTHON PROJECT: греческий слой исходного тизера + схемы, связи, матрицы и цифры проекта.
// Подключается после teaser.js и берёт оттуда сцены boot…endCard; монтаж — по долям трека.
// Все цифры — из данных: сеть маршрутов и остановок OSM (prep_t30.py).
"use strict";

const BPM = 123.85, OFF = 0.48;          // измерено по треку: темп и первая сильная доля; такт — 10 долей
const SPB = 60 / BPM;
const b = n => OFF + n * SPB;              // время доли n
const DUR = 30;
const T = T30, S = T30.stats;
// [сцена, начало и конец в долях, начало и длина в исходном тизере (с)]; исходная доля 0.5 с = одна доля трека
const PLAN = [["boot", 0, 4, 0, 2], ["origin", 4, 8, 2, 2], ["run", 8, 12, 4, 2], ["message", 12, 16, 6, 2],
              ["now", 16, 20, 8, 2], ["net", 20, 26], ["hubs", 26, 32], ["matrix", 32, 38], ["calc", 38, 44],
              ["slam", 44, 48, 12, 2], ["logoScene", 48, 54, 14, 3], ["endCard", 54, 99, 17, 3]];
const ORIG = PLAN.filter(p => p.length === 5);
function toOur(ot) {
  for (const [, s0, , o0, ol] of ORIG) if (ot >= o0 && ot < o0 + ol) return s0 === 0 ? ot / ol * b(4) : b(s0) + (ot - o0) * 2 * SPB;
  return null;
}
function toOrig(t, [, s0, , o0, ol]) {
  if (s0 === 0) return t / b(4) * ol;                       // загрузка растянута от 0 до первой сцены
  return Math.min(o0 + (t - b(s0)) / (2 * SPB), o0 + ol - 1e-3);
}
const NEW_CUTS = PLAN.filter(p => p.length === 3).map(p => b(p[1]));
const HITS30 = HITS.map(toOur).filter(x => x !== null).concat(NEW_CUTS);
const CUTS30 = CUTS.map(toOur).filter(x => x !== null).concat(NEW_CUTS);
const FLASH30 = [2, 8, 14, 17].map(toOur).filter(x => x !== null).concat([b(20)]);
const scStart = name => b(PLAN.find(p => p[0] === name)[1]);

const HUB_NUM = i => String(i + 1).padStart(2, "0");
const short = s => s.replace("станция метро ", "ст. м. ").replace("Площадь", "пл.").replace("площадь", "пл.").toUpperCase();
const beatPulse = (t, dur = .22) => { const k = Math.floor((t - OFF) / SPB); return Math.max(pulse(t, b(k), dur), 0); };

// ---------- подготовка ----------
let LINES = [], WATER = null;
function prep() {
  WATER = new Path2D(T.water);
  LINES = T.lines.map(l => {
    const p = new Path2D();
    l.p.forEach(([x, y], i) => (i ? p.lineTo(x, y) : p.moveTo(x, y)));
    const [x, y] = l.p[0];
    return { ...l, path: p, d: Math.hypot(x - 1000, y - 520) };
  }).sort((u, v) => u.d - v.d);           // сеть прокладывается от центра к окраинам
}
function lineStyle(l) {
  if (l.m === "tram") return [C.terra, 1.4 + l.c * .12];
  if (l.c > 15) return [C.lime, 2 + l.c * .14];
  if (l.c > 8) return [C.marble, 1.4 + l.c * .1];
  if (l.c > 3) return [C.dim, 1.1];
  return [C.steel, 1];
}
function water(alpha = 1) {
  // выгрузка воды кончается на долготе 44.17 (x ≈ 1690): к этому краю Волга плавно растворяется
  const g = (r, gr, bl) => { const lg = ctx.createLinearGradient(1420, 0, 1680, 0);
    lg.addColorStop(0, `rgba(${r},${gr},${bl},1)`); lg.addColorStop(1, `rgba(${r},${gr},${bl},0)`); return lg; };
  ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = g(42, 44, 51); ctx.fill(WATER, "evenodd");
  ctx.strokeStyle = g(142, 143, 148); ctx.lineWidth = 1.5; ctx.stroke(WATER); ctx.restore();
}
function routeNet(p, alpha = 1, mono = null) {
  ctx.save(); ctx.globalAlpha *= alpha;
  ctx.lineCap = "round"; ctx.lineJoin = "round";
  const n = Math.floor(LINES.length * clamp(p));
  for (let i = 0; i < n; i++) {
    const [col, w] = lineStyle(LINES[i]);
    ctx.strokeStyle = mono || col; ctx.lineWidth = w; ctx.stroke(LINES[i].path);
  }
  ctx.restore();
}

// ---------- общие элементы ----------
const NUMS = [S.stops, S.routes, S.net_km, S.peak, 139, "3.65", S.named, "42.195", S.bus, S.tram, S.trolleybus, 480, "10.6"];
function digitRain(t, alpha, x0 = 0, x1 = W) {
  if (alpha <= 0) return;
  ctx.save(); ctx.globalAlpha = alpha;
  ctx.font = "400 16px JetBrainsMono"; ctx.fillStyle = C.steel;
  for (let c = 0; x0 + c * 42 < x1; c++) {
    const speed = 40 + hash(c) * 90, off = (t * speed + hash(c * 3) * 900) % 1200;
    for (let r = 0; r < 34; r++) {
      const y = (r * 34 + off) % 1200 - 60;
      const k = Math.floor(hash(c * 17 + r * 5 + Math.floor(t * 6)) * 100);
      const s = k < 7 ? String(NUMS[k % NUMS.length]) : String(k % 10);
      ctx.globalAlpha = alpha * (k < 7 ? .9 : .35);
      ctx.fillStyle = k < 7 ? C.lime : C.steel;
      ctx.fillText(s, x0 + c * 42, y);
    }
  }
  ctx.restore();
}
function hud(t, label, idx) {
  sticker(label, 80, 92, C.void, C.lime, 20);
  txt(`[${String(idx).padStart(2, "0")}/04]`, W - 80, 124, { size: 20, color: C.dim, ls: 3, align: "right" });
}

// ---------- 2. сеть ----------
function net(t) {
  const l = t - scStart("net"), len = 6 * SPB;
  bg(C.void);
  digitRain(t, .12);
  const p = E.inOutCubic(seg(l, 0, len * .8));
  water(); routeNet(p);
  const sp = seg(l, len * .35, len * .85);
  if (sp > 0) {
    ctx.save(); ctx.fillStyle = C.marble; ctx.globalAlpha = .7;
    const n = Math.floor(T.stops.length * sp);
    for (let i = 0; i < n; i++) ctx.fillRect(T.stops[i][0] - 1.5, T.stops[i][1] - 1.5, 3, 3);
    ctx.restore();
  }
  const cnt = (v, a, z) => Math.round(v * E.outCubic(seg(l, a, z)));
  ctx.fillStyle = "rgba(18,19,23,.86)"; ctx.fillRect(70, 150, 470, 290);
  [["ОСТАНОВОК", cnt(S.stops, 0, len * .85), C.marble], ["МАРШРУТОВ", cnt(S.routes, 0, len * .6), C.lime],
   ["СЕТЬ, КМ", cnt(S.net_km, 0, len * .8), C.marble]].forEach(([k, v, col], i) => {
    txt(k, 100, 204 + i * 84, { size: 18, color: C.dim, ls: 3 });
    txt(String(v), 100, 250 + i * 84, { f: "Tektur", w: 800, size: 46, color: col });
  });
  const leg = [["АВТОБУС", S.bus, C.lime], ["ТРАМВАЙ", S.tram, C.terra], ["ТРОЛЛЕЙБУС", S.trolleybus, C.marble]];
  leg.forEach(([k, v, col], i) => {
    const a = seg(l, len * (.5 + i * .08), len * (.6 + i * .08));
    ctx.save(); ctx.globalAlpha = a; ctx.fillStyle = col; ctx.fillRect(W - 470, 170 + i * 44, 16, 16); ctx.restore();
    txt(`${k} ${v}`, W - 440, 185 + i * 44, { size: 20, color: C.marble, ls: 2, alpha: a });
  });
  hud(t, "СЕТЬ [ПРОКЛАДКА]", 1);
}

// ---------- 3. пересадки и связи ----------
function hubs(t) {
  const l = t - scStart("hubs");
  bg(C.void);
  water(); routeNet(1, .28);
  const shown = Math.floor(clamp(l / (SPB * .5) + 1, 0, 10));
  // связи: дуги между узлами с общими маршрутами
  ctx.save(); ctx.lineCap = "round";
  T.edges.forEach(([i, j], k) => {
    if (i >= shown || j >= shown) return;
    const a = T.hubs[i], c = T.hubs[j], s = T.shared[i][j];
    const mx = (a.x + c.x) / 2, my = (a.y + c.y) / 2 - Math.hypot(c.x - a.x, c.y - a.y) * .35;
    ctx.strokeStyle = s >= 10 ? C.lime : C.marble; ctx.globalAlpha = .35 + .5 * clamp(s / 20);
    ctx.lineWidth = 1 + s * .22;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.quadraticCurveTo(mx, my, c.x, c.y); ctx.stroke();
  });
  ctx.restore();
  T.hubs.forEach((h, i) => {
    if (i >= shown) return;
    const pp = beatPulse(t) * (i === shown - 1 ? 1 : 0);
    ctx.save(); ctx.fillStyle = i === 0 ? C.lime : C.marble;
    ctx.beginPath(); ctx.arc(h.x, h.y, 7 + pp * 10, 0, 7); ctx.fill(); ctx.restore();
    txt(HUB_NUM(i), h.x + 12, h.y - 10, { size: 15, color: C.lime, ls: 1 });
  });
  ctx.fillStyle = "rgba(18,19,23,.9)"; ctx.fillRect(W - 640, 150, 560, 520);
  txt("ПЕРЕСАДОЧНЫЕ УЗЛЫ · МАРШРУТОВ", W - 610, 196, { size: 16, color: C.dim, ls: 2 });
  T.hubs.forEach((h, i) => {
    if (i >= shown) return;
    const y = 240 + i * 42;
    txt(HUB_NUM(i), W - 610, y, { size: 20, color: C.lime });
    txt(scramble(short(h.name), seg(l, SPB * (i * .5 - .5), SPB * (i * .5 + .3)), i + 3).slice(0, 26), W - 560, y, { size: 20, color: C.marble });
    txt(String(h.n), W - 110, y, { size: 20, color: i === 0 ? C.lime : C.marble, align: "right" });
  });
  hud(t, "СВЯЗИ [НАЙДЕНЫ]", 2);
}

// ---------- 4. матрица ----------
function matrix(t) {
  const l = t - scStart("matrix");
  bg(C.black);
  digitRain(t, .1);
  const n = T.hubs.length, cell = 66, x0 = 250, y0 = 230;
  const rows = clamp(l / (SPB * .42), 0, n);
  let mx = 0, mi = 0, mj = 1;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) if (i !== j && T.shared[i][j] > mx) { mx = T.shared[i][j]; mi = i; mj = j; }
  for (let i = 0; i < n; i++) {
    txt(HUB_NUM(i), x0 - 18, y0 + i * cell + 42, { size: 18, color: C.dim, align: "right" });
    txt(HUB_NUM(i), x0 + i * cell + cell / 2, y0 - 18, { size: 18, color: C.dim, align: "center" });
    for (let j = 0; j < n; j++) {
      const p = clamp(rows - i - j * .06);
      if (p <= 0) continue;
      const v = T.shared[i][j], x = x0 + j * cell, y = y0 + i * cell;
      ctx.save();
      ctx.globalAlpha = (i === j ? .9 : .1 + .8 * v / mx) * p;
      ctx.fillStyle = i === j ? C.terra : C.lime; ctx.fillRect(x + 2, y + 2, cell - 4, cell - 4);
      ctx.restore();
      const s = p < 1 ? String(Math.floor(hash(i * 13 + j + Math.floor(t * 20)) * 40)) : String(v);
      txt(s, x + cell / 2, y + 42, { size: 22, color: v / mx > .5 || i === j ? C.void : C.marble, align: "center", alpha: p });
    }
  }
  const hp = seg(l, n * SPB * .42, n * SPB * .5);
  if (hp > 0) {
    ctx.save(); ctx.strokeStyle = C.marble; ctx.lineWidth = 3; ctx.globalAlpha = hp;
    ctx.strokeRect(x0 + mj * cell, y0 + mi * cell, cell, cell); ctx.restore();
  }
  // справа: расстояния между узлами
  const rx = 1060;
  txt("ОБЩИЕ МАРШРУТЫ МЕЖДУ УЗЛАМИ", rx, 262, { size: 18, color: C.dim, ls: 3 });
  txt(`МАКС ${HUB_NUM(mi)} × ${HUB_NUM(mj)} = ${mx}`, rx, 320, { f: "Tektur", w: 800, size: 54, color: C.lime, alpha: hp });
  txt(scramble(`${short(T.hubs[mi].name)}`, hp, 5).slice(0, 30), rx, 372, { size: 22, color: C.marble });
  txt(scramble(`${short(T.hubs[mj].name)}`, hp, 6).slice(0, 30), rx, 406, { size: 22, color: C.marble });
  txt("РАССТОЯНИЯ, КМ", rx, 500, { size: 18, color: C.dim, ls: 3 });
  for (let i = 0; i < 5; i++) {
    const row = T.dist[i].slice(0, 8).map(v => v.toFixed(1).padStart(5)).join(" ");
    txt(scramble(row, seg(l, i * SPB * .8, i * SPB * .8 + SPB * 2), 40 + i), rx, 550 + i * 38, { size: 22, color: i === 0 ? C.marble : C.dim });
  }
  hud(t, "МАТРИЦА [СОБРАНА]", 3);
}

// ---------- 5. расчёт ----------
const FORM = [["C = N × q", "провозная способность = машин в час × вместимость", 0],
              ["6 × 80 = 480 пасс/ч", "пример: 6 автобусов в час по 80 мест", 1.3],
              ["Tij = k · Pi · Pj / dij²", "гравитационная модель поездок между районами", 2.6],
              ["Δ = C − D", "D — спрос: запрос в министерство [ОТПРАВЛЕН]", 3.9]];
function calc(t) {
  const l = t - scStart("calc"), c0 = scStart("calc");
  bg(C.void);
  digitRain(t, .08, 0, 900);
  FORM.forEach(([f, note, at], i) => {
    const p = seg(t, c0 + at * SPB, c0 + (at + .8) * SPB);
    if (p <= 0) return;
    const y = 300 + i * 150;
    txt(scramble(f, p, 70 + i), 120, y, { f: "Tektur", w: 800, size: 58, color: i === 3 ? C.lime : C.marble });
    txt(typed(note, seg(t, c0 + (at + .3) * SPB, c0 + (at + 1.3) * SPB)), 124, y + 44, { size: 20, color: C.dim, ls: 1 });
  });
  // справа: кратчайший путь между узлами (Дейкстра)
  const tr = T.trip, px = 1060, py = 220, pw = 760, ph = 640;
  const xs = T.hubs.map(h => h.x), ys = T.hubs.map(h => h.y);
  const minx = Math.min(...xs), maxx = Math.max(...xs), miny = Math.min(...ys), maxy = Math.max(...ys);
  const k = Math.min(pw / (maxx - minx), ph / (maxy - miny));
  const pos = T.hubs.map(h => [px + (h.x - minx) * k, py + (h.y - miny) * k]);
  ctx.fillStyle = "rgba(26,27,32,.85)"; ctx.fillRect(px - 40, py - 70, pw + 80, ph + 120);
  txt("КРАТЧАЙШИЙ ПУТЬ · ДЕЙКСТРА", px - 10, py - 30, { size: 18, color: C.dim, ls: 3 });
  ctx.save(); ctx.strokeStyle = C.steel; ctx.lineWidth = 2;
  T.edges.forEach(([i, j]) => { ctx.beginPath(); ctx.moveTo(...pos[i]); ctx.lineTo(...pos[j]); ctx.stroke(); });
  ctx.restore();
  const vis = Math.floor(clamp((l - SPB * .6) / (SPB * .3), 0, tr.order.length));
  const done = vis >= tr.order.length;
  pos.forEach(([x, y], i) => {
    const seen = tr.order.indexOf(i) > -1 && tr.order.indexOf(i) < vis;
    ctx.fillStyle = seen ? C.marble : C.steel; ctx.beginPath(); ctx.arc(x, y, seen ? 10 : 7, 0, 7); ctx.fill();
    txt(HUB_NUM(i), x + 14, y - 12, { size: 15, color: seen ? C.marble : C.dim });
  });
  if (done) {
    const pp = seg(l, SPB * (.6 + tr.order.length * .3), SPB * (1.8 + tr.order.length * .3));
    ctx.save(); ctx.strokeStyle = C.lime; ctx.lineWidth = 6; ctx.lineCap = "round";
    ctx.beginPath();
    tr.path.forEach((i, n) => (n ? ctx.lineTo(...pos[i]) : ctx.moveTo(...pos[i])));
    ctx.setLineDash([2000]); ctx.lineDashOffset = 2000 * (1 - pp); ctx.stroke(); ctx.restore();
    txt(`${HUB_NUM(tr.a)} → ${HUB_NUM(tr.b)} = ${tr.km} КМ`, px - 10, py + ph + 36, { f: "Tektur", w: 800, size: 34, color: C.lime, alpha: pp });
  }
  hud(t, "РАСЧЁТ [ИДЁТ]", 4);
}

// ---------- слой интерфейса в духе игры ----------
const TABS = ["СЕТЬ", "УЗЛЫ", "МАТРИЦА", "РАСЧЁТ"];
const MARKS = [[1180, 250, "plus"], [640, 180, "plus"], [1500, 840, "cross"], [1530, 870, "cross"], [1560, 840, "cross"],
               [300, 300, "diamond"], [1700, 330, "target"], [880, 940, "plus"], [1260, 700, "diamond"]];
function uiLayer(t, name) {
  const beat = Math.max(0, Math.floor((t - OFF) / SPB));
  const data = ["net", "hubs", "matrix", "calc"].includes(name);
  // метки по кадру: мигают на долях
  MARKS.forEach(([x, y, k], i) => {
    if (hash(i * 7 + beat) < .35) return;
    const col = (i + beat) % 4 === 0 ? C.lime : C.dim;
    if (k === "plus") plus(x, y, 9, col); else if (k === "cross") cross(x, y, 7, C.lime, 2.5);
    else if (k === "diamond") diamond(x, y, 10, col); else target(x, y, 11, C.lime);
  });
  // пиксельный таймер: секунды и кадры, как часы матча
  const ss = String(Math.floor(t)).padStart(2, "0"), ff = String(Math.floor((t % 1) * FPS)).padStart(2, "0");
  const greek = ["origin", "run", "message", "now"].includes(name);   // там таймер уходит в нижнюю чёрную полосу
  const ty = data ? H - 110 : greek ? H - 96 : H - 200;
  const tw = pixDigits(`${ss} ${ff}`, 80, ty, 7, C.marble, .9);
  txt(`C// ${String(beat).padStart(3, "0")}`, 80 + tw + 18, ty + 30, { size: 14, color: C.lime, ls: 2 });
  ruler(W - 46, 220, 640, true, C.dim, 16);
  if (data) {
    tabBar(TABS, ["net", "hubs", "matrix", "calc"].indexOf(name));
    txt("ΔΡΟΜΟΣ", W - 80, H - 60, { size: 20, color: C.terra, ls: 10, align: "right" });
    brackets(60, 150, W - 120, H - 280, 26, C.steel);
  }
  if (name === "boot") {
    edgeMass(t, "right", 120, H - 60, 330, 11, seg(t, .5, b(4)));
    txt("[ЗАПУСК]", W / 2 + 120, 330, { size: 18, color: C.marble, ls: 2, alpha: seg(t, .4, .7) });
  }
  if (["origin", "run", "message", "now"].includes(name)) {
    brackets(90, 170, W - 180, H - 340, 30, C.marble, 2);
    ruler(260, H - 150, 1400, false, C.dim, 20);
  }
  if (name === "slam") edgeMass(t, "bottom", 0, W, 120, 41 + beat, 1, C.void, false);
  if (name === "logoScene") {
    edgeMass(t, "right", 60, H - 60, 210, 57, seg(t, scStart("logoScene"), scStart("logoScene") + 1.2));
    edgeMass(t, "left", 380, H - 60, 150, 63, seg(t, scStart("logoScene") + .4, scStart("logoScene") + 1.6));
    sticker("[СТАРТ]", 300, H - 180, C.terra, C.lime, 34);
  }
  if (name === "endCard") {
    edgeMass(t, "right", 220, H - 200, 150, 71, seg(t, scStart("endCard"), scStart("endCard") + 1), C.void);
    pixDigits("42 195", W - 560, 170, 9, C.void, .9);
  }
}
const WIPES = NEW_CUTS.concat([scStart("slam"), scStart("logoScene")]);

// ---------- кадр ----------
const SCENES = { boot, origin, run, message, now, net, hubs, matrix, calc, slam, logoScene, endCard };
function renderFrame(t) {
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
  const [sx, sy] = shake(t, HITS30, 24);
  ctx.save(); ctx.translate(sx, sy);
  const sc = PLAN.find((p, i) => t < b((PLAN[i + 1] || [0, 1e9])[1]));
  SCENES[sc[0]](sc.length === 5 ? toOrig(t, sc) : t);
  ctx.restore();
  letterbox(132 * E.outExpo(seg(t, b(4), b(4) + .3)) * (1 - seg(t, b(16) - .1, b(16))));
  uiLayer(t, sc[0]);
  for (const w of WIPES) pixelWipe(seg(t, w - .16, w + .16), Math.round(w * 10));
  let g = 0;
  for (const c of CUTS30) g = Math.max(g, pulse(t, c, .17));
  glitch(g, Math.floor(t * FPS) * 13 + 5);
  let split = 0;
  for (const h of HITS30) split = Math.max(split, 16 * pulse(t, h, .24));
  rgbSplit(split + 2 * beatPulse(t, .12));
  for (const f of FLASH30) flash("#ffffff", .45 * pulse(t, f, .09));
  crt(t);
  if (t < .45) crtOn(t / .45);
  if (t >= DUR - .7) crtOff(seg(t, DUR - .7, DUR - .1));
}

prep();          // сеть готовим сразу: кадр 0 рисует teaser.js после загрузки шрифтов и картинок
