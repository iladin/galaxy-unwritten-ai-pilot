{
const $ = id => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

// --- models ---
$("bars").innerHTML = [["Qwen3.5 2B", 36, "0.19 s"], ["LFM2.5 2.6B", 35, "1.86 s"], ["Qwen3 0.6B", 30, "0.13 s"], ["LFM2.5 1.2B", 24, "0.82 s"]]
  .map(([n, r, t], i) => `<div class="bar${i ? "" : " win"}"><b>${n}</b><i><u style="width:${r / .4}%">${r} of 40 right</u></i><span>${t}</span></div>`).join("");

// --- the scene: places are fractions of the free area beside the headline ---
const cv = $("sky"), g = cv.getContext("2d");
let W, H, box, stars, now = 0;
const you = {name: "You", x: .4, y: .6, s: 1.35, a: 0};
const wing = [{name: "Lancer", x: .22, y: .72, s: 1, a: 0, gx: 0, gy: 0}, {name: "Kestrel", x: .2, y: .46, s: 1, a: 0, gx: 0, gy: 0}];
const foes = [{name: "Jackal Reaper", x: .84, y: .3, cx: .84, cy: .3, p: 0, s: 1, a: Math.PI}, {name: "Jackal Mantis", x: .9, y: .66, cx: .88, cy: .66, p: 2, s: .9, a: Math.PI}];
const base = {name: "Outpost", x: .1, y: .2};
let task = {Lancer: ["follow"], Kestrel: ["follow"]};

function size() {
  const r = cv.parentElement.getBoundingClientRect(), wide = innerWidth > 900, d = Math.min(devicePixelRatio || 1, 2);
  W = r.width; H = wide ? r.height : 320;
  cv.style.height = H + "px"; cv.width = W * d; cv.height = H * d; g.setTransform(d, 0, 0, d, 0, 0);
  const radio = $("radio").getBoundingClientRect();
  box = wide ? {x: W * .46, y: 64, w: W * .5, h: radio.top - r.top - 90} : {x: 14, y: 12, w: W - 28, h: 300};
  stars = Array.from({length: 90}, (_, i) => [(i * 137.5) % 1000 / 1000 * W, (i * 71.3) % 1000 / 1000 * H, i % 7 ? .9 : 1.7]);
  draw();
}
const X = o => box.x + o.x * box.w, Y = o => box.y + o.y * box.h;

function goal(w, i) {
  const [what, at] = task[w.name], side = i ? -1 : 1, foe = foes.find(f => f.name === at) || foes[i];
  const ring = (c, r, v) => ({x: c.x + Math.cos(now * v + i * 3) * r, y: c.y + Math.sin(now * v + i * 3) * r * 1.3});
  if (what === "protect") return {x: you.x + .2, y: you.y - .2 + i * .4};
  if (what === "attack" || what === "clear") return {x: foe.x - .21 + Math.cos(now * 1.3 + i) * .03, y: foe.y + Math.sin(now * 1.1 + i * 2) * .1};
  if (what === "dock" || what === "retreat") return {x: base.x + .06 + i * .07, y: base.y + .13};
  if (what === "patrol") return ring({x: .5, y: .5}, .36, .45);
  if (what === "hold") return {x: w.hx, y: w.hy};
  return {x: you.x - .14, y: you.y + side * .24};
}

function step(dt) {
  now += dt;
  foes.forEach(f => { f.x = f.cx + Math.cos(now * .5 + f.p) * .03; f.y = f.cy + Math.sin(now * .7 + f.p) * .05; });
  wing.forEach((w, i) => {
    const t = goal(w, i), dx = t.x - w.x, dy = t.y - w.y, k = 1 - Math.exp(-dt * 1.7);
    w.x += dx * k; w.y += dy * k;
    const ox = (w.x - you.x) * box.w, oy = (w.y - you.y) * box.h, far = Math.hypot(ox, oy) || 1, room = Math.min(box.w * .16, 92);
    if (far < room) { const turn = i ? -1.5 : 1.5, push = room - far; w.x += (ox - oy * turn) / far * push / box.w; w.y += (oy + ox * turn) / far * push / box.h; }  // flies round you
    let a = Math.hypot(dx, dy) > .03 ? Math.atan2(dy * box.h, dx * box.w) : 0;
    const f = target(w, i); if (f) a = Math.atan2(Y(f) - Y(w), X(f) - X(w));
    w.a += Math.atan2(Math.sin(a - w.a), Math.cos(a - w.a)) * (1 - Math.exp(-dt * 5));
  });
}
const target = (w, i) => /attack|clear/.test(task[w.name][0]) ? foes.find(f => f.name === task[w.name][1]) || foes[i] : null;

function ship(o, body, shade, label) {
  const u = Math.max(13, Math.min(box.w / 26, 25)) * o.s;
  g.save(); g.translate(X(o), Y(o)); g.rotate(o.a);
  const shape = (c, p) => { g.fillStyle = c; g.beginPath(); p.forEach(([x, y], i) => g[i ? "lineTo" : "moveTo"](x * u, y * u)); g.fill(); };
  if (label !== "foe") shape("#ffd9a0", [[-1.1, -.22], [-1.9 - (still ? 0 : Math.sin(now * 30) * .15), 0], [-1.1, .22]]);
  shape(body, [[.5, -.3], [-.5, -1.25], [-1.1, -1.25], [-.8, -.3]]); shape(shade, [[.5, .3], [-.5, 1.25], [-1.1, 1.25], [-.8, .3]]);
  shape(body, [[1.8, 0], [.5, -.36], [-1.2, -.3], [-1.2, 0]]); shape(shade, [[1.8, 0], [.5, .36], [-1.2, .3], [-1.2, 0]]);
  shape(label === "foe" ? "#c9211e" : "#2a0709", [[1, 0], [.4, -.17], [.05, 0], [.4, .17]]);
  g.restore();
  tag(o.name, X(o), Y(o) + u * 1.35 + 14, label === "foe");
}

function tag(text, x, y, foe) {
  g.font = "600 14px 'Hanken Grotesk',sans-serif"; g.textAlign = "center";
  const w = g.measureText(text).width + 14; x = Math.min(Math.max(x, w / 2 + 6), W - w / 2 - 6);
  g.fillStyle = foe ? "#2a0709" : "#fff6f2"; g.beginPath(); g.roundRect(x - w / 2, y - 11, w, 22, 6); g.fill();
  g.fillStyle = foe ? "#fff6f2" : "#2a0709"; g.fillText(text, x, y + 5);
}

function draw() {
  g.fillStyle = "#c9211e"; g.fillRect(0, 0, W, H);
  g.fillStyle = "#ffb8a6"; stars.forEach(([x, y, r]) => { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); });
  // the planet, lit from the upper left
  const r = Math.max(box.h * .85, box.w * .44), px = box.x + box.w * .62, py = box.y + r * 1.12;
  g.save(); g.beginPath(); g.arc(px, py, r, 0, 7); g.clip();
  const c = g.createLinearGradient(px - r, py - r, px + r * .8, py + r); c.addColorStop(0, "#ff8a66"); c.addColorStop(1, "#e8452f");
  g.fillStyle = c; g.fillRect(px - r, py - r, r * 2, r * 2);
  [[-.5, .13, "#ff9c7c"], [-.12, .2, "#f2664a"], [.3, .12, "#ff8a66"], [.58, .2, "#dd3a28"]].forEach(([y, h, col]) => {
    g.fillStyle = col; g.beginPath(); g.moveTo(px - r, py + y * r);
    g.bezierCurveTo(px - r * .3, py + (y - .12) * r, px + r * .3, py + (y + .14) * r, px + r, py + y * r);
    g.lineTo(px + r, py + (y + h) * r); g.bezierCurveTo(px + r * .3, py + (y + h + .1) * r, px - r * .3, py + (y + h - .1) * r, px - r, py + (y + h) * r); g.fill();
  });
  g.fillStyle = "#8f1214"; g.globalAlpha = .55; g.beginPath(); g.arc(px, py, r * 1.01, 0, 7); g.moveTo(px + r * .81, py - r * .2); g.arc(px - r * .22, py - r * .2, r * 1.03, 0, 7); g.fill("evenodd");
  g.restore();
  // the station
  const u = Math.max(14, Math.min(box.w / 24, 26)), bx = X(base), by = Y(base);
  g.fillStyle = "#fff6f2"; g.fillRect(bx - u * 2, by - u * .22, u * 4, u * .44); g.fillRect(bx - u * .45, by - u * 1.3, u * .9, u * 2.6);
  g.fillStyle = "#e9b9ab"; g.fillRect(bx, by - u * 1.3, u * .45, u * 2.6); g.fillRect(bx - u * 2, by, u * 4, u * .22);
  [-2, 1.35].forEach(k => { g.fillStyle = "#fff6f2"; g.fillRect(bx + u * k, by - u * .8, u * .65, u * 1.6); g.fillStyle = "#e9b9ab"; g.fillRect(bx + u * (k + .33), by - u * .8, u * .32, u * 1.6); });
  tag("Tyudun Rest Outpost", bx, by - u * 1.3 - 15);
  wing.forEach((w, i) => {
    const f = target(w, i); if (!f || (!still && (now * 3 + i) % 1 > .45)) return;
    g.strokeStyle = "#a8ecff"; g.lineWidth = 3; g.beginPath(); g.moveTo(X(w), Y(w)); g.lineTo(X(f), Y(f)); g.stroke();
  });
  foes.forEach(f => ship(f, "#4a0d10", "#2a0709", "foe"));
  ship(you, "#fff6f2", "#e9b9ab");
  wing.forEach(w => ship(w, "#fff6f2", "#e9b9ab"));
}

