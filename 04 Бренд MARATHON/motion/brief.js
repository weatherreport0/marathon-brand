// РОЛИК «СВОДКА», 40 c, четыре голоса. Диспетчер ведёт эфир, районы докладывают о перекосах.
// Сцены привязаны к репликам озвучки (brief_timeline.js), цифры и карта — из расчёта модели (data_brief.js ← 08 Модель).
"use strict";
GLYPHS = "ΛΔΣΩΞΨΦΘЖЩШЮЯФДЛБГЦЧЭ#%&*+=<>/0123456789";

const DB = window.DATA_BRIEF;
const DUR = 40;
const TL = {};
for (const L of window.TIMELINE) TL[L.id] = L;

// ---------- время слов ----------
// Каждое предложение реплики озвучено отдельно, его начало и конец известны точно (parts);
// внутри предложения время делим по слогам, на запятой пауза.
const VOW = /[аеёиоуыэюяАЕЁИОУЫЭЮЯ]/g;
function wordTimes(L) {
  const out = [];
  for (const P of L.parts) {
    const ws = P.text.split(/\s+/);
    const wt = ws.map(w => Math.max(1, (w.match(VOW) || []).length) + (/[,]$/.test(w) ? .9 : 0));
    const total = wt.reduce((x, y) => x + y, 0), a = P.start + .03, b = P.end - .1;
    let acc = 0;
    ws.forEach((w, k) => { const s = a + (b - a) * acc / total; acc += wt[k]; out.push({ w, s, e: a + (b - a) * acc / total }); });
  }
  return out;
}
const WT = {};
for (const id in TL) WT[id] = wordTimes(TL[id]);
const ws = (id, i) => WT[id][i].s, we = (id, i) => WT[id][i].e;

// субтитры: [реплика, текст, номер первого слова]; на экране цифры, в голосе — слова
const SUBS = [
  ["open", "Марафон, утренняя сводка.", 0], ["open", "Нижний Новгород, 08:00.", 3], ["open", "Докладывают районы.", 7],
  ["upper", "Нагорная часть.", 0], ["upper", "Автобус 18, участок до Большой Покровской.", 2], ["upper", "Загрузка 223 %.", 8],
  ["upper", "Нужен интервал 4,5 минуты вместо 10.", 13],
  ["sormovo", "Сормово.", 0], ["sormovo", "Автобус 55, перегруз в два раза.", 1], ["sormovo", "Машины идут раз в 16 минут,", 8], ["sormovo", "нужно раз в 8.", 14],
  ["electro", "Электротранспорт.", 0], ["electro", "Трамваи и троллейбусы недозагружены:", 1], ["electro", "занято меньше 7 мест из 100.", 5],
  ["total", "Итог по городу.", 0], ["total", "39 маршрутов перегружены,", 3], ["total", "32 идут пустыми.", 7],
  ["total", "Средняя загрузка меньше 15 %.", 11],
].map(([id, s, i], k, arr) => {
  const next = arr[k + 1];
  const end = next && next[0] === id ? ws(id, next[2]) - .04 : TL[id].end + .15;
  return { s, a: ws(id, i) - .05, b: end };
});

// границы сцен
const B1 = TL.upper.start - .2, B2 = TL.sormovo.start - .2, B3 = TL.electro.start - .2, B4 = TL.total.start - .2, B5 = TL.total.end + .5;
const CUTS = [B1, B2, B3, B4];

