// РОЛИК «О ПРОЕКТЕ», 20 c, с голосом. Сцены привязаны к фразам озвучки (about_timeline.js),
// цифры и карта — из базового расчёта модели (data_about.js ← 08 Модель).
"use strict";
GLYPHS = "ΛΔΣΩΞΨΦΘЖЩШЮЯФДЛБГЦЧЭ#%&*+=<>/0123456789";

const DA = window.DATA_ABOUT;
const TL = {};
for (const L of window.TIMELINE) TL[L.id] = L;

// ---------- время слов: внутри фразы делим по слогам, на знаках препинания пауза ----------
const VOW = /[аеёиоуыэюяАЕЁИОУЫЭЮЯ]/g;
function wordTimes(L) {
  const ws = L.text.split(/\s+/);
  const wt = ws.map(w => Math.max(1, (w.match(VOW) || []).length) + (/[.]$/.test(w) ? 1.6 : /[,]$/.test(w) ? 0.9 : 0));
  const total = wt.reduce((a, b) => a + b, 0), a = L.start + .06, b = L.end - .12;
  let acc = 0;
  return ws.map((w, i) => { const s = a + (b - a) * acc / total; acc += wt[i]; return { w, s, e: a + (b - a) * acc / total }; });
}
const WT = {};
for (const id in TL) WT[id] = wordTimes(TL[id]);
const ws = (id, i) => WT[id][i].s, we = (id, i) => WT[id][i].e;

// субтитры: [фраза, текст, номер первого слова]; на экране цифры, в голосе — слова
const SUBS = [
  ["city", "Нижний Новгород.", 0], ["city", "246 маршрутов,", 2], ["city", "721 остановка.", 6],
  ["team", "Команда «Марафон» строит модель", 0], ["team", "всего общественного транспорта города.", 4],
  ["over", "По первому расчёту, утром", 0], ["over", "автобус 40 везёт почти втрое", 4], ["over", "больше людей, чем вмещает.", 9],
  ["empty", "А в среднем салоны заполнены", 0], ["empty", "меньше чем на четверть.", 5],
].map(([id, s, i], k, arr) => {
  const next = arr[k + 1];
  const end = next && next[0] === id ? ws(id, next[2]) - .05 : TL[id].end + .15;
  return { s, a: ws(id, i) - .05, b: end };
});

// границы сцен
const B1 = TL.team.start - .12, B2 = TL.over.start - .12, B3 = TL.empty.start - .12, B4 = TL.empty.end + .1;
const CUTS = [B1, B2, B3];

