// Runs a built viewer page's script under a minimal DOM stub (no browser in CI) and performs the
// actions given in a JSON file, printing a JSON result per action. Used by test_viewer_js.py.
//
//   node harness.js page.html actions.json
//
// Actions: {"op": "encode", "frames": [base64 RGBA, ...], "w", "h", "delay"} -> base64 GIF
//          {"op": "stem", "parts": [...]}                                  -> file-name stem
//          {"op": "click", "id": "...", "set": {"id": value, ...}}          -> files downloaded
//          {"op": "view", "svd": bool?, "mode", "qty"}  (transient page)   -> {svd, events, arrays}
//                                     (svd left out: the state the page opened in)
//          {"op": "camera", "type": {"viewAz": "45", ...}, "preset": "xy",
//           "drag": [dx, dy] or [[dx, dy], ...] (moves of one drag), "wheel": deltaY, "dblclick": true,
//           "gifBusy": true}                                                -> camera state after them,
//                                     in that order (each key optional; gifBusy: as while a GIF
//                                     records): state.yaw/pitch/zoom, the Az/El/Zoom fields, the lit
//                                     presets, the caption's view tag, and axes: the page's project()
//                                     of the unit X/Y/Z from the model centre ([right, up, depth])
//          {"op": "audit", "modes": [...], "qtys": [...]?, "select": [k, ...], "channel": c, "hover": [...], "ids": [...]}
//                                     -> {missing, text}: shows each mode (and quantity), selects each
//                                     bin or sample k, clicks channel c in the table, moves the mouse
//                                     over the middle of each plot overlay in hover, then gives the data keys the page
//                                     read but the data lacks ("data.meta.x", "data.peaks[].y"), the view-state members it
//                                     read while the state did not hold them ("state.x"), and the text and HTML of the
//                                     elements named in ids. With an audit action the data and state objects are wrapped to
//                                     record those reads; only the paths the actions drive are seen (the animation tick
//                                     and key presses are not run).
// Canvases draw nothing but record which canvases are drawn onto them; a saved PNG is JSON
// {w, h, layers: [ids drawn, in order]}. getImageData returns pixels that change with every call, so a GIF of
// n frames has n different frames. Downloads (<a download> clicks) are captured, not written.
"use strict";
const fs = require("fs");

if (+process.versions.node.split(".")[0] < 18) throw new Error("node >= 18 is required (Blob), got " + process.versions.node);

