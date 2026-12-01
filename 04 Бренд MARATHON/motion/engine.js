// Движок моушн-роликов MΛRΛTHON: всё рисуется в canvas как функция времени t (секунды).
// Страница сама ничего не проигрывает: render.py вызывает renderFrame(t) и снимает кадр.
"use strict";

const W = 1920, H = 1080, FPS = 30, BEAT = 0.5;            // 120 BPM: доля = 0.5 c, такт = 2 c
const C = { void: "#121317", panel: "#1A1B20", line: "#2C2D33", steel: "#3B3C42", marble: "#ECE8DF",
            dim: "#8E8F94", lime: "#C4F01A", terra: "#D2602A", black: "#050506" };

const cv = document.getElementById("c");
const ctx = cv.getContext("2d");
ctx.imageSmoothingQuality = "high";

function makeCanvas(w = W, h = H) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const x = c.getContext("2d"); x.imageSmoothingQuality = "high";
  return [c, x];
}
const [buf, bctx] = makeCanvas();
const [tmp, tctx] = makeCanvas();

// ---------- время и плавности ----------
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const seg = (t, a, b) => clamp((t - a) / (b - a));
const lerp = (a, b, p) => a + (b - a) * p;
const E = {
  lin: x => x,
  outExpo: x => (x >= 1 ? 1 : 1 - Math.pow(2, -10 * x)),
  inExpo: x => (x <= 0 ? 0 : Math.pow(2, 10 * x - 10)),
  inOutExpo: x => x <= 0 ? 0 : x >= 1 ? 1 : x < .5 ? Math.pow(2, 20 * x - 10) / 2 : (2 - Math.pow(2, -20 * x + 10)) / 2,
  outCubic: x => 1 - Math.pow(1 - x, 3),
  inCubic: x => x * x * x,
  inOutCubic: x => (x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  outBack: x => { const c1 = 1.9, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); },
  outQuart: x => 1 - Math.pow(1 - x, 4),
};
const hash = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
function rng(seed) {
  let s = seed | 0;
  return () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
// импульс, который резко начинается в момент at и затухает за dur
const pulse = (t, at, dur) => (t >= at && t < at + dur ? 1 - (t - at) / dur : 0);

// ---------- загрузка ----------
const IMG = {};
async function loadAll(names) {
  const fonts = [["Tektur", "Tektur"], ["PlayfairDisplay", "PlayfairDisplay"], ["Montserrat", "Montserrat"],
                 ["JetBrainsMono", "JetBrainsMono"]];
  for (const [fam, file] of fonts) {
    const f = new FontFace(fam, `url(../fonts/${file}.ttf)`, { weight: "100 900" });
    await f.load(); document.fonts.add(f);
  }
  await Promise.all(names.map(async ([key, src]) => {
    const im = new Image(); im.src = "assets/" + src; await im.decode(); IMG[key] = im;
  }));
  makeGrain();
}

// ---------- текст ----------
function txt(s, x, y, o = {}) {
  ctx.save();
  ctx.font = `${o.w || 400} ${o.size || 32}px ${o.f || "JetBrainsMono"}`;
  ctx.fillStyle = o.color || C.marble;
  ctx.textAlign = o.align || "left";
  ctx.textBaseline = o.base || "alphabetic";
  ctx.letterSpacing = (o.ls || 0) + "px";
  ctx.globalAlpha *= o.alpha === undefined ? 1 : o.alpha;
  if (o.stroke) { ctx.strokeStyle = o.stroke; ctx.lineWidth = o.lw || 2; ctx.strokeText(s, x, y); }
  else ctx.fillText(s, x, y);
  ctx.restore();
}
function textWidth(s, o = {}) {
  ctx.save(); ctx.font = `${o.w || 400} ${o.size || 32}px ${o.f || "JetBrainsMono"}`; ctx.letterSpacing = (o.ls || 0) + "px";
  const w = ctx.measureText(s).width; ctx.restore(); return w;
}
let GLYPHS = "ΛΔΣΩΞΨΦΘ#%&*+=<>/0123456789ABCDEFHKMNPRSTVXZ";
// расшифровка: символы появляются слева направо, перед этим мелькают случайные знаки
function scramble(s, p, seed = 1) {
  if (p <= 0) return s.replace(/\S/g, " ");          // до старта — пусто, но ширина строки та же
  let out = "";
  const n = s.length;
  for (let i = 0; i < n; i++) {
    const ch = s[i];
    if (ch === " ") { out += " "; continue; }
    const reveal = .15 + .85 * (i + 1) / n;          // последняя буква открывается ровно при p = 1
    if (p >= reveal) out += ch;
    else if (p > reveal - .32) out += GLYPHS[Math.floor(hash(seed * 31 + i * 7 + Math.floor(p * 40)) * GLYPHS.length)];
    else out += " ";
  }
  return out;
}
const typed = (s, p) => s.slice(0, Math.floor(clamp(p) * s.length + 1e-6));
// наклейка: плашка с моноширинной надписью
function sticker(s, x, y, bg, fg, size = 22, alpha = 1) {
  const w = textWidth(s, { size, ls: size * .08 }) + size * 1.4;
  const h = size * 2;
  ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = bg; ctx.fillRect(x, y, w, h); ctx.restore();
  txt(s, x + size * .7, y + h * .5 + size * .36, { size, color: fg, ls: size * .08, alpha });
  return w;
}
// метка-прицел: перекрестие, квадратик и подпись
function reg(x, y, label, color, right = false, alpha = 1, size = 18) {
  ctx.save(); ctx.globalAlpha *= alpha; ctx.strokeStyle = color; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(x - 32, y); ctx.lineTo(x + 32, y); ctx.moveTo(x, y - 32); ctx.lineTo(x, y + 32); ctx.stroke();
  ctx.fillStyle = color; ctx.fillRect(right ? x - 52 : x + 44, y - 5, 10, 10); ctx.restore();
  txt(label, right ? x - 66 : x + 66, y + 6, { size, color, align: right ? "right" : "left", ls: 2, alpha });
}

// ---------- картинки ----------
function cover(im, zoom = 1, cx = .5, cy = .5, alpha = 1, dx = 0, dy = 0) {
  const s = Math.max(W / im.width, H / im.height) * zoom;
  const w = im.width * s, h = im.height * s;
  const x = clamp(W / 2 - w * cx, W - w, 0) + dx, y = clamp(H / 2 - h * cy, H - h, 0) + dy;
  ctx.save(); ctx.globalAlpha *= alpha; ctx.drawImage(im, x, y, w, h); ctx.restore();
  return { x, y, s };
}
function bg(color) { ctx.fillStyle = color; ctx.fillRect(-200, -200, W + 400, H + 400); }

// ---------- логотип и гонец ----------
const LOGO = [
  ["M0,100 V0 H24 L60,52 L96,0 H120 V100 H100 V34 L66,82 H54 L20,34 V100 Z", 0, 120, false],
  ["M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z", 134, 100, true],
  ["M0,100 V0 H72 L92,20 V44 L76,58 L94,100 H72 L56,62 H20 V100 Z M20,20 H64 L72,28 V36 L64,44 H20 Z", 248, 94, false],
  ["M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z", 354, 100, true],
  ["M0,0 H96 V20 H58 V100 H38 V20 H0 Z", 468, 96, false],
  ["M0,0 H20 V40 H72 V0 H92 V100 H72 V60 H20 V100 H0 Z", 578, 92, false],
  ["M20,0 H80 L100,20 V80 L80,100 H20 L0,80 V20 Z M30,20 H70 L80,30 V70 L70,80 H30 L20,70 V30 Z", 684, 100, false],
  ["M0,100 V0 H22 L72,66 V0 H92 V100 H70 L20,34 V100 Z", 798, 92, false],
].map(([d, x, w, acc]) => ({ p: new Path2D(d), d, x, w, acc }));
const LOGO_W = 890;
const LAMBDA = new Path2D("M0,100 L38,0 H62 L100,100 H78 L50,24 L22,100 Z");
// letter(i) → {dy, alpha, color} позволяет анимировать буквы по отдельности
function logo(x, y, scale, base, accent, letter = null) {
  LOGO.forEach((L, i) => {
    const st = letter ? letter(i, L) : {};
    if (st.alpha === 0) return;
    ctx.save();
    ctx.translate(x + L.x * scale, y + (st.dy || 0));
    ctx.scale(scale, scale);
    ctx.globalAlpha *= st.alpha === undefined ? 1 : st.alpha;
    ctx.fillStyle = st.color || (L.acc ? accent : base);
    ctx.fill(L.p, "evenodd");
    ctx.restore();
  });
}
let RUNNER = null;
function runner(x, y, height, color) {
  if (!RUNNER) RUNNER = new Path2D(DATA.runner.d);
  const [vx, vy, vw, vh] = DATA.runner.vb, k = height / vh;
  ctx.save(); ctx.translate(x, y); ctx.scale(k, k); ctx.translate(-vx, -vy);
  ctx.fillStyle = color; ctx.fill(RUNNER, "evenodd"); ctx.restore();
  return vw * k;
}

// ---------- город: рост линий от Стрелки ----------
let CITY = null;
function prepCity() {
  const [sx, sy] = DATA.city.strelka;
  CITY = { water: new Path2D(DATA.city.water), lines: [], stops: [], maxD: 1 };
  for (const L of DATA.city.lines) {
    const cum = [0];
    for (let i = 1; i < L.p.length; i++) cum.push(cum[i - 1] + Math.hypot(L.p[i][0] - L.p[i - 1][0], L.p[i][1] - L.p[i - 1][1]));
    const d = Math.min(...L.p.map(p => Math.hypot(p[0] - sx, p[1] - sy)));
    CITY.lines.push({ c: L.c, p: L.p, cum, len: cum[cum.length - 1], d });
    CITY.maxD = Math.max(CITY.maxD, d);
  }
  for (const [x, y] of DATA.city.stops) CITY.stops.push({ x, y, d: Math.hypot(x - sx, y - sy) });
}
function partial(path, L, upto) {
  const p = L.p;
  path.moveTo(p[0][0], p[0][1]);
  for (let i = 1; i < p.length; i++) {
    if (L.cum[i] <= upto) path.lineTo(p[i][0], p[i][1]);
    else { const f = (upto - L.cum[i - 1]) / (L.cum[i] - L.cum[i - 1]);
      path.lineTo(lerp(p[i - 1][0], p[i][0], f), lerp(p[i - 1][1], p[i][1], f)); break; }
  }
}
// p — общий прогресс 0..1; style — цвета по классам; линии растут волной от Стрелки
function drawCity(p, style, opt = {}) {
  if (!CITY) prepCity();
  const spread = opt.spread || 0.55;
  if (style.water) { ctx.save(); ctx.globalAlpha *= clamp(p * 3); ctx.fillStyle = style.water; ctx.fill(CITY.water, "evenodd"); ctx.restore(); }
  const order = [["minor", .6, 0], ["mid", 1.1, .05], ["main", 1.7, .1], ["tram", 2.4, .25], ["bridge", 3, .45]];
  for (const [cls, lw, lag] of order) {
    if (!style[cls]) continue;
    const path = new Path2D();
    for (const L of CITY.lines) {
      if (L.c !== cls) continue;
      const start = lag + (L.d / CITY.maxD) * spread;
      const q = E.outCubic(seg(p, start, start + 0.35));
      if (q <= 0) continue;
      partial(path, L, q * L.len);
    }
    ctx.save(); ctx.strokeStyle = style[cls]; ctx.lineWidth = lw * (opt.lw || 1); ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.stroke(path); ctx.restore();
  }
  if (style.stop) {
    ctx.save(); ctx.fillStyle = style.stop;
    for (const s of CITY.stops) {
      const start = .35 + (s.d / CITY.maxD) * spread;
      const q = seg(p, start, start + .12);
      if (q <= 0) continue;
      const r = (opt.stopR || 2.4) * (q < 1 ? E.outBack(q) * 1.6 : 1);
      ctx.beginPath(); ctx.arc(s.x, s.y, r, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }
}

// ---------- эффекты кадра ----------
let GRAIN = [];
function makeGrain() {
  const r = rng(7);
  for (let k = 0; k < 6; k++) {
    const [c, x] = makeCanvas(512, 512);
    const id = x.createImageData(512, 512);
    for (let i = 0; i < id.data.length; i += 4) { const v = r() * 255; id.data[i] = id.data[i + 1] = id.data[i + 2] = v; id.data[i + 3] = 255; }
    x.putImageData(id, 0, 0); GRAIN.push(c);
  }
}
const [scan, sctx] = makeCanvas(4, 4);
sctx.fillStyle = "rgba(0,0,0,0.33)"; sctx.fillRect(0, 0, 4, 2);

function crt(t, o = {}) {
  const f = Math.round(t * FPS);
  ctx.save();
  // зерно
  ctx.globalCompositeOperation = "overlay"; ctx.globalAlpha = o.grain === undefined ? .16 : o.grain;
  const g = GRAIN[f % GRAIN.length];
  ctx.fillStyle = ctx.createPattern(g, "repeat");
  ctx.translate(-hash(f) * 512, -hash(f + 9) * 512); ctx.fillRect(0, 0, W + 512, H + 512);
  ctx.restore();
  ctx.save();
  // сканлайны
  ctx.globalAlpha = o.scan === undefined ? .55 : o.scan;
  ctx.fillStyle = ctx.createPattern(scan, "repeat"); ctx.fillRect(0, 0, W, H);
  // бегущая светлая полоса
  ctx.globalAlpha = .045; ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, ((t * 260) % (H + 300)) - 150, W, 120);
  // виньетка
  ctx.globalAlpha = 1;
  const v = ctx.createRadialGradient(W / 2, H / 2, H * .35, W / 2, H / 2, H * .95);
  v.addColorStop(0, "rgba(0,0,0,0)"); v.addColorStop(1, `rgba(0,0,0,${o.vig === undefined ? .55 : o.vig})`);
  ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);
  // лёгкое мерцание
  ctx.globalAlpha = .025 * hash(f * 3.1); ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
  ctx.restore();
}
function snapshot() { bctx.globalCompositeOperation = "source-over"; bctx.globalAlpha = 1; bctx.clearRect(0, 0, W, H); bctx.drawImage(cv, 0, 0); }
// горизонтальные срезы со сдвигом
function glitch(amount, seed, tint = C.lime) {
  if (amount <= 0.01) return;
  snapshot();
  const r = rng(seed);
  const n = Math.floor(3 + amount * 14);
  ctx.save();
  for (let i = 0; i < n; i++) {
    const y = r() * H, h = 6 + r() * 70 * amount, dx = (r() - .5) * 2 * amount * 160;
    ctx.drawImage(buf, 0, y, W, h, dx, y, W, h);
    if (r() < .28) { ctx.globalAlpha = .55; ctx.fillStyle = tint; ctx.fillRect(dx + r() * W * .5, y, W * (.2 + r() * .5), Math.max(3, h * .35)); ctx.globalAlpha = 1; }
  }
  ctx.restore();
}
// расслоение каналов RGB
function rgbSplit(px) {
  if (Math.abs(px) < .5) return;
  snapshot();
  ctx.save(); ctx.globalCompositeOperation = "source-over"; ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
  ctx.globalCompositeOperation = "lighter";
  for (const [col, dx] of [["#ff0000", px], ["#00ff00", 0], ["#0000ff", -px]]) {
    tctx.globalCompositeOperation = "source-over"; tctx.clearRect(0, 0, W, H); tctx.drawImage(buf, 0, 0);
    tctx.globalCompositeOperation = "multiply"; tctx.fillStyle = col; tctx.fillRect(0, 0, W, H);
    ctx.drawImage(tmp, dx, 0);
  }
  ctx.restore();
}
function flash(color, a) { if (a <= 0) return; ctx.save(); ctx.globalAlpha = a; ctx.fillStyle = color; ctx.fillRect(0, 0, W, H); ctx.restore(); }
function letterbox(h, color = "#000") { if (h <= 0) return; ctx.fillStyle = color; ctx.fillRect(0, 0, W, h); ctx.fillRect(0, H - h, W, h); }
// тряска камеры: затухающее смещение после удара
function shake(t, hits, power = 18) {
  let x = 0, y = 0;
  for (const at of hits) { const k = pulse(t, at, .35); if (k > 0) { x += (hash(t * 91 + at) - .5) * power * k * k; y += (hash(t * 57 + at) - .5) * power * k * k; } }
  return [x, y];
}
// выключение кинескопа: кадр схлопывается в линию, затем в точку
function crtOff(p) {
  if (p <= 0) return;
  snapshot();
  ctx.save(); ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
  const sy = Math.max(.004, 1 - E.inExpo(clamp(p / .55)));
  const sx = p < .55 ? 1 : Math.max(.002, 1 - E.outCubic(seg(p, .55, .9)));
  ctx.translate(W / 2, H / 2); ctx.scale(sx, sy);
  ctx.globalAlpha = 1 - seg(p, .85, 1);
  ctx.drawImage(buf, -W / 2, -H / 2);
  if (p > .4) { ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = `rgba(236,232,223,${.8 * (1 - seg(p, .8, 1))})`; ctx.fillRect(-W / 2, -H / 2, W, H); }
  ctx.restore();
}
function crtOn(p) {   // обратное: из линии в кадр
  if (p >= 1) return;
  snapshot();
  ctx.save(); ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
  const sx = Math.max(.002, E.outExpo(seg(p, 0, .4)));
  const sy = Math.max(.004, E.outExpo(seg(p, .35, 1)));
  ctx.translate(W / 2, H / 2); ctx.scale(sx, sy); ctx.drawImage(buf, -W / 2, -H / 2);
  ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = `rgba(236,232,223,${.7 * (1 - seg(p, .3, 1))})`; ctx.fillRect(-W / 2, -H / 2, W, H);
  ctx.restore();
}