// ---------- геометрия карты ----------
const [SX, SY] = DA.strelka;
function poly(path, pts) { path.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) path.lineTo(pts[i][0], pts[i][1]); }
const WATER = new Path2D(); for (const r of DA.water) { poly(WATER, r); WATER.closePath(); }
const RIVERS = new Path2D(); for (const r of DA.rivers) poly(RIVERS, r);
const ROADS = { minor: new Path2D(), major: new Path2D() };
for (const r of DA.roads) poly(ROADS[r.k] || ROADS.minor, r.p);
const ROUTES = DA.routes.map(r => {
  const cum = [0];
  for (let i = 1; i < r.p.length; i++) cum.push(cum[i - 1] + Math.hypot(r.p[i][0] - r.p[i - 1][0], r.p[i][1] - r.p[i - 1][1]));
  const full = new Path2D(); poly(full, r.p);
  return { ...r, cum, len: cum[cum.length - 1], full };
});
const MAXD = Math.max(...ROUTES.map(r => r.d));
const STOPS = DA.stops.map(([x, y]) => ({ x, y, d: Math.hypot(x - SX, y - SY) })).sort((a, b) => a.d - b.d);
function along(R, s) {                    // точка на маршруте на расстоянии s от начала
  const c = R.cum; let i = 1;
  while (i < c.length - 1 && c[i] < s) i++;
  const f = clamp((s - c[i - 1]) / (c[i] - c[i - 1] || 1));
  return [lerp(R.p[i - 1][0], R.p[i][0], f), lerp(R.p[i - 1][1], R.p[i][1], f)];
}
const BUS = (() => {
  const cum = [0], p = DA.bus.seg;
  for (let i = 1; i < p.length; i++) cum.push(cum[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
  const xs = p.map(q => q[0]), ys = p.map(q => q[1]);
  const line = new Path2D(); poly(line, DA.bus.line);
  const seg = new Path2D(); poly(seg, p);
  return { p, cum, len: cum[cum.length - 1], line, seg, box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
})();

// ---------- камера ----------
const CAM_WIDE = { z: 1, px: 960, py: 540, sx: 960, sy: 540 };
const bcx = (BUS.box[0] + BUS.box[2]) / 2, bcy = (BUS.box[1] + BUS.box[3]) / 2;
const CAM_BUS = { z: Math.min(2.6, 620 / Math.max(BUS.box[2] - BUS.box[0], BUS.box[3] - BUS.box[1])), px: bcx, py: bcy, sx: 1330, sy: 560 };
function camAt(t) {
  const push = (c, dz) => ({ ...c, z: c.z * dz });
  if (t < B2) return push(CAM_WIDE, 1 + .07 * E.inOutCubic(seg(t, 0, B2)));
  const go = E.inOutExpo(seg(t, B2 - .05, B2 + 1.0)), back = E.inOutExpo(seg(t, B3 - .05, B3 + .9));
  const from = push(CAM_WIDE, 1.07), mid = push(CAM_BUS, 1 + .05 * seg(t, B2 + 1, B3));
  const k = t < B3 ? go : 1 - back;
  const a = t < B3 ? from : push(CAM_WIDE, 1.0), b = t < B3 ? mid : mid;
  const z = Math.exp(lerp(Math.log(a.z), Math.log(b.z), k));
  return { z, px: lerp(a.px, b.px, k), py: lerp(a.py, b.py, k), sx: lerp(a.sx, b.sx, k), sy: lerp(a.sy, b.sy, k) };
}
const toScreen = (c, x, y) => [c.sx + (x - c.px) * c.z, c.sy + (y - c.py) * c.z];

// ---------- рисование карты ----------
// o: grow 0..1 (рост от Стрелки), routeAlpha, colorBy ("mode" | "load"), recolor 0..1, vehicles 0..1, stops 0..1, focus 0..1
function drawMap(t, cam, o) {
  ctx.save();
  ctx.translate(cam.sx, cam.sy); ctx.scale(cam.z, cam.z); ctx.translate(-cam.px, -cam.py);
  const lw = 1 / cam.z;
  ctx.save(); ctx.globalAlpha *= o.base;
  ctx.fillStyle = "#1C1F26"; ctx.fill(WATER, "evenodd");
  ctx.lineCap = ctx.lineJoin = "round";
  ctx.strokeStyle = "#1F2228"; ctx.lineWidth = 1.2 * lw; ctx.stroke(ROADS.minor);
  ctx.strokeStyle = "#2A2C33"; ctx.lineWidth = 2 * lw; ctx.stroke(ROADS.major);
  ctx.strokeStyle = "#232731"; ctx.lineWidth = 2.4 * lw; ctx.stroke(RIVERS);
  ctx.restore();

  // маршруты: сначала автобусы, поверх троллейбусы и трамваи
  const dimmed = 1 - .72 * (o.focus || 0);
  for (const pass of ["b", "y", "t"]) for (const R of ROUTES) {
    if ((R.m === "t" ? "t" : R.m === "b" ? "b" : "y") !== pass) continue;
    const start = (R.d / MAXD) * .55, q = E.outCubic(seg(o.grow, start, start + .45));
    if (q <= 0) continue;
    let col = R.m === "t" ? C.lime : R.m === "b" ? "#6A6B73" : C.marble, a = R.m === "b" ? .55 : .8, w = R.m === "b" ? 1.5 : 2.2;
    if (o.recolor > 0) {                 // перекрас по загрузке: перегруженные — терракота, полупустые гаснут
      const r = clamp(o.recolor - (R.d / MAXD) * .4) / .6;
      if (r > 0) {
        // перегруз в пик больше чем вдвое — терракота; салон в среднем занят меньше чем на четверть — гаснет
        if (R.peak > 2) { col = C.terra; a = lerp(a, .95, r); w = lerp(w, 2.6, r); }
        else if (R.load < .25) { col = "#4A4B52"; a = lerp(a, .85, r); w = lerp(w, 1.5, r); }
        else { col = "#8E8F94"; a = lerp(a, .5, r); }
      }
    }
    ctx.globalAlpha = a * o.routeAlpha * dimmed;
    ctx.strokeStyle = col; ctx.lineWidth = w * lw;
    if (q >= 1) ctx.stroke(R.full);
    else { const p = new Path2D(); partial(p, { p: R.p, cum: R.cum }, q * R.len); ctx.stroke(p); }
  }
  ctx.globalAlpha = 1;

  // остановки
  if (o.stops > 0) {
    ctx.fillStyle = C.marble;
    const n = Math.floor(STOPS.length * clamp(o.stops));
    for (let i = 0; i < n; i++) {
      const s = STOPS[i], k = clamp((o.stops * STOPS.length - i) / 40);
      const r = 2.3 * lw * (k < 1 ? E.outBack(k) * 1.5 : 1);
      ctx.globalAlpha = .75 * (o.stopAlpha === undefined ? 1 : o.stopAlpha);
      ctx.fillRect(s.x - r, s.y - r, r * 2, r * 2);
    }
    ctx.globalAlpha = 1;
  }

  // машины модели: квадраты бегут по маршрутам
  if (o.vehicles > 0) {
    ctx.fillStyle = C.lime;
    ROUTES.forEach((R, i) => {
      if (i % 2) return;
      for (let k = 0; k < 2; k++) {
        const ph = hash(i * 13 + k * 7), sp = 55 + 40 * hash(i * 3 + k);
        const [x, y] = along(R, ((t * sp + ph * R.len) % R.len));
        const s = 2.6 * lw;
        ctx.globalAlpha = .9 * o.vehicles * dimmed; ctx.fillRect(x - s, y - s, s * 2, s * 2);
      }
    });
    ctx.globalAlpha = 1;
  }

  // автобус 40: вся линия и перегруженный участок
  if (o.focus > 0) {
    const f = o.focus;
    ctx.globalAlpha = f; ctx.strokeStyle = C.marble; ctx.lineWidth = 2.6 * lw; ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.setLineDash([10 * lw, 8 * lw]); ctx.stroke(BUS.line); ctx.setLineDash([]);
    const grow = E.outCubic(seg(t, B2 + .7, B2 + 1.8));
    if (grow > 0) {
      const p = new Path2D(); partial(p, { p: BUS.p, cum: BUS.cum }, grow * BUS.len);
      const glow = .6 + .4 * Math.sin(t * 9);
      ctx.save(); ctx.shadowColor = C.terra; ctx.shadowBlur = 28 * glow;
      ctx.strokeStyle = C.terra; ctx.lineWidth = 9 * lw; ctx.stroke(p); ctx.restore();
      ctx.strokeStyle = "#F08A55"; ctx.lineWidth = 2.5 * lw; ctx.stroke(p);
      // пробка: автобусы ползут плотной колонной
      ctx.fillStyle = C.marble;
      for (let k = 0; k < 14; k++) {
        const s = ((k / 14) * BUS.len + t * 9) % BUS.len;
        if (s > grow * BUS.len) continue;
        const [x, y] = along({ p: BUS.p, cum: BUS.cum }, s), q = 3.4 * lw;
        ctx.fillRect(x - q, y - q, q * 2, q * 2);
      }
    }
    ctx.globalAlpha = 1;
  }
  // Стрелка
  if (o.strelka > 0) {
    const q = (1 + .25 * Math.sin(t * 10)) * 8 * lw;
    ctx.globalAlpha = o.strelka; ctx.fillStyle = C.terra; ctx.fillRect(SX - q, SY - q, q * 2, q * 2); ctx.globalAlpha = 1;
  }
  ctx.restore();
}

// затемнение слева под текст
function leftShade(a = 1) {
  const g = ctx.createLinearGradient(0, 0, 1000, 0);
  g.addColorStop(0, `rgba(18,19,23,${.94 * a})`); g.addColorStop(.62, `rgba(18,19,23,${.72 * a})`); g.addColorStop(1, "rgba(18,19,23,0)");
  ctx.fillStyle = g; ctx.fillRect(0, 0, 1000, H);
}
function riseText(s, x, y, size, p, o = {}) {        // текст выезжает снизу из-под маски
  ctx.save(); ctx.beginPath(); ctx.rect(0, y - size * .9, W, size * 1.15); ctx.clip();
  txt(s, x, y + (1 - p) * size * 1.05, { f: "PlayfairDisplay", w: 500, size, color: C.marble, ...o });
  ctx.restore();
}
const fmt = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
const [dotsC, dotsX] = makeCanvas(18, 18);
dotsX.fillStyle = "rgba(18,19,23,0.16)"; dotsX.beginPath(); dotsX.arc(9, 9, 2.2, 0, 7); dotsX.fill();
function dots(alpha = 1) { ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = ctx.createPattern(dotsC, "repeat"); ctx.fillRect(0, 0, W, H); ctx.restore(); }
const blink = (t, rate = 4) => Math.floor(t * rate) % 2 === 0;

// ---------- сцена 1: город ----------
function sceneCity(t) {
  const n1 = E.outCubic(seg(t, ws("city", 2), we("city", 5))), n2 = E.outCubic(seg(t, ws("city", 6), we("city", 9)));
  txt("ГОРОД [НАЙДЕН]", 150, 140, { size: 20, color: C.lime, ls: 4, alpha: seg(t, .5, .7) });
  plus(122, 133, 12, C.lime);
  riseText("Нижний", 104, 340, 150, E.outExpo(seg(t, ws("city", 0) - .1, ws("city", 0) + .5)));
  riseText("Новгород", 104, 490, 150, E.outExpo(seg(t, ws("city", 1) - .1, ws("city", 1) + .5)));
  txt(scramble("56.3269° С.Ш.   44.0059° В.Д.", seg(t, 1.0, 1.9), 3), 112, 572, { size: 24, color: C.dim, ls: 3 });
  const a1 = seg(t, ws("city", 2) - .2, ws("city", 2)), a2 = seg(t, ws("city", 6) - .2, ws("city", 6));
  txt("МАРШРУТЫ", 112, 690, { size: 22, color: C.dim, ls: 4, alpha: a1 });
  txt(String(Math.round(DA.counts.routes * n1)).padStart(3, "0"), 104, 822, { w: 700, size: 128, color: C.marble, alpha: a1 });
  txt("ОСТАНОВКИ", 512, 690, { size: 22, color: C.dim, ls: 4, alpha: a2 });
  txt(String(Math.round(DA.counts.stops * n2)).padStart(3, "0"), 504, 822, { w: 700, size: 128, color: C.lime, alpha: a2 });
  ruler(112, 862, 680, false, C.steel, 17, null);
}

// ---------- сцена 2: команда и модель ----------
const PIPE = ["СПРОС", "ПУТИ", "СИМУЛЯЦИЯ", "ПЕРЕКОСЫ"];
function sceneTeam(t) {
  const l = t - B1;
  // гонец пробегает кадр
  const rp = seg(l, .15, .85);
  if (rp > 0 && rp < 1) for (let j = 5; j >= 0; j--) {
    ctx.save(); ctx.globalAlpha = j === 0 ? .95 : .4 * (1 - j / 6);
    runner(lerp(-900, W + 300, E.inOutCubic(rp)) - j * 95, 210, 640, j === 0 ? C.terra : C.steel);
    ctx.restore();
  }
  txt("КОМАНДА [В СБОРЕ]", 150, 140, { size: 20, color: C.lime, ls: 4, alpha: seg(l, .1, .3) });
  plus(122, 133, 12, C.lime);
  const sc = .8, ly = 260;
  ctx.save(); ctx.beginPath(); ctx.rect(0, ly - 10, W, 100 * sc + 20); ctx.clip();
  logo(108, ly, sc, C.marble, C.lime, (i, L) => {
    const p = E.outExpo(seg(l, .35 + i * .05, .9 + i * .05));
    const color = L.acc ? (l < 1.2 ? (hash(Math.floor(l * 24) + i * 3) > .45 ? C.lime : C.marble) : C.lime) : C.marble;
    return { dy: (1 - p) * 140, color };
  });
  ctx.restore();
  txt(scramble("PROJECT", seg(l, .9, 1.4), 9), 112, ly + 100 * sc + 74, { f: "Tektur", w: 700, size: 40, ls: 30, color: C.marble });
  // конвейер модели
  let x = 112;
  const y = 560;
  txt("МОДЕЛЬ · ВЕСЬ ГОРОД", 112, y - 34, { size: 20, color: C.dim, ls: 4, alpha: seg(l, ws("team", 3) - B1 - .2, ws("team", 3) - B1) });
  PIPE.forEach((s, i) => {
    const at = ws("team", 3) - B1 + i * .42, p = E.outBack(seg(l, at, at + .3));
    const o = { f: "Montserrat", w: 800, size: 22, ls: 1 };
    const w = textWidth(s, o) + 36, last = i === PIPE.length - 1;
    if (p > 0) {
      ctx.save(); ctx.globalAlpha = clamp(p);
      ctx.translate(x + w / 2, y + 26); ctx.scale(.85 + .15 * p, .85 + .15 * p); ctx.translate(-(x + w / 2), -(y + 26));
      if (last) { ctx.fillStyle = C.lime; ctx.fillRect(x, y, w, 52); }
      else { ctx.strokeStyle = C.dim; ctx.lineWidth = 2; ctx.strokeRect(x, y, w, 52); }
      txt(s, x + 18, y + 34, { ...o, color: last ? C.void : C.marble });
      ctx.restore();
      if (!last) {
        ctx.save(); ctx.globalAlpha = clamp(p); ctx.strokeStyle = C.lime; ctx.lineWidth = 3;
        const ax = x + w + 10; ctx.beginPath(); ctx.moveTo(ax, y + 26); ctx.lineTo(ax + 22, y + 26);
        ctx.moveTo(ax + 14, y + 18); ctx.lineTo(ax + 22, y + 26); ctx.lineTo(ax + 14, y + 34); ctx.stroke(); ctx.restore();
      }
    }
    x += w + 44;
  });
  const info = `${DA.counts.zones} ЗОН · ${DA.counts.routes} МАРШРУТОВ · ${DA.counts.stops} ОСТАНОВКА · ${fmt(DA.kpi.trips)} ПОЕЗДОК В СУТКИ`;
  txt(typed(info, seg(l, ws("team", 5) - B1, we("team", 7) - B1)), 112, 680, { size: 20, color: C.dim, ls: 2 });
  edgeMass(t, "left", 760, 1000, 70, 11, seg(l, .2, 1.4) * (1 - seg(l, 3.9, 4.4)), C.lime, true);
}

// ---------- сцена 3: перекос ----------
function sceneOver(t, cam) {
  const l = t - B2;
  const load = DA.bus.peakLoad * 100;
  const n = E.inOutCubic(seg(t, ws("over", 4), we("over", 8)));
  const v = load * n, over = v > 100;
  txt("ЧАС ПИК", 112, 150, { size: 20, color: C.dim, ls: 4, alpha: seg(l, .1, .3) });
  pixDigits(String(DA.bus.peakHour).padStart(2, "0") + ":00", 112, 172, 13, C.lime, seg(l, .1, .3));
  txt("ЗАГРУЗКА САЛОНА", 112, 330, { size: 22, color: C.dim, ls: 4, alpha: seg(l, .3, .5) });
  txt(Math.round(v) + "%", 100, 520, { f: "Tektur", w: 800, size: 200, color: over ? C.terra : C.marble, alpha: seg(l, .3, .5) });
  // шкала: рамка = вместимость, всё, что за ней, не помещается
  const bx = 112, by = 590, unit = 3.0, cap = 100 * unit;
  ctx.save(); ctx.globalAlpha = seg(l, .4, .6);
  ctx.fillStyle = C.lime; ctx.fillRect(bx, by, Math.min(v, 100) * unit, 34);
  if (over) {
    ctx.fillStyle = C.terra; ctx.fillRect(bx + cap, by, (v - 100) * unit, 34);
    ctx.fillStyle = "rgba(18,19,23,.35)";
    for (let s = bx + cap; s < bx + v * unit; s += 14) ctx.fillRect(s, by, 5, 34);       // штриховка «не влезло»
  }
  ctx.strokeStyle = C.marble; ctx.lineWidth = 3; ctx.strokeRect(bx, by - 8, cap, 50);
  ctx.restore();
  txt(`МЕСТ ${fmt(DA.bus.capacity)} ЧЕЛ/Ч`, bx, by + 82, { size: 20, color: C.marble, ls: 2, alpha: seg(l, .5, .7) });
  if (n > .2) txt(`ЕДЕТ ${fmt(DA.bus.flow * n)} ЧЕЛ/Ч`, bx + Math.max(cap + 20, v * unit - 250), by + 82, { size: 20, color: C.terra, ls: 2 });
  if (over && blink(t, 5)) sticker("[ПЕРЕГРУЗ]", bx, 700, C.terra, C.void, 22);
  txt("ПЕРВЫЙ РАСЧЁТ МОДЕЛИ · ИНТЕРВАЛЫ — ДОПУЩЕНИЕ", 112, 866, { size: 17, color: C.dim, ls: 2, alpha: seg(l, 1.2, 1.5) });
  // подписи к участку на карте
  const [x0, y0] = toScreen(cam, BUS.box[0], BUS.box[1]), [x1, y1] = toScreen(cam, BUS.box[2], BUS.box[3]);
  const ba = seg(l, .9, 1.2);
  if (ba > 0) {
    ctx.save(); ctx.globalAlpha = ba; brackets(x0 - 40, y0 - 40, x1 - x0 + 80, y1 - y0 + 80, 34, C.lime, 3); ctx.restore();
    const w1 = sticker(`АВТОБУС ${DA.bus.ref}`, x0 - 40, y0 - 110, C.lime, C.void, 24, ba);
    sticker("УЛ. ЛЕСКОВА → ОКТЯБРЬСКАЯ ПЛ.", x0 - 40 + w1 + 8, y0 - 110, C.void, C.marble, 24, ba);
  }
}

// ---------- сцена 4: пустые салоны ----------
function sceneEmpty(t) {
  const l = t - B3;
  const pct = Math.round(DA.kpi.avgLoad * 100);
  const n = E.outCubic(seg(t, ws("empty", 2), we("empty", 4)));
  txt("СРЕДНЯЯ ЗАГРУЗКА", 112, 150, { size: 22, color: C.dim, ls: 4, alpha: seg(l, .05, .25) });
  txt(Math.round(pct * n) + "%", 100, 356, { f: "Tektur", w: 800, size: 200, color: C.lime, alpha: seg(l, .05, .25) });
  // салон на 100 мест
  const cols = 20, cell = 30, gap = 8, x0 = 112, y0 = 430;
  const filled = Math.round(pct * E.outCubic(seg(t, ws("empty", 3), we("empty", 8))));
  txt("САЛОН · 100 МЕСТ", x0, y0 - 18, { size: 18, color: C.dim, ls: 3, alpha: seg(l, .2, .4) });
  for (let i = 0; i < 100; i++) {
    const c = Math.floor(i / 5), r = i % 5, a = seg(l, .2 + c * .02, .4 + c * .02);
    if (a <= 0) continue;
    const x = x0 + c * (cell + gap), y = y0 + r * (cell + gap);
    ctx.save(); ctx.globalAlpha = a;
    if (i < filled) { ctx.fillStyle = C.lime; ctx.fillRect(x, y, cell, cell); }
    else { ctx.strokeStyle = C.steel; ctx.lineWidth = 2; ctx.strokeRect(x + 1, y + 1, cell - 2, cell - 2); }
    ctx.restore();
  }
  // отметка четверти
  const qa = seg(t, ws("empty", 7) - .1, ws("empty", 7) + .2);
  if (qa > 0) {
    const qx = x0 + 5 * (cell + gap) - gap / 2;
    ctx.save(); ctx.globalAlpha = qa; ctx.strokeStyle = C.terra; ctx.lineWidth = 3; ctx.setLineDash([8, 6]);
    ctx.beginPath(); ctx.moveTo(qx, y0 - 12); ctx.lineTo(qx, y0 + 5 * (cell + gap) + 4); ctx.stroke(); ctx.restore();
    txt("1/4", qx + 10, y0 + 5 * (cell + gap) + 32, { size: 22, color: C.terra, ls: 2, alpha: qa });
  }
  const s = `${ROUTES.filter(r => r.peak > 2).length} МАРШРУТ — ПЕРЕГРУЗ В ПИК БОЛЬШЕ ЧЕМ ВДВОЕ`;
  txt(typed(s, seg(l, .9, 2.2)), 112, 866, { size: 20, color: C.marble, ls: 2 });
  const k1 = sticker("ПЕРЕГРУЗ > 200%", W - 640, 110, C.terra, C.void, 18, seg(l, .6, .9));
  sticker("ЗАГРУЗКА < 25%", W - 640 + k1 + 8, 110, "#4A4B52", C.marble, 18, seg(l, .7, 1.0));
}

// ---------- сцена 5: финал ----------
function sceneEnd(t) {
  const l = t - B4;
  bg(C.lime); dots(1);
  const z = 1 + .035 * E.inOutCubic(seg(l, 0, 2.2));
  ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2);
  const sc = 1.4, ly = 300;
  ctx.save(); ctx.beginPath(); ctx.rect(0, ly - 10, W, 100 * sc + 20); ctx.clip();
  logo((W - LOGO_W * sc) / 2, ly, sc, C.void, C.terra, i => ({ dy: (1 - E.outExpo(seg(l, .02 + i * .035, .45 + i * .035))) * 160 }));
  ctx.restore();
  txt("PROJECT", W / 2 + 20, ly + 100 * sc + 100, { f: "Tektur", w: 800, size: 54, ls: 40, color: C.void, align: "center", alpha: seg(l, .3, .5) });
  ctx.restore();
  const slogan = ["ОДИН ГОРОД.", "ОДНА КОМАНДА.", "ОДИН МАРШРУТ."];
  let x = W / 2 - textWidth(slogan.join("  "), { f: "Montserrat", w: 800, size: 40, ls: 2 }) / 2;
  slogan.forEach((s, i) => {
    const p = E.outExpo(seg(l, .45 + i * .3, .8 + i * .3));
    txt(s, x, 790 + (1 - p) * 30, { f: "Montserrat", w: 800, size: 40, ls: 2, color: i === 2 ? C.terra : C.void, alpha: clamp(p * 1.5) });
    x += textWidth(s + "  ", { f: "Montserrat", w: 800, size: 40, ls: 2 });
  });
  sticker("СВЯЗЬ [ЕСТЬ]", 80, 70, C.void, C.lime, 22);
  txt("ΔΡΟΜΟΣ", W - 90, 118, { size: 30, ls: 12, color: C.terra, align: "right" });
  txt("СИРИУС.ЛЕТО · НИЖНИЙ НОВГОРОД", W / 2, H - 90, { size: 24, color: C.void, ls: 5, align: "center", alpha: seg(l, .9, 1.2) });
}

// ---------- субтитры ----------
function subtitles(t) {
  for (const S of SUBS) {
    if (t < S.a || t > S.b) continue;
    const a = seg(t, S.a, S.a + .1) * (1 - seg(t, S.b - .06, S.b));
    const o = { f: "Montserrat", w: 700, size: 38, ls: .5 };
    const w = textWidth(S.s, o), x = W / 2 - w / 2, y = H - 118;
    ctx.save(); ctx.globalAlpha = a * .88; ctx.fillStyle = C.void; ctx.fillRect(x - 26, y - 46, w + 52, 64);
    ctx.globalAlpha = a; ctx.fillStyle = C.lime; ctx.fillRect(x - 26, y - 46, 6, 64); ctx.restore();
    txt(S.s, x, y, { ...o, color: C.marble, alpha: a });
  }
}

// ---------- кадр ----------
function renderFrame(t) {
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
  const nOver = seg(t, ws("over", 8) - .05, ws("over", 8) + .05);
  const [kx, ky] = shake(t, [B2, B3, B4, t >= ws("over", 8) ? ws("over", 8) : 99], 16);
  if (t < B4) {
    ctx.save(); ctx.translate(kx, ky);
    bg(C.void);
    const cam = camAt(t);
    const recolor = seg(t, B3 + .2, B3 + 1.4);
    drawMap(t, cam, {
      base: seg(t, .1, .9), grow: seg(t, .35, ws("city", 6)), routeAlpha: t < B1 ? 1 : lerp(1, .55, seg(t, B1, B1 + .5)) * (t < B3 ? 1 : lerp(.55, 1, seg(t, B3, B3 + .6))),
      stops: seg(t, ws("city", 6), we("city", 9)), stopAlpha: 1 - .7 * seg(t, B1, B1 + .6),
      vehicles: seg(t, B1 + .3, B1 + 1) * (1 - seg(t, B3, B3 + .4)),
      focus: seg(t, B2 + .2, B2 + .9) * (1 - seg(t, B3, B3 + .5)), recolor, strelka: t < B1 ? seg(t, .6, .9) : 0,
    });
    leftShade(1);
    tabBar(["ГОРОД", "МОДЕЛЬ", "ПЕРЕКОС", "ИТОГ"], t < B1 ? 0 : t < B2 ? 1 : t < B3 ? 2 : 3, 22, seg(t, .5, .8));
    if (t < B1) sceneCity(t); else if (t < B2) sceneTeam(t); else if (t < B3) sceneOver(t, cam); else sceneEmpty(t);
    ctx.restore();
  } else sceneEnd(t);

  let g = 0;
  for (const c of CUTS) g = Math.max(g, pulse(t, c, .2));
  g = Math.max(g, .7 * pulse(t, ws("over", 8), .18));
  glitch(g, Math.floor(t * FPS) * 13 + 5);
  let split = 0;
  for (const c of [...CUTS, B4]) split = Math.max(split, 14 * pulse(t, c, .22));
  split = Math.max(split, 16 * pulse(t, ws("over", 8), .25));
  rgbSplit(split);
  flash(C.terra, .22 * nOver * (1 - nOver) * 4 * pulse(t, ws("over", 8), .3));
  flash("#ffffff", .45 * pulse(t, B4, .1));
  pixelWipe(seg(t, B4 - .32, B4 + .28), 31);
  crt(t, { grain: .12, scan: .45 });
  if (t < B4 - .1) subtitles(t);
  if (t < .45) crtOn(t / .45);
  if (t >= 19.4) crtOff(seg(t, 19.4, 19.95));
}

window.READY = false;
loadAll([]).then(() => { renderFrame(0); window.READY = true; });