// ---------- геометрия карты ----------
const [SX, SY] = DB.strelka;
function poly(path, pts) { path.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) path.lineTo(pts[i][0], pts[i][1]); }
function lengths(p) { const c = [0]; for (let i = 1; i < p.length; i++) c.push(c[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1])); return c; }
const WATER = new Path2D(); for (const r of DB.water) { poly(WATER, r); WATER.closePath(); }
const RIVERS = new Path2D(); for (const r of DB.rivers) poly(RIVERS, r);
const ROADS = { minor: new Path2D(), major: new Path2D() };
for (const r of DB.roads) poly(ROADS[r.k] || ROADS.minor, r.p);
const ROUTES = DB.routes.map(r => {
  const cum = lengths(r.p), full = new Path2D(); poly(full, r.p);
  return { ...r, cum, len: cum[cum.length - 1], full };
});
const MAXD = Math.max(...ROUTES.map(r => r.d));
function along(R, s) {                    // точка на линии на расстоянии s от начала
  const c = R.cum; let i = 1;
  while (i < c.length - 1 && c[i] < s) i++;
  const f = clamp((s - c[i - 1]) / (c[i] - c[i - 1] || 1));
  return [lerp(R.p[i - 1][0], R.p[i][0], f), lerp(R.p[i - 1][1], R.p[i][1], f)];
}
const REP = {};
for (const key in DB.reports) {
  const r = DB.reports[key], p = r.seg, cum = lengths(p);
  const xs = p.map(q => q[0]), ys = p.map(q => q[1]);
  const line = new Path2D(); poly(line, r.line);
  REP[key] = { ...r, p, cum, len: cum[cum.length - 1], path: line, box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
}
const ELECTRO_C = (() => {                // центр трамвайно-троллейбусной сети — для метки на карте
  let x = 0, y = 0, n = 0;
  for (const R of ROUTES) if (R.m !== "b") for (const q of R.p) { x += q[0]; y += q[1]; n++; }
  return [x / n, y / n];
})();

// ---------- камера ----------
const CAM_WIDE = { z: 1, px: 960, py: 540, sx: 960, sy: 540 };
function camFor(R) {
  const w = R.box[2] - R.box[0], h = R.box[3] - R.box[1];
  return { z: Math.min(2.6, 540 / Math.max(w, h)), px: (R.box[0] + R.box[2]) / 2, py: (R.box[1] + R.box[3]) / 2, sx: 1340, sy: 570 };
}
const CAMS = [{ at: 0, c: CAM_WIDE }, { at: B1, c: camFor(REP.upper) }, { at: B2, c: camFor(REP.sormovo) }, { at: B3, c: CAM_WIDE }, { at: B4, c: CAM_WIDE }, { at: B5, c: CAM_WIDE }];
function camAt(t) {
  let i = 0;
  while (i < CAMS.length - 2 && t >= CAMS[i + 1].at - .05) i++;
  const push = (c, k) => ({ ...c, z: c.z * (1 + .06 * k) });
  const cur = push(CAMS[i].c, E.inOutCubic(seg(t, CAMS[i].at, CAMS[i + 1].at)));
  if (!i) return cur;
  const prev = push(CAMS[i - 1].c, 1), k = E.inOutExpo(seg(t, CAMS[i].at - .05, CAMS[i].at + 1.0));
  return { z: Math.exp(lerp(Math.log(prev.z), Math.log(cur.z), k)), px: lerp(prev.px, cur.px, k), py: lerp(prev.py, cur.py, k), sx: lerp(prev.sx, cur.sx, k), sy: lerp(prev.sy, cur.sy, k) };
}
const toScreen = (c, x, y) => [c.sx + (x - c.px) * c.z, c.sy + (y - c.py) * c.z];

// ---------- рисование карты ----------
// o: base, grow (рост от Стрелки), routeAlpha, vehicles, electro 0..1 (остаётся электротранспорт),
//    recolor 0..1 (перекрас по итогам), rep + focus + at (перегруженный участок доклада), strelka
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

  const dimmed = 1 - .72 * (o.focus || 0), el = o.electro || 0;
  // обычно: автобусы, поверх троллейбусы и трамваи; в итоге: обычные, пустые, поверх — перегруженные
  const byStatus = o.recolor > 0;
  for (const pass of byStatus ? ["k", "e", "x"] : ["b", "y", "t"]) for (const R of ROUTES) {
    const kind = R.m === "b" ? "b" : R.id.startsWith("trol") ? "y" : "t";
    if ((byStatus ? R.st : kind) !== pass) continue;
    const start = (R.d / MAXD) * .55, q = E.outCubic(seg(o.grow, start, start + .45));
    if (q <= 0) continue;
    let col = kind === "t" ? C.lime : kind === "b" ? "#6A6B73" : C.marble, a = kind === "b" ? .55 : .8, w = kind === "b" ? 1.5 : 2.2;
    if (el > 0) {                        // доклад электротранспорта: автобусы гаснут, рельсы и провода горят
      if (kind === "b") { a = lerp(a, .22, el); col = "#4A4B52"; }
      else { a = lerp(a, 1, el); w = lerp(w, 3.4, el); }
    }
    if (o.recolor > 0) {                 // итог: перегруженные — терракота, пустые гаснут
      const r = clamp(o.recolor - (R.d / MAXD) * .4) / .6;
      if (r > 0) {
        if (R.st === "x") { col = C.terra; a = lerp(a, .95, r); w = lerp(w, 2.2, r); }
        else if (R.st === "e") { col = "#4A4B52"; a = lerp(a, .9, r); w = lerp(w, 1.5, r); }
        else { col = "#8E8F94"; a = lerp(a, .5, r); w = lerp(w, 1.4, r); }
      }
    }
    ctx.globalAlpha = a * o.routeAlpha * dimmed;
    ctx.strokeStyle = col; ctx.lineWidth = w * lw;
    if (q >= 1) ctx.stroke(R.full);
    else { const p = new Path2D(); partial(p, { p: R.p, cum: R.cum }, q * R.len); ctx.stroke(p); }
  }
  ctx.globalAlpha = 1;

  // машины модели: квадраты бегут по маршрутам
  if (o.vehicles > 0) {
    ROUTES.forEach((R, i) => {
      if (el > .5 ? R.m === "b" : i % 2) return;
      for (let k = 0; k < 2; k++) {
        const ph = hash(i * 13 + k * 7), sp = 55 + 40 * hash(i * 3 + k);
        const [x, y] = along(R, ((t * sp + ph * R.len) % R.len));
        const s = (el > .5 ? 3.4 : 2.6) * lw;
        ctx.fillStyle = el > .5 ? C.marble : C.lime;
        ctx.globalAlpha = .9 * o.vehicles * dimmed;
        ctx.fillRect(x - s, y - s, s * 2, s * 2);
      }
    });
    ctx.globalAlpha = 1;
  }

  // доклад: вся линия маршрута и перегруженный участок
  if (o.focus > 0 && o.rep) {
    const R = o.rep, f = o.focus;
    ctx.globalAlpha = f; ctx.strokeStyle = C.marble; ctx.lineWidth = 2.6 * lw; ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.setLineDash([10 * lw, 8 * lw]); ctx.stroke(R.path); ctx.setLineDash([]);
    const grow = E.outCubic(seg(t, o.at + .7, o.at + 1.8));
    if (grow > 0) {
      const p = new Path2D(); partial(p, { p: R.p, cum: R.cum }, grow * R.len);
      const glow = .6 + .4 * Math.sin(t * 9);
      ctx.save(); ctx.shadowColor = C.terra; ctx.shadowBlur = 28 * glow;
      ctx.strokeStyle = C.terra; ctx.lineWidth = 9 * lw; ctx.stroke(p); ctx.restore();
      ctx.strokeStyle = "#F08A55"; ctx.lineWidth = 2.5 * lw; ctx.stroke(p);
      ctx.fillStyle = C.marble;                       // автобусы ползут плотной колонной
      for (let k = 0; k < 14; k++) {
        const s = ((k / 14) * R.len + t * 9) % R.len;
        if (s > grow * R.len) continue;
        const [x, y] = along(R, s), q = 3.4 * lw;
        ctx.fillRect(x - q, y - q, q * 2, q * 2);
      }
    }
    ctx.globalAlpha = 1;
  }
  if (o.strelka > 0) {
    const q = (1 + .25 * Math.sin(t * 10)) * 8 * lw;
    ctx.globalAlpha = o.strelka; ctx.fillStyle = C.terra; ctx.fillRect(SX - q, SY - q, q * 2, q * 2); ctx.globalAlpha = 1;
  }
  ctx.restore();
}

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
const ru = n => String(n).replace(".", ",");
const [dotsC, dotsX] = makeCanvas(18, 18);
dotsX.fillStyle = "rgba(18,19,23,0.16)"; dotsX.beginPath(); dotsX.arc(9, 9, 2.2, 0, 7); dotsX.fill();
function dots(alpha = 1) { ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = ctx.createPattern(dotsC, "repeat"); ctx.fillRect(0, 0, W, H); ctx.restore(); }
const blink = (t, rate = 4) => Math.floor(t * rate) % 2 === 0;