// --- the radio ---
let timer;
function say(n) {
  const l = LINES[n];
  clearTimeout(timer);
  [...$("lines").children].forEach((b, i) => b.setAttribute("aria-pressed", i === n));
  $("you").textContent = "You: " + l.said; $("red").textContent = "…"; $("meta").textContent = "";
  timer = setTimeout(() => {
    $("red").textContent = l.reply;
    $("meta").textContent = `${l.orders.map(o => ({talk: "talking", refuse: "refused"})[o[1]] || o[1]).join(" + ")}, ${l.sec.toFixed(2)} s`;
    l.orders.forEach(([who, what, at]) => {
      if (what === "talk" || what === "refuse") return;
      wing.forEach(w => { if (who === "all" || who === w.name) { task[w.name] = [what, at]; w.hx = w.x; w.hy = w.y; } });
    });
    if (still) { for (let i = 0; i < 200; i++) step(.03); draw(); }
  }, l.sec * 1000);
}
LINES.forEach((l, i) => { const b = document.createElement("button"); b.type = "button"; b.textContent = l.said; b.onclick = () => say(i); $("lines").append(b); });

size(); for (let i = 0; i < 90; i++) step(.03);  // in formation from the start
say(1); draw();
new ResizeObserver(size).observe($("hero"));
document.fonts?.ready.then(draw);
if (!still) {
  let last = 0, seen = true;
  new IntersectionObserver(e => { seen = e[0].isIntersecting; }).observe(cv);
  requestAnimationFrame(function loop(t) { const dt = Math.min((t - last) / 1000, .05); last = t; if (seen) { step(dt); draw(); } requestAnimationFrame(loop); });
}
}