const html = fs.readFileSync(process.argv[2], "utf8");
const dataText = html.match(/<script id="ods-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const actions = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));

let imageCalls = 0;
const ctxProps = new Set(["fillStyle", "strokeStyle", "lineWidth", "font", "textAlign", "textBaseline", "lineCap", "globalAlpha"]);
function makeCtx(owner) {
  return new Proxy({}, {
    get(t, k) {
      if (k === "measureText") return () => ({ width: 10 });
      if (k === "drawImage") return (src) => { owner.drawn.push(src.id); };
      if (k === "getImageData") return (x, y, w, h) => {
        imageCalls++;
        const px = new Uint8ClampedArray(4 * w * h);
        for (let i = 0; i < w * h; i++) {
          const on = ((i % w) + imageCalls) % 7 === 0;  // a line that moves each frame
          px[4 * i] = on ? 217 : 255; px[4 * i + 1] = on ? 89 : 255; px[4 * i + 2] = on ? 38 : 255; px[4 * i + 3] = 255;
        }
        return { data: px, width: w, height: h };
      };
      if (typeof k === "string" && /^[a-z]/.test(k) && !ctxProps.has(k)) return () => {};
      return t[k];
    },
    set(t, k, v) { t[k] = v; return true; },
  });
}

const downloads = [];
const blobs = new Map();
let nextUrl = 0;
function makeEl(id) {
  const e = {
    id, drawn: [], textContent: "", innerHTML: "", style: {}, dataset: {}, disabled: false, value: "0", max: "0",
    checked: false, classList: { toggle() {}, add() {}, remove() {}, contains: () => false },
    clientWidth: 800, clientHeight: 400, width: 0, height: 0,
    listeners: {},
    addEventListener(type, f) { (this.listeners[type] ||= []).push(f); },
    getContext() { return this.ctx ||= makeCtx(this); },
    querySelectorAll: () => [], getBoundingClientRect: () => ({ left: 0, top: 0, width: 800, height: 400 }),
    setPointerCapture() {}, appendChild() {}, remove() {},
    toBlob(cb, type) { cb(new Blob([JSON.stringify({ w: this.width, h: this.height, layers: this.drawn })], { type })); },
    click() {
      if (this.download) downloads.push({ name: this.download, blob: blobs.get(this.href) });
      else if (this.onclick) return this.onclick({});
    },
  };
  return e;
}
const els = {};
const getEl = (id) => (els[id] ||= makeEl(id));
// The view presets, with a working classList so the lit preset can be checked.
const viewBtns = ["iso", "xy", "xz", "yz"].map((v) => {
  const e = makeEl("view-" + v);
  e.dataset.view = v;
  const cls = new Set(v === "iso" ? ["on"] : []);
  e.classList = { toggle(c, on) { (on ?? !cls.has(c)) ? cls.add(c) : cls.delete(c); }, add(c) { cls.add(c); },
    remove(c) { cls.delete(c); }, contains: (c) => cls.has(c) };
  return e;
});
global.document = {
  getElementById: (id) => id === "ods-data" ? { textContent: dataText } : getEl(id),
  querySelectorAll: (sel) => sel === "button, input" ? Object.values(els) : sel === "[data-view]" ? viewBtns : [],
  querySelector: () => makeEl("q"),
  createElement: () => makeEl(""),
  documentElement: {},
  body: { appendChild() {} },
};
global.getComputedStyle = () => ({ getPropertyValue: () => "#336699" });
global.window = { devicePixelRatio: 2, addEventListener() {}, matchMedia: () => ({ addEventListener() {} }) };
global.performance = { now: () => 0 };
// The animation loop (tick) is not run: the tests drive frames themselves. Other callbacks (the
// yield before encoding a GIF) run as soon as possible.
global.requestAnimationFrame = (f) => { if (f.name !== "tick") setTimeout(f, 0); };
URL.createObjectURL = (b) => { const u = `blob:${nextUrl++}`; blobs.set(u, b); return u; };
URL.revokeObjectURL = () => {};

// Audit: wrap the page's data so a read of a key it does not hold is recorded (a renamed key
// that a writer or the script missed would otherwise read as undefined without an error).
const missing = new Set();
global.__odsWrap = function wrap(o, path) {
  if (o === null || typeof o !== "object") return o;
  return new Proxy(o, {
    get(t, k) {
      if (typeof k === "string" && !/^\d+$/.test(k) && !Reflect.has(t, k)) missing.add(path + "." + k);
      return wrap(t[k], Array.isArray(t) ? path + "[]" : path + "." + String(k));
    },
  });
};
const PARSE = 'const data = JSON.parse(document.getElementById("ods-data").textContent);';
// Reflect.has, like `in`, counts inherited members (toString) and members set to undefined as held.
// toJSON and then are probed by JSON.stringify and await, not read as state, so they are not recorded.
global.__odsWatch = (o, path) => new Proxy(o, {
  get(t, k) {
    if (typeof k === "string" && k !== "toJSON" && k !== "then" && !Reflect.has(t, k)) missing.add(path + "." + k);
    return t[k];
  },
});
let pageScript = script;
if (actions.some((a) => a.op === "audit")) {
  pageScript = script.replace(PARSE, 'const data = __odsWrap(JSON.parse(document.getElementById("ods-data").textContent), "data");');
  if (pageScript === script) throw new Error("audit: the data line of the page script was not found");
  // The view state too: a member the script reads while the state does not hold it (a missed rename) is recorded as "state.x".
  const watched = pageScript.replace(/const state = (\{[\s\S]*?\n\});/, 'const state = __odsWatch($1, "state");');
  if (watched === pageScript) throw new Error("audit: the state object of the page script was not found");
  pageScript = watched;
}
const api = new Function(pageScript + "\n;return { encodeGif, fileStem, state, data, setMode, select, " +
  "...(typeof setSvd === \"function\" ? { setSvd, viewArrays, setQty } : {}), viewTag, project, modelExtent };")();

(async () => {
  const out = [];
  for (const a of actions) {
    if (a.op === "encode") {
      const frames = a.frames.map(f => new Uint8Array(Buffer.from(f, "base64")));
      const t0 = Date.now();
      const gif = api.encodeGif(frames, a.w, a.h, a.delay);
      out.push({ gif: Buffer.from(gif).toString("base64"), ms: Date.now() - t0 });
    } else if (a.op === "stem") {
      out.push(api.fileStem(a.parts));
    } else if (a.op === "click") {
      for (const [id, v] of Object.entries(a.set || {})) getEl(id).value = String(v);
      const before = downloads.length;
      const t0 = Date.now();
      await getEl(a.id).onclick({});
      await new Promise(r => setTimeout(r, 0));
      const files = [];
      for (const d of downloads.slice(before)) {
        const buf = Buffer.from(await d.blob.arrayBuffer());
        files.push({ name: d.name, type: d.blob.type, size: buf.length, b64: buf.toString("base64") });
      }
      out.push({ files, ms: Date.now() - t0, label: getEl(a.id).textContent, disabled: getEl(a.id).disabled });
    } else if (a.op === "view") {
      if (a.svd !== undefined) api.setSvd(a.svd);
      const v = api.viewArrays(a.mode, a.qty);
      out.push({ svd: api.state.svd, events: api.data.events.map(e => e.sample), arrays: v.map(x => Array.from(x)) });
    } else if (a.op === "camera") {
      getEl("gif").disabled = !!a.gifBusy;
      for (const [id, v] of Object.entries(a.type || {})) { getEl(id).value = String(v); getEl(id).onchange({}); }
      if (a.preset) viewBtns.find((b) => b.dataset.view === a.preset).onclick({});
      const cv = getEl("view3d"), fire = (type, ev) => (cv.listeners[type] || []).forEach((f) => f(ev));
      if (a.drag) {
        fire("pointerdown", { clientX: 0, clientY: 0, pointerId: 1 });
        for (const [x, y] of Array.isArray(a.drag[0]) ? a.drag : [a.drag]) fire("pointermove", { clientX: x, clientY: y });
        fire("pointerup", {});
      }
      if (a.wheel != null) fire("wheel", { deltaY: a.wheel, preventDefault() {} });
      if (a.dblclick) fire("dblclick", {});
      const state = api.state;
      out.push({ yaw: state.yaw, pitch: state.pitch, zoom: state.zoom, az: getEl("viewAz").value, el: getEl("viewEl").value,
        zoomField: getEl("viewZoom").value, on: viewBtns.filter((b) => b.classList.contains("on")).map((b) => b.dataset.view),
        tag: api.viewTag(), axes: [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((v) => {
          const c = api.modelExtent.c, o = api.project(c, 800, 400), q = api.project([c[0] + v[0], c[1] + v[1], c[2] + v[2]], 800, 400);
          return [q[0] - o[0], o[1] - q[1], q[2] - o[2]];
        }) });
      getEl("gif").disabled = false;
    } else if (a.op === "audit") {
      for (const mode of a.modes) {
        api.setMode(mode);
        for (const q of a.qtys || [null]) {
          if (q) api.setQty(q);
          for (const k of a.select) api.select(k);
        }
      }
      const row = { target: { closest: () => ({ dataset: { c: String(a.channel) } }) } };  // a click on the channel's table row
      (getEl("tbody").listeners.click || []).forEach((f) => f(row));
      for (const ov of a.hover || []) (getEl(ov).listeners.mousemove || []).forEach((f) => f({ clientX: 400 }));
      const text = Object.fromEntries(a.ids.map((id) => [id, getEl(id).textContent + " | " + getEl(id).innerHTML]));
      out.push({ missing: [...missing].sort(), text });
    } else {
      throw new Error("unknown op " + a.op);
    }
  }
  // exit once written: saveBlob's revoke timer would otherwise keep node alive for 10 s
  process.stdout.write(JSON.stringify(out), () => process.exit(0));
})().catch(e => { console.error(e); process.exit(1); });