// ---------- плашка докладчика: позывной, статус связи, индикатор голоса ----------
const CALL = { disp: "ДИСПЕТЧЕР", upper: "ПОСТ · НАГОРНАЯ ЧАСТЬ", sormovo: "ПОСТ · СОРМОВО", electro: "ПОСТ · ЭЛЕКТРОТРАНСПОРТ" };
function speakerPlate(t) {
  const L = window.TIMELINE.find(q => t >= q.start - .25 && t <= q.end + .2);
  const x = 112, y = 92;
  if (!L) {
    if (t > .6) { const w = sticker("ЭФИР", x, y, C.steel, C.marble, 20); txt(blink(t, 3) ? "[ПРИЁМ]" : "[     ]", x + w + 16, y + 27, { size: 20, color: C.dim, ls: 2 }); }
    return;
  }
  const a = seg(t, L.start - .25, L.start - .1);
  const w1 = sticker(CALL[L.who], x, y, C.lime, C.void, 20, a);
  const w2 = sticker("[НА СВЯЗИ]", x + w1 + 6, y, C.void, C.lime, 20, a);
  const env = DB.env[L.id] || [], lvl = env[clamp(Math.floor((t - L.start) * FPS), 0, env.length - 1)] || 0;
  const bx = x + w1 + w2 + 22, f = Math.floor(t * 15);
  ctx.save(); ctx.globalAlpha = a;
  for (let i = 0; i < 18; i++) {
    const h = 4 + Math.round(36 * lvl * (.35 + .65 * hash(i * 7.3 + f * 1.7)) / 4) * 4;
    ctx.fillStyle = h > 28 ? C.marble : C.lime;
    ctx.fillRect(bx + i * 10, y + 20 - h / 2, 6, h);
  }
  ctx.restore();
}

