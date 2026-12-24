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
    } else if (msg.t === "data_list") onDataList(msg.items);
    else if (msg.t === "data") onData(msg);
  };
  ws.addEventListener("open", () => send({ t: "data_list" }));
}

function send(msg) {
  if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg));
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

// --- forced data ------------------------------------------------------------
// The display saves every API answer it gets; here you pick one, edit it and
// force it. The display then gets the forced copy instead of the API's.
let dItems = [];
let dPath = null;
let dWork = null; // object being edited

function ago(t) {
  if (!t) return "";
  const s = Math.max(0, Math.round(Date.now() / 1000 - t));
  return s < 60 ? `${s}s ago` : `${Math.round(s / 60)}m ago`;
}

let dListSig = "";
function onDataList(items) {
  dItems = items;
  // Rebuild only on a change, so the 5 s refresh never closes an open menu.
  const sig = items
    .map((i) => `${i.forced ? 1 : 0}${i.path}`)
    .sort()
    .join("|");
  if (sig === dListSig) return;
  dListSig = sig;
  const list = $("dpaths");
  list.innerHTML = "";
  for (const it of items) {
    const label = it.forced ? "FORCED" : `fetched ${ago(it.t)}`;
    list.append(new Option(label, it.path));
  }
}

// Accept "/api/x", "x", or a full URL; overrides are keyed by the part
// after /api, which is what the display asks for.
function normalizePath(raw) {
  let p = raw.trim();
  if (!p) return null;
  try {
    if (/^https?:\/\//.test(p)) {
      const u = new URL(p);
      p = u.pathname + u.search;
    }
  } catch (e) {}
  if (!p.startsWith("/")) p = `/${p}`;
  if (p === "/api" || p.startsWith("/api/")) p = p.slice(4) || "/";
  return p;
}

function loadPath() {
  dPath = normalizePath($("dpath").value);
  if (!dPath) {
    setWork({});
    $("dinfo").textContent = "Type or pick an API path.";
    return;
  }
  $("dpath").value = dPath;
  $("dinfo").textContent = `Loading ${dPath}…`;
  send({ t: "data_get", path: dPath });
}

function onData(msg) {
  if (msg.path !== dPath) return;
  const forced = msg.forced !== null && msg.forced !== undefined;
  const src = forced ? msg.forced : msg.real;
  $("dinfo").textContent = forced
    ? `Forced. The display gets this instead of the API.`
    : msg.real === null
      ? `The API gave no data for this path${msg.error ? `: ${msg.error}` : ""}. You can still type JSON and force it.`
      : `Real data from ${ago(msg.real_t)}. Edit it, then press Force.`;
  $("dinfo").className = `dinfo ${forced ? "forced" : ""}`;
  setWork(src === null || src === undefined ? {} : structuredClone(src));
  $("dreal").dataset.real = JSON.stringify(msg.real);
}

function setWork(obj) {
  dWork = obj;
  $("djson").value = JSON.stringify(obj, null, 2);
  renderGames();
}

// Quick editor for scoreboards: one row per game in `games`.
const GAME_COLS = [
  ["away_team", "Away"],
  ["away_score", "Score"],
  ["home_team", "Home"],
  ["home_score", "Score"],
  ["state", "State"],
  ["status_detail", "Status"],
  ["period", "Period"],
  ["clock", "Clock"],
];

function renderGames() {
  const box = $("dgames");
  const games = dWork && Array.isArray(dWork.games) ? dWork.games : null;
  const boards = dWork && Array.isArray(dWork.boards) ? dWork.boards : null;
  box.classList.toggle("hidden", !games && !boards);
  if (!games) {
    if (boards) renderBoards(box, boards);
    return;
  }
  const cols = GAME_COLS.filter(([k]) => games.some((g) => k in g));
  const t = document.createElement("table");
  const head = t.createTHead().insertRow();
  for (const [, label] of cols) head.insertCell().textContent = label;
  head.insertCell();
  const body = t.createTBody();
  games.forEach((g, i) => {
    const row = body.insertRow();
    for (const [k] of cols) {
      const cell = row.insertCell();
      let input;
      if (k === "state") {
        input = document.createElement("select");
        for (const s of ["pre", "in", "post"]) input.add(new Option(s, s));
        input.value = g[k] ?? "pre";
      } else {
        input = document.createElement("input");
        input.value = g[k] ?? "";
        input.size = typeof g[k] === "number" || k.endsWith("score") ? 3 : 10;
        if (k.endsWith("_team")) input.size = 5;
      }
      input.addEventListener("input", () => {
        const v = input.value;
        g[k] =
          typeof g[k] === "number" && v !== "" && !isNaN(v) ? Number(v) : v;
        if (k === "state") g.status = STATUS_FOR_STATE[v] ?? g.status;
        $("djson").value = JSON.stringify(dWork, null, 2);
      });
      cell.append(input);
    }
    const act = row.insertCell();
    const dup = document.createElement("button");
    dup.className = "tool small";
    dup.textContent = "copy";
    dup.title = "Duplicate this game";
    dup.onclick = () => {
      const copy = structuredClone(g);
      if (copy.event_id)
        copy.event_id = `${copy.event_id}-emu${Date.now() % 1000}`;
      games.splice(i + 1, 0, copy);
      setWork(dWork);
    };
    const del = document.createElement("button");
    del.className = "tool small";
    del.textContent = "✕";
    del.title = "Remove this game";
    del.onclick = () => {
      games.splice(i, 1);
      setWork(dWork);
    };
    act.append(dup, del);
  });
  box.replaceChildren(t);
}

