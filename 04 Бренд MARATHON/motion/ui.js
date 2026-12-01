// Слой интерфейса в духе игры: пиксельные цифры, лаймовые пиксельные массы, поля значков × ○ □,
// крестики, ромбы, линейки с засечками, уголки, вкладки и подсказки клавиш. Рисуется поверх любой сцены.
"use strict";

// ---------- пиксельные цифры 3×5 ----------
const PIX = { "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
  "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001010010010",
  "8": "111101111101111", "9": "111101111001111", ":": "000010000010000", " ": "000000000000000" };
function pixDigits(s, x, y, cell, color, alpha = 1) {
  ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = color;
  let cx = x;
  for (const ch of s) {
    const g = PIX[ch] || PIX[" "];
    for (let i = 0; i < 15; i++) if (g[i] === "1") ctx.fillRect(cx + (i % 3) * cell, y + Math.floor(i / 3) * cell, cell * .78, cell * .78);
    cx += cell * (ch === ":" ? 3 : 4);
  }
  ctx.restore();
  return cx - x;
}

// ---------- значки и метки ----------
function cross(x, y, s, color, w = 2) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = w;
  ctx.beginPath(); ctx.moveTo(x - s, y - s); ctx.lineTo(x + s, y + s); ctx.moveTo(x + s, y - s); ctx.lineTo(x - s, y + s); ctx.stroke(); ctx.restore();
}
function plus(x, y, s, color, w = 1.5) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = w;
  ctx.beginPath(); ctx.moveTo(x - s, y); ctx.lineTo(x + s, y); ctx.moveTo(x, y - s); ctx.lineTo(x, y + s); ctx.stroke(); ctx.restore();
}
function diamond(x, y, s, color, w = 2) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = w;
  ctx.beginPath(); ctx.moveTo(x, y - s); ctx.lineTo(x + s, y); ctx.lineTo(x, y + s); ctx.lineTo(x - s, y); ctx.closePath(); ctx.stroke(); ctx.restore();
}
function target(x, y, s, color) {     // квадрат с точкой, как маркер цели
  ctx.save(); ctx.fillStyle = color; ctx.fillRect(x - s, y - s, s * 2, s * 2);
  ctx.fillStyle = C.void; ctx.beginPath(); ctx.arc(x, y, s * .35, 0, 7); ctx.fill(); ctx.restore();
}
function glyph(kind, x, y, s, color) {
  ctx.save(); ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 1.6;
  if (kind === 0) { ctx.beginPath(); ctx.moveTo(x - s, y - s); ctx.lineTo(x + s, y + s); ctx.moveTo(x + s, y - s); ctx.lineTo(x - s, y + s); ctx.stroke(); }
  else if (kind === 1) { ctx.beginPath(); ctx.arc(x, y, s, 0, 7); ctx.stroke(); }
  else if (kind === 2) ctx.strokeRect(x - s, y - s, s * 2, s * 2);
  else ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
  ctx.restore();
}
function brackets(x, y, w, h, len, color, lw = 2) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.beginPath();
  for (const [cx, cy, dx, dy] of [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]]) {
    ctx.moveTo(cx + dx * len, cy); ctx.lineTo(cx, cy); ctx.lineTo(cx, cy + dy * len);
  }
  ctx.stroke(); ctx.restore();
}
function ruler(x, y, len, vertical, color, step = 24, labels = null) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.beginPath();
  for (let i = 0, k = 0; i <= len; i += step, k++) {
    const l = k % 5 === 0 ? 14 : 6;
    if (vertical) { ctx.moveTo(x, y + i); ctx.lineTo(x + l, y + i); } else { ctx.moveTo(x + i, y); ctx.lineTo(x + i, y - l); }
  }
  ctx.stroke(); ctx.restore();
  if (labels) labels.forEach((s, k) => vertical
    ? txt(s, x + 20, y + k * step * 5 + 5, { size: 12, color, ls: 1 })
    : txt(s, x + k * step * 5, y - 20, { size: 12, color, ls: 1, align: "center" }));
}