// ---------- сцена 1: выход в эфир ----------
const POSTS = [["upper", "НАГОРНАЯ ЧАСТЬ"], ["sormovo", "СОРМОВО"], ["electro", "ЭЛЕКТРОТРАНСПОРТ"]];
function sceneOpen(t, cam) {
  riseText("Утренняя", 104, 360, 150, E.outExpo(seg(t, ws("open", 1) - .15, ws("open", 1) + .5)));
  riseText("сводка", 104, 510, 150, E.outExpo(seg(t, ws("open", 2) - .15, ws("open", 2) + .5)));
  txt(scramble("НИЖНИЙ НОВГОРОД · 56.3269° С.Ш.  44.0059° В.Д.", seg(t, ws("open", 3) - .1, we("open", 4)), 3), 112, 592, { size: 22, color: C.dim, ls: 3 });
  const ca = seg(t, ws("open", 5) - .1, ws("open", 5) + .1);
  txt("ВРЕМЯ СВОДКИ", 112, 690, { size: 20, color: C.dim, ls: 4, alpha: ca });
  pixDigits("08:00", 112, 712, 17, C.lime, ca * (t < ws("open", 5) + .5 ? (blink(t, 10) ? 1 : .35) : 1));
  // посты выходят на связь
  POSTS.forEach(([key, name], i) => {
    const at = ws("open", 7) + i * .28, a = seg(t, at, at + .12);
    if (a <= 0) return;
    const y = 690 + i * 52, on = t > at + .35;
    txt(name, 560, y + 28, { size: 22, color: C.marble, ls: 2, alpha: a });
    txt(on ? "[НА ЛИНИИ]" : "[ВЫЗОВ]", 880, y + 28, { size: 22, color: on ? C.lime : C.dim, ls: 2, alpha: a * (on || blink(t, 12) ? 1 : .3) });
    const [mx, my] = key === "electro" ? toScreen(cam, ELECTRO_C[0], ELECTRO_C[1]) : toScreen(cam, (REP[key].box[0] + REP[key].box[2]) / 2, (REP[key].box[1] + REP[key].box[3]) / 2);
    reg(mx, my, "", on ? C.lime : C.marble, key === "upper", a, 18);
    const wS = textWidth(name, { size: 18, ls: 1.44 }) + 25.2;          // подпись плашкой: поверх линий сети её иначе не прочитать
    sticker(name, key === "upper" ? mx - 62 - wS : mx + 62, my - 18, on ? C.lime : C.marble, C.void, 18, a);
  });
  ruler(112, 872, 680, false, C.steel, 17, null);
}

