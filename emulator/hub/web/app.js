// Nuggies display emulator page: draws the 64x32 panel as round LEDs and
// sends emulated button presses to the hub over one WebSocket.
"use strict";

const W = 64;
const H = 32;
const SCALE = 11; // CSS pixels per LED
const FRAME_LEN = W * H * 3;

const $ = (id) => document.getElementById(id);
const dpr = window.devicePixelRatio || 1;
const S = SCALE * dpr;

// --- canvases ---------------------------------------------------------------
const panel = $("panel");
panel.width = W * S;
panel.height = H * S;
panel.style.width = `${W * SCALE}px`;
panel.style.height = `${H * SCALE}px`;
const ctx = panel.getContext("2d");

function makeCanvas(w, h) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

// Raw 64x32 frame.
const small = makeCanvas(W, H);
const sctx = small.getContext("2d");
const img = sctx.createImageData(W, H);

// Unlit LEDs on the black board, drawn once.
const board = makeCanvas(W * S, H * S);
// White dots used to cut the scaled frame into round LEDs.
const mask = makeCanvas(W * S, H * S);
// Scaled frame cut into dots.
const dots = makeCanvas(W * S, H * S);
const dctx = dots.getContext("2d");

(function drawStatic() {
  const b = board.getContext("2d");
  const m = mask.getContext("2d");
  b.fillStyle = "#050505";
  b.fillRect(0, 0, board.width, board.height);
  const r = S * 0.4;
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const cx = x * S + S / 2;
      const cy = y * S + S / 2;
      b.fillStyle = "#151515";
      b.beginPath();
      b.arc(cx, cy, r, 0, Math.PI * 2);
      b.fill();
      m.fillStyle = "#fff";
      m.beginPath();
      m.arc(cx, cy, r, 0, Math.PI * 2);
      m.fill();
    }
  }
})();

let pending = null; // newest frame waiting to be drawn
let brightness = 100;

function draw() {
  if (pending) {
    const rgb = pending;
    pending = null;
    const k = brightness / 100;
    const d = img.data;
    for (let i = 0, j = 0; i < FRAME_LEN; i += 3, j += 4) {
      d[j] = rgb[i] * k;
      d[j + 1] = rgb[i + 1] * k;
      d[j + 2] = rgb[i + 2] * k;
      d[j + 3] = 255;
    }
    sctx.putImageData(img, 0, 0);

    dctx.globalCompositeOperation = "source-over";
    dctx.imageSmoothingEnabled = false;
    dctx.drawImage(small, 0, 0, dots.width, dots.height);
    dctx.globalCompositeOperation = "destination-in";
    dctx.drawImage(mask, 0, 0);

    ctx.globalCompositeOperation = "source-over";
    ctx.filter = "none";
    ctx.globalAlpha = 1;
    ctx.drawImage(board, 0, 0);
    ctx.globalCompositeOperation = "lighter";
    // Glow: the frame, smoothed and blurred, under the dots.
    ctx.imageSmoothingEnabled = true;
    ctx.filter = `blur(${S * 0.7}px)`;
    ctx.globalAlpha = 0.55;
    ctx.drawImage(small, 0, 0, panel.width, panel.height);
    ctx.filter = "none";
    ctx.globalAlpha = 1;
    ctx.drawImage(dots, 0, 0);
    ctx.globalCompositeOperation = "source-over";
  }
  requestAnimationFrame(draw);
}

function blank() {
  pending = new Uint8Array(FRAME_LEN);
}
blank();
requestAnimationFrame(draw);

// --- status UI --------------------------------------------------------------
function event(text) {
  const li = document.createElement("li");
  li.textContent = `${new Date().toLocaleTimeString()}  ${text}`;
  const list = $("events");
  list.prepend(li);
  while (list.children.length > 200) list.lastChild.remove();
}

function setPill(el, text, cls) {
  el.textContent = text;
  el.className = `pill ${cls || ""}`;
}

function overlay(text) {
  const o = $("overlay");
  o.textContent = text || "";
  o.classList.toggle("hidden", !text);
}

const COLOR_NAMES = {
  off: [0, 0, 0],
  red: [1, 0, 0],
  green: [0, 1, 0],
  blue: [0, 0, 1],
  yellow: [1, 1, 0],
  cyan: [0, 1, 1],
  magenta: [1, 0, 1],
  white: [1, 1, 1],
};

