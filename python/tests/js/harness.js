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
// Canvases draw nothing but record which canvases are drawn onto them; a saved PNG is JSON
// {w, h, layers: [ids drawn, in order]}. getImageData returns pixels that change with every call, so a GIF of
// n frames has n different frames. Downloads (<a download> clicks) are captured, not written.
"use strict";
const fs = require("fs");

if (+process.versions.node.split(".")[0] < 18) throw new Error("node >= 18 is required (Blob), got " + process.versions.node);

const html = fs.readFileSync(process.argv[2], "utf8");
const data = html.match(/<script id="ods-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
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
global.document = {
  getElementById: (id) => id === "ods-data" ? { textContent: data } : getEl(id),
  querySelectorAll: (sel) => sel === "button, input" ? Object.values(els) : [],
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

const api = new Function(script + "\n;return { encodeGif, fileStem, S, D, ...(typeof setSvd === \"function\" ? { setSvd, viewArrays } : {}) };")();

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
      out.push({ svd: api.S.svd, events: api.D.events.map(e => e.i), arrays: v.map(x => Array.from(x)) });
    } else {
      throw new Error("unknown op " + a.op);
    }
  }
  // exit once written: saveBlob's revoke timer would otherwise keep node alive for 10 s
  process.stdout.write(JSON.stringify(out), () => process.exit(0));
})().catch(e => { console.error(e); process.exit(1); });