// ---------- сцены 2–3: доклад о перегрузе ----------
// cfg: id реплики, слова: num [начало, конец счёта], ivl — первое слово фразы про интервал, need — последнее слово
function sceneReport(t, cam, cfg) {
  const R = REP[cfg.id], l = t - cfg.at;
  const load = R.peakLoad * 100;
  const n = E.inOutCubic(seg(t, ws(cfg.id, cfg.num[0]) - .15, we(cfg.id, cfg.num[1])));
  const v = load * n, over = v > 100;
  const w0 = sticker(`АВТОБУС ${R.ref}`, 112, 190, C.marble, C.void, 24, seg(l, .15, .35));
  txt("ЧАС ПИК", 112 + w0 + 28, 208, { size: 16, color: C.dim, ls: 3, alpha: seg(l, .25, .45) });
  txt(String(R.peakHour).padStart(2, "0") + ":00", 112 + w0 + 28, 234, { size: 22, color: C.lime, ls: 2, alpha: seg(l, .25, .45) });
  txt("ЗАГРУЗКА САЛОНА", 112, 320, { size: 22, color: C.dim, ls: 4, alpha: seg(l, .3, .5) });
  txt(Math.round(v) + "%", 100, 500, { f: "Tektur", w: 800, size: 190, color: over ? C.terra : C.marble, alpha: seg(l, .3, .5) });
  // шкала: рамка = вместимость, всё, что за ней, не помещается
  const bx = 112, by = 548, unit = 3.0, cap = 100 * unit;
  ctx.save(); ctx.globalAlpha = seg(l, .4, .6);
  ctx.fillStyle = C.lime; ctx.fillRect(bx, by, Math.min(v, 100) * unit, 34);
  if (over) {
    ctx.fillStyle = C.terra; ctx.fillRect(bx + cap, by, (v - 100) * unit, 34);
    ctx.fillStyle = "rgba(18,19,23,.35)";
    for (let s = bx + cap; s < bx + v * unit; s += 14) ctx.fillRect(s, by, 5, 34);       // штриховка «не влезло»
  }
  ctx.strokeStyle = C.marble; ctx.lineWidth = 3; ctx.strokeRect(bx, by - 8, cap, 50);
  ctx.restore();
  txt(`МЕСТ ${fmt(R.capacity)} ЧЕЛ/Ч`, bx, by + 78, { size: 20, color: C.marble, ls: 2, alpha: seg(l, .5, .7) });
  if (n > .2) txt(`ЕДЕТ ${fmt(R.flow * n)} ЧЕЛ/Ч`, bx + Math.max(cap + 20, v * unit - 250), by + 78, { size: 20, color: C.terra, ls: 2 });
  if (n >= 1 && t < ws(cfg.id, cfg.ivl) && blink(t, 5)) sticker("[ПЕРЕГРУЗ]", bx + 560, 190, C.terra, C.void, 22);

  // интервал: как есть и как нужно
  const i0 = ws(cfg.id, cfg.ivl), ia = seg(t, i0 - .1, i0 + .15);
  if (ia > 0) {
    const y = 700, nowAt = ws(cfg.id, cfg.now), needAt = ws(cfg.id, cfg.need);
    txt("ИНТЕРВАЛ ДВИЖЕНИЯ", 112, y - 18, { size: 20, color: C.dim, ls: 4, alpha: ia });
    const box = (x, label, val, fill, a) => {
      if (a <= 0) return;
      const p = E.outBack(a);
      ctx.save(); ctx.globalAlpha = clamp(a * 1.5);
      ctx.translate(x + 150, y + 62); ctx.scale(.9 + .1 * p, .9 + .1 * p); ctx.translate(-(x + 150), -(y + 62));
      if (fill) { ctx.fillStyle = C.lime; ctx.fillRect(x, y, 300, 124); }
      else { ctx.strokeStyle = C.dim; ctx.lineWidth = 2; ctx.strokeRect(x + 1, y + 1, 298, 122); }
      txt(label, x + 22, y + 34, { size: 18, color: fill ? C.void : C.dim, ls: 3 });
      txt(val, x + 20, y + 102, { f: "Tektur", w: 800, size: 64, color: fill ? C.void : C.marble });
      txt("МИН", x + 30 + textWidth(val, { f: "Tektur", w: 800, size: 64 }), y + 102, { size: 22, color: fill ? C.void : C.dim, ls: 2 });
      ctx.restore();
    };
    box(112, "СЕЙЧАС", ru(R.headwayNow), false, seg(t, nowAt - .1, nowAt + .25));
    box(112 + 300 + 96, "НУЖНО", "≈" + ru(cfg.say), true, seg(t, needAt - .1, needAt + .25));
    const aa = seg(t, Math.max(nowAt, needAt) - .1, Math.max(nowAt, needAt) + .2);
    if (aa > 0) {
      ctx.save(); ctx.globalAlpha = aa; ctx.strokeStyle = C.lime; ctx.lineWidth = 4;
      const ax = 112 + 300 + 22; ctx.beginPath(); ctx.moveTo(ax, y + 62); ctx.lineTo(ax + 52, y + 62);
      ctx.moveTo(ax + 36, y + 46); ctx.lineTo(ax + 52, y + 62); ctx.lineTo(ax + 36, y + 78); ctx.stroke(); ctx.restore();
    }
  }
  txt("РАСЧЁТ МОДЕЛИ · ИНТЕРВАЛЫ — ДОПУЩЕНИЕ", 112, 876, { size: 17, color: C.dim, ls: 2, alpha: seg(l, 1.2, 1.5) });

  // подписи к участку на карте
  const [x0, y0] = toScreen(cam, R.box[0], R.box[1]), [x1, y1] = toScreen(cam, R.box[2], R.box[3]);
  const ba = seg(l, .9, 1.2);
  if (ba > 0) {
    ctx.save(); ctx.globalAlpha = ba; brackets(x0 - 40, y0 - 40, x1 - x0 + 80, y1 - y0 + 80, 34, C.lime, 3); ctx.restore();
    const s = `${R.from} → ${R.to}`.toUpperCase().replace("УЛИЦА", "УЛ.").replace("МИКРОРАЙОН", "МКР");
    const wS = textWidth(s, { size: 20, ls: 1.6 }) + 28;
    const lx = clamp(x0 - 40, 940, W - wS - 60), ly = Math.max(96, y0 - 96);
    sticker(s, lx, ly, C.void, C.marble, 20, ba);
  }
}