// Quick editor for league leaders (/sports/leaders?sport=…): one table per
// board, one row per ranked line. The display shows boards in this order.
const BOARD_COLS = [
  ["rank", "#", 2],
  ["name", "Name", 12],
  ["team", "Team", 4],
  ["value", "Value", 6],
];

function editInput(obj, key, size) {
  const input = document.createElement("input");
  input.value = obj[key] ?? "";
  input.size = size;
  input.addEventListener("input", () => {
    const v = input.value;
    obj[key] =
      typeof obj[key] === "number" && v !== "" && !isNaN(v) ? Number(v) : v;
    $("djson").value = JSON.stringify(dWork, null, 2);
  });
  return input;
}

function smallButton(text, title, onclick) {
  const b = document.createElement("button");
  b.className = "tool small";
  b.textContent = text;
  b.title = title;
  b.onclick = onclick;
  return b;
}

function renderBoards(box, boards) {
  const wrap = document.createElement("div");
  boards.forEach((board, bi) => {
    const t = document.createElement("table");
    const top = t.createTHead().insertRow();
    const titleCell = top.insertCell();
    titleCell.colSpan = BOARD_COLS.length;
    titleCell.append(editInput(board, "title", 22));
    const acts = top.insertCell();
    if (bi > 0)
      acts.append(
        smallButton("↑ first", "Show this board first", () => {
          boards.splice(bi, 1);
          boards.unshift(board);
          setWork(dWork);
        }),
      );
    acts.append(
      smallButton("copy", "Duplicate this board", () => {
        const copy = structuredClone(board);
        copy.key = `${copy.key || "board"}-emu${Date.now() % 1000}`;
        boards.splice(bi + 1, 0, copy);
        setWork(dWork);
      }),
      smallButton("✕", "Remove this board", () => {
        boards.splice(bi, 1);
        setWork(dWork);
      }),
    );
    const head = t.tHead.insertRow();
    for (const [, label] of BOARD_COLS) head.insertCell().textContent = label;
    head.insertCell();
    const body = t.createTBody();
    const rows = Array.isArray(board.rows) ? board.rows : (board.rows = []);
    rows.forEach((r, ri) => {
      const row = body.insertRow();
      for (const [k, , size] of BOARD_COLS)
        row.insertCell().append(editInput(r, k, size));
      row.insertCell().append(
        smallButton("✕", "Remove this row", () => {
          rows.splice(ri, 1);
          setWork(dWork);
        }),
      );
    });
    if (rows.length < 4) {
      const add = body.insertRow().insertCell();
      add.colSpan = BOARD_COLS.length + 1;
      add.append(
        smallButton("+ row", "Add a row (the panel shows 4 at most)", () => {
          const last = rows[rows.length - 1] || {};
          rows.push({
            rank: (Number(last.rank) || rows.length) + 1,
            name: "",
            team: "",
            value: "",
          });
          setWork(dWork);
        }),
      );
    }
    wrap.append(t);
  });
  box.replaceChildren(wrap);
}

const STATUS_FOR_STATE = {
  pre: "Scheduled",
  in: "In Progress",
  post: "Final",
};

function readJson() {
  try {
    dWork = JSON.parse($("djson").value);
    $("djson").classList.remove("bad");
    return true;
  } catch (e) {
    $("djson").classList.add("bad");
    $("dinfo").textContent = `Not valid JSON: ${e.message}`;
    return false;
  }
}

$("djson").addEventListener("change", () => {
  if (readJson()) renderGames();
});

$("dpath").addEventListener("change", loadPath);
$("dpath").addEventListener("keydown", (e) => {
  if (e.key === "Enter") loadPath();
  e.stopPropagation(); // typing "1", "2", "b", "p" must not press buttons
});
$("djson").addEventListener("keydown", (e) => e.stopPropagation());
$("dgames").addEventListener("keydown", (e) => e.stopPropagation());
$("dload").addEventListener("click", loadPath);

$("drefresh").addEventListener("click", () => {
  send({ t: "data_list" });
  if (dPath) send({ t: "data_get", path: dPath });
});

$("dforce").addEventListener("click", () => {
  if (!dPath || !readJson()) return;
  send({
    t: "data_force",
    path: dPath,
    data: dWork,
    restart: $("drestart").checked,
  });
  send({ t: "data_get", path: dPath });
});

$("drelease").addEventListener("click", () => {
  if (!dPath) return;
  send({ t: "data_release", path: dPath, restart: $("drestart").checked });
  send({ t: "data_get", path: dPath });
});

$("dreleaseall").addEventListener("click", () => {
  send({ t: "data_release", path: null, restart: $("drestart").checked });
  if (dPath) send({ t: "data_get", path: dPath });
});

$("dreal").addEventListener("click", () => {
  const real = JSON.parse($("dreal").dataset.real || "null");
  if (real !== null) setWork(structuredClone(real));
});

// New paths show up as the display fetches them.
setInterval(() => send({ t: "data_list" }), 5000);