function ledName(rgb) {
  const max = Math.max(...rgb);
  if (max < 0.02) return "off";
  const n = rgb.map((v) => v / max);
  let best = "off";
  let bestD = Infinity;
  for (const [name, c] of Object.entries(COLOR_NAMES)) {
    if (name === "off") continue;
    const dd = c.reduce((s, v, i) => s + (v - n[i]) ** 2, 0);
    if (dd < bestD) {
      bestD = dd;
      best = name;
    }
  }
  return `${best} ${Math.round(max * 100)}%`;
}

let lastLed = "";
function setLed(rgb) {
  const [r, g, b] = rgb.map((v) => Math.round(v * 255));
  const ring = $("ring");
  const max = Math.max(...rgb);
  ring.style.borderColor = max < 0.02 ? "#333" : `rgb(${r},${g},${b})`;
  ring.style.boxShadow =
    max < 0.02 ? "none" : `0 0 ${6 + 14 * max}px rgb(${r},${g},${b})`;
  const name = ledName(rgb);
  $("ledname").textContent = name;
  const base = name.split(" ")[0];
  if (base !== lastLed) {
    lastLed = base;
    event(`power LED: ${base}`);
  }
}

// --- socket -----------------------------------------------------------------
let ws;
function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => setPill($("conn"), "connected", "on");
  ws.onclose = () => {
    setPill($("conn"), "disconnected", "off");
    setTimeout(connect, 1000);
  };
  ws.onmessage = (ev) => {
    if (typeof ev.data !== "string") return onFrame(new Uint8Array(ev.data));
    const msg = JSON.parse(ev.data);
    if (msg.t === "led") setLed(msg.rgb);
    else if (msg.t === "blank") {
      blank();
      setPill($("mode"), "mode: (off)");
    } else if (msg.t === "event") event(msg.text);
    else if (msg.t === "status") {
      $("fps").textContent = `${msg.fps} fps`;
      overlay(msg.halted ? "Halted. Press Power to boot." : "");
    }
  };
}

let lastMode = "";
function onFrame(p) {
  // b"NF" ver bright pid(4) modelen mode rgb
  if (p[0] !== 78 || p[1] !== 70) return;
  brightness = p[3] || 100;
  const modeLen = p[8];
  const mode = String.fromCharCode(...p.subarray(9, 9 + modeLen));
  const rgb = p.subarray(9 + modeLen, 9 + modeLen + FRAME_LEN);
  if (rgb.length === FRAME_LEN) pending = rgb;
  if (mode !== lastMode) {
    lastMode = mode;
    setPill($("mode"), `mode: ${mode}`, "on");
    event(`display: ${mode}`);
  }
}
connect();

fetch("config.json")
  .then((r) => r.json())
  .then((cfg) => {
    if (cfg.website) $("website").href = cfg.website;
    else $("website").classList.add("hidden");
  })
  .catch(() => {});

// --- buttons ----------------------------------------------------------------
const held = new Map(); // name -> press start (ms)

function press(name, down) {
  if (down === held.has(name)) return;
  if (down) held.set(name, performance.now());
  else {
    const ms = performance.now() - held.get(name);
    held.delete(name);
    event(`${name} let go after ${(ms / 1000).toFixed(1)}s`);
  }
  document
    .querySelectorAll(`[data-btn="${name}"]`)
    .forEach((b) => b.classList.toggle("down", down));
  if (ws && ws.readyState === 1) {
    ws.send(JSON.stringify({ t: "button", name, down }));
  }
}

const sticky = $("sticky");
document.querySelectorAll("button.hw").forEach((b) => {
  const name = b.dataset.btn;
  b.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (sticky.checked) press(name, !held.has(name));
    else {
      b.setPointerCapture(e.pointerId);
      press(name, true);
    }
  });
  const up = () => {
    if (!sticky.checked) press(name, false);
  };
  b.addEventListener("pointerup", up);
  b.addEventListener("pointercancel", up);
});

const KEYS = { 1: "btn1", 2: "btn2", b: "both", p: "power" };
window.addEventListener("keydown", (e) => {
  const name = KEYS[e.key.toLowerCase()];
  if (name && !e.repeat) press(name, true);
});
window.addEventListener("keyup", (e) => {
  const name = KEYS[e.key.toLowerCase()];
  if (name) press(name, false);
});
window.addEventListener("blur", () => {
  if (!sticky.checked) for (const name of [...held.keys()]) press(name, false);
});

setInterval(() => {
  const parts = [...held].map(
    ([n, t]) => `${n} ${((performance.now() - t) / 1000).toFixed(1)}s`,
  );
  $("hold").textContent = parts.length ? `holding: ${parts.join(", ")}` : "";
}, 100);

$("restart").addEventListener("click", () => {
  if (ws && ws.readyState === 1)
    ws.send(JSON.stringify({ t: "restart_display" }));
});