// ---------- сцена 4: электротранспорт ----------
function sceneElectro(t) {
  const l = t - B3;
  const tram = DB.modes.tram, trol = DB.modes.trolleybus;
  const w1 = sticker(`ТРАМВАИ · ${tram.n}`, 112, 190, C.lime, C.void, 24, seg(t, ws("electro", 1) - .1, ws("electro", 1) + .1));
  sticker(`ТРОЛЛЕЙБУСЫ · ${trol.n}`, 112 + w1 + 8, 190, C.marble, C.void, 24, seg(t, ws("electro", 3) - .1, ws("electro", 3) + .1));
  txt("СРЕДНЯЯ ЗАГРУЗКА САЛОНА", 112, 320, { size: 22, color: C.dim, ls: 4, alpha: seg(l, .3, .5) });
  const n = E.outCubic(seg(t, ws("electro", 4), we("electro", 4)));
  const a0 = seg(l, .3, .5);
  txt(ru((tram.load * 100 * n).toFixed(1)) + "%", 100, 500, { f: "Tektur", w: 800, size: 150, color: C.lime, alpha: a0 });
  txt(ru((trol.load * 100 * n).toFixed(1)) + "%", 560, 500, { f: "Tektur", w: 800, size: 150, color: C.marble, alpha: a0 });
  txt("ТРАМВАЙ", 112, 540, { size: 18, color: C.dim, ls: 3, alpha: a0 });
  txt("ТРОЛЛЕЙБУС", 572, 540, { size: 18, color: C.dim, ls: 3, alpha: a0 });
  // салон на 100 мест: занято меньше семи
  const cell = 30, gap = 8, x0 = 112, y0 = 630;
  const ga = seg(t, ws("electro", 5) - .3, ws("electro", 5));
  const filled = Math.round(6 * E.outCubic(seg(t, ws("electro", 5), we("electro", 7))));
  txt("САЛОН · 100 МЕСТ", x0, y0 - 18, { size: 18, color: C.dim, ls: 3, alpha: ga });
  for (let i = 0; i < 100; i++) {
    const c = Math.floor(i / 5), r = i % 5, a = ga * seg(t, ws("electro", 5) - .3 + c * .015, ws("electro", 5) - .1 + c * .015);
    if (a <= 0) continue;
    const x = x0 + c * (cell + gap), y = y0 + r * (cell + gap);
    ctx.save(); ctx.globalAlpha = a;
    if (i < filled) { ctx.fillStyle = C.lime; ctx.fillRect(x, y, cell, cell); }
    else if (i === 6 && filled >= 6) { ctx.strokeStyle = C.lime; ctx.lineWidth = 2; if (blink(t, 4)) ctx.strokeRect(x + 1, y + 1, cell - 2, cell - 2); }
    else { ctx.strokeStyle = C.steel; ctx.lineWidth = 2; ctx.strokeRect(x + 1, y + 1, cell - 2, cell - 2); }
    ctx.restore();
  }
  if (t > we("electro", 4) && blink(t, 5)) sticker("[НЕДОЗАГРУЗ]", 112 + 560, 190 + 56, C.lime, C.void, 22);
  txt("РАСЧЁТ МОДЕЛИ · СРЕДНЕЕ ЗА СУТКИ ПО МАРШРУТАМ", 112, 876, { size: 17, color: C.dim, ls: 2, alpha: seg(l, 1.2, 1.5) });
}