// ---------- пиксельная масса у края кадра и поле значков рядом ----------
// edge: "right" | "left" | "bottom" | "top"; полосы шириной cell, длина — ступенчатый случайный профиль
function edgeMass(t, edge, from, to, depth, seed, p, color = C.lime, field = true) {
  if (p <= 0) return;
  const cell = 24, n = Math.ceil((to - from) / cell);
  let v = .5;
  for (let i = 0; i < n; i++) {
    v = clamp(v + (hash(seed + i * 3.7) - .5) * .9, .12, 1);
    const len = Math.round(v * depth / cell) * cell * E.outExpo(clamp(p * 1.6 - i / n * .6));
    const a = from + i * cell;
    ctx.fillStyle = color;
    if (edge === "right") ctx.fillRect(W - len, a, len, cell + .5);
    else if (edge === "left") ctx.fillRect(0, a, len, cell + .5);
    else if (edge === "top") ctx.fillRect(a, 0, cell * .7, len);
    else ctx.fillRect(a, H - len, cell + .5, len);
    if (!field || len <= 0) continue;
    for (let k = 1; k < 11; k++) {                       // значки редеют по мере удаления от массы
      const h = hash(seed * 7 + i * 31 + k * 13 + Math.floor(t * 8 + k));
      if (h > 1 - (11 - k) / 13) continue;
      const kind = Math.floor(hash(seed + i * 5 + k * 17) * 4);
      const col = h < .25 ? color : C.dim;
      const off = len + k * 16 - 6;
      if (edge === "right") glyph(kind, W - off, a + cell / 2, 4.5, col);
      else if (edge === "left") glyph(kind, off, a + cell / 2, 4.5, col);
      else if (edge === "top") glyph(kind, a + cell * .35, off, 4.5, col);
      else glyph(kind, a + cell / 2, H - off, 4.5, col);
    }
  }
}

// ---------- вкладки и подсказки клавиш ----------
function tabBar(tabs, active, y = 22, alpha = 1) {
  ctx.save(); ctx.globalAlpha *= alpha;
  ctx.fillStyle = "rgba(26,27,32,.92)"; ctx.fillRect(0, y, W, 44);
  let x = 80;
  ctx.strokeStyle = C.dim; ctx.lineWidth = 1.5; ctx.strokeRect(40, y + 14, 16, 16);
  tabs.forEach((s, i) => {
    const w = textWidth(s, { f: "Montserrat", w: 800, size: 17, ls: 1 }) + 44;
    if (i === active) { ctx.fillStyle = C.lime; ctx.fillRect(x, y, w, 44); }
    txt(s, x + 22, y + 29, { f: "Montserrat", w: 800, size: 17, ls: 1, color: i === active ? C.void : C.marble });
    x += w;
  });
  ctx.strokeRect(x + 16, y + 14, 16, 16);
  ctx.fillStyle = C.lime; ctx.fillRect(W - 330, y, 330, 44);
  txt("MΛRΛTHON · Λ-490", W - 312, y + 29, { size: 16, color: C.void, ls: 2 });
  ctx.restore();
}
function keyHints(list, y = H - 46, alpha = 1) {
  ctx.save(); ctx.globalAlpha *= alpha;
  ctx.fillStyle = "rgba(26,27,32,.92)"; ctx.fillRect(0, y - 26, W, 46);
  let x = 80;
  for (const [key, label] of list) {
    const kw = textWidth(key, { size: 13 }) + 14;
    ctx.strokeStyle = C.dim; ctx.lineWidth = 1.5; ctx.strokeRect(x, y - 14, kw, 22);
    txt(key, x + 7, y + 2, { size: 13, color: C.marble });
    txt(label, x + kw + 10, y + 2, { size: 14, color: C.marble, ls: 1 });
    x += kw + textWidth(label, { size: 14, ls: 1 }) + 40;
  }
  ctx.restore();
}

// ---------- переход: лаймовые пиксели заполняют кадр и уходят ----------
function pixelWipe(p, seed) {
  if (p <= 0 || p >= 1) return;
  const bw = 96, cols = Math.ceil(W / bw), rows = Math.ceil(H / bw);
  ctx.save(); ctx.fillStyle = C.lime;
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const h = hash(seed + c * 17 + r * 101) * .55 + (c / cols) * .45;   // волна слева направо с шумом
    const on = p < .5 ? h < p * 2 : h > (p - .5) * 2;
    if (on) ctx.fillRect(c * bw, r * bw, bw + .5, bw + .5);
  }
  ctx.restore();
}