// ---------- сцена 5: итог по городу ----------
function sceneTotal(t) {
  const l = t - B4;
  txt("ИТОГ ПО ГОРОДУ", 112, 220, { size: 22, color: C.dim, ls: 4, alpha: seg(l, .1, .3) });
  txt(`${DB.counts.routes} МАРШРУТОВ В РАСЧЁТЕ`, 112, 254, { size: 20, color: C.marble, ls: 2, alpha: seg(l, .2, .4) });
  const row = (y, label, val, color, at, to) => {
    const a = seg(t, at - .1, at + .1), n = E.outCubic(seg(t, at, to));
    if (a <= 0) return;
    ctx.save(); ctx.globalAlpha = a; ctx.fillStyle = color; ctx.fillRect(112, y - 96, 10, 110); ctx.restore();
    txt(val(n), 146, y, { f: "Tektur", w: 800, size: 128, color, alpha: a });
    txt(label, 560, y - 20, { size: 22, color: C.marble, ls: 3, alpha: a });
  };
  row(430, "ПЕРЕГРУЖЕНЫ", n => String(Math.round(DB.counts.overloaded * n)), C.terra, ws("total", 3), we("total", 4));
  row(590, "ИДУТ ПУСТЫМИ", n => String(Math.round(DB.counts.empty * n)), C.dim, ws("total", 7), we("total", 8));
  row(750, "СРЕДНЯЯ ЗАГРУЗКА", n => ru((DB.kpi.avgLoad * 100 * n).toFixed(1)) + "%", C.lime, ws("total", 11), we("total", 14));
  const k1 = sticker("ПЕРЕГРУЗ", W - 520, 96, C.terra, C.void, 18, seg(l, .6, .9));
  sticker("ПУСТОЙ", W - 520 + k1 + 8, 96, "#4A4B52", C.marble, 18, seg(l, .7, 1.0));
  if (t > TL.total.end - .2 && blink(t, 6)) sticker("[КОНЕЦ СВОДКИ]", 112, 820, C.lime, C.void, 24);
}

// ---------- сцена 6: финал ----------
function sceneEnd(t) {
  const l = t - B5;
  bg(C.lime); dots(1);
  const z = 1 + .035 * E.inOutCubic(seg(l, 0, 2.6));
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
  sticker("СВОДКА [ПРИНЯТА]", 80, 70, C.void, C.lime, 22);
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
const REPORT_CFG = {
  upper: { id: "upper", at: B1, num: [9, 12], ivl: 13, need: 15, now: 20, say: 4.5 },
  sormovo: { id: "sormovo", at: B2, num: [4, 7], ivl: 8, now: 12, need: 17, say: 8 },
};
const HITS = [we("upper", 12) - .15, we("sormovo", 7) - .1];      // моменты, когда счётчик добегает до перегруза
function renderFrame(t) {
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
  const [kx, ky] = shake(t, [...CUTS, B5, ...HITS.filter(h => t >= h)], 16);
  if (t < B5) {
    ctx.save(); ctx.translate(kx, ky);
    bg(C.void);
    const cam = camAt(t);
    const rep = t >= B1 && t < B2 ? "upper" : t >= B2 && t < B3 ? "sormovo" : null;
    const at = rep ? REPORT_CFG[rep].at : 0, next = rep === "upper" ? B2 : B3;
    drawMap(t, cam, {
      base: seg(t, .1, .9), grow: seg(t, .35, 4.2), routeAlpha: t < B1 ? 1 : t < B3 ? .55 : 1,
      vehicles: seg(t, 2.5, 3.5) * (t >= B4 ? 1 - seg(t, B4, B4 + .4) : 1),
      rep: rep ? REP[rep] : null, at, focus: rep ? seg(t, at + .2, at + .9) * (1 - seg(t, next - .3, next)) : 0,
      electro: seg(t, B3 + .1, B3 + .9) * (1 - seg(t, B4, B4 + .5)),
      recolor: seg(t, B4 + .3, B4 + 1.8), strelka: t < B1 ? seg(t, .6, .9) : 0,
    });
    leftShade(1);
    tabBar(["ЭФИР", "НАГОРНАЯ ЧАСТЬ", "СОРМОВО", "ЭЛЕКТРОТРАНСПОРТ", "ИТОГ"], t < B1 ? 0 : t < B2 ? 1 : t < B3 ? 2 : t < B4 ? 3 : 4, 22, seg(t, .5, .8));
    speakerPlate(t);
    if (t < B1) sceneOpen(t, cam); else if (rep) sceneReport(t, cam, REPORT_CFG[rep]); else if (t < B4) sceneElectro(t); else sceneTotal(t);
    ctx.restore();
  } else sceneEnd(t);

  let g = 0;
  for (const c of CUTS) g = Math.max(g, pulse(t, c, .2));
  for (const h of HITS) g = Math.max(g, .7 * pulse(t, h, .18));
  glitch(g, Math.floor(t * FPS) * 13 + 5);
  let split = 0;
  for (const c of [...CUTS, B5]) split = Math.max(split, 14 * pulse(t, c, .22));
  for (const h of HITS) split = Math.max(split, 16 * pulse(t, h, .25));
  rgbSplit(split);
  for (const h of HITS) flash(C.terra, .2 * pulse(t, h, .3));
  flash("#ffffff", .45 * pulse(t, B5, .1));
  pixelWipe(seg(t, B5 - .32, B5 + .28), 31);
  crt(t, { grain: .12, scan: .45 });
  if (t < B5 - .1) subtitles(t);
  if (t < .45) crtOn(t / .45);
  if (t >= DUR - .6) crtOff(seg(t, DUR - .6, DUR - .05));
}

window.READY = false;
loadAll([]).then(() => { renderFrame(0); window.READY = true; });
