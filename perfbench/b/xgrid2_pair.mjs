// See b/xgrid2_pair.py. Writes {arm: {action: [{wall, cpu, all, long, script, style, layout}, one per round]}} to arg.out after every round.
import http from "node:http";
import net from "node:net";
import { createReadStream, existsSync, writeFileSync } from "node:fs";
import { extname } from "node:path";
import { open, main, arg, sleep, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };
const ON = (id) => document.querySelector(".image-card-cursor")?.dataset.pictureId === String(id);
const TYPE = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".woff": "font/woff", ".ico": "image/x-icon", ".json": "application/json", ".webp": "image/webp" };

/** The arm's built page in front of the one server. */
async function front(arm) {
  const dist = `${arg.arms}/${arm}/pixlstash/frontend/dist`, to = new URL(arg.base), agent = new http.Agent({ keepAlive: true, maxSockets: 64 });
  const s = http.createServer((q, a) => {
    const path = q.url.split("?")[0], file = path === "/" ? "/index.html" : path;
    if (file === "/index.html" || file.startsWith("/assets/")) {
      if (file.includes("..") || !existsSync(dist + file)) { a.writeHead(404); return a.end(); }
      a.writeHead(200, { "content-type": TYPE[extname(file)] || "application/octet-stream", "cache-control": file === "/index.html" ? "no-cache" : "public, max-age=31536000, immutable" });
      return createReadStream(dist + file).pipe(a);
    }
    const up = http.request({ host: to.hostname, port: to.port, method: q.method, path: q.url, headers: q.headers, agent }, (r) => { a.writeHead(r.statusCode, r.headers); r.pipe(a); });
    a.on("close", () => up.destroy()); up.on("error", () => a.destroy()); q.pipe(up);
  });
  s.on("upgrade", (q, sock, head) => {
    const c = net.connect(to.port, to.hostname, () => { c.write(`${q.method} ${q.url} HTTP/1.1\r\n` + Object.entries(q.headers).map(([k, v]) => `${k}: ${v}\r\n`).join("") + "\r\n"); c.write(head); sock.pipe(c); c.pipe(sock); });
    c.on("error", () => sock.destroy()); sock.on("error", () => c.destroy());
  });
  await new Promise((r) => s.listen(0, "127.0.0.1", r));
  return `http://127.0.0.1:${s.address().port}`;
}

main(async () => {
  const names = { develop: "develop", pr: "xgrid", new: "xgrid2", again: "develop" }, W = {}, got = {}, same = [];
  for (const [name, arm] of Object.entries(names)) {
    const w = (W[name] = await open({ base: await front(arm), user: { sort: "DATE", descending: true } })); got[name] = {};
    await w.cdp.send("Performance.disable"); await w.cdp.send("Performance.enable", { timeDomain: "threadTicks" }); // processor time, not the clock
    w.whole = await w.browser.newBrowserCDPSession(); await w.goto("/");
  }
  const cpu = async (w) => (await w.whole.send("SystemInfo.getProcessInfo")).processInfo.reduce((s, p) => s + p.cpuTime, 0) * 1000;
  const parts = async (w) => Object.fromEntries((await w.cdp.send("Performance.getMetrics")).metrics.map((m) => [m.name, m.value * 1000]));
  const order = (w) => w.page.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
  const badge = (w, id) => w.page.locator(`.image-card[data-picture-id="${id}"] [data-testid="stack-badge"]`);
  const leads = (await W.develop.page.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))).slice(0, 3);
  let round = -1, turn = 0;
  /** One action in every browser. `before` and `after` are not measured. */
  const each = async (name, fn, { before, after, x, look } = {}) => {
    const l = Object.keys(W), k = turn++ % l.length, seen = {};
    for (const n of [...l.slice(k), ...l.slice(0, k)]) {
      const w = W[n]; await before?.(w); const a = await cpu(w), p = await parts(w);
      const r = await w.act(name, () => fn(w), typeof x === "function" ? x(w) : x), b = await cpu(w), q = await parts(w);
      if (round >= 0) (got[n][name] ||= []).push({ wall: r.until_ms ?? r.free_ms, cpu: q.TaskDuration - p.TaskDuration, all: b - a, long: r.long_ms, script: q.ScriptDuration - p.ScriptDuration, style: q.RecalcStyleDuration - p.RecalcStyleDuration, layout: q.LayoutDuration - p.LayoutDuration, frame: r.frame_max_ms });
      seen[n] = JSON.stringify(look ? await look(w) : await order(w)); await after?.(w);
    }
    if (new Set(Object.values(seen)).size > 1) same.push([round, name, Object.fromEntries(Object.entries(seen).map(([n, v]) => [n, v.length + ":" + v.slice(0, 80)]))]);
  };
  const near = async (w, id) => (await order(w)).slice(0, 40);
  const top = async (w) => { await w.page.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); };
  const escape = async (w) => { await w.page.keyboard.press("Escape"); await w.quiet(); };
  for (round = -1; round < arg.rounds; round++) {
    const id = leads[(round + 3) % 3], hover = async (w) => { await badge(w, id).hover(); await w.quiet(); };
    await each("open", (w) => badge(w, id).click(), { before: hover, x: { root: GRID }, look: near });
    await each("step", (w) => w.page.keyboard.press("ArrowRight"), { before: async (w) => { await w.page.locator(`.image-card[data-picture-id="${id}"]`).click(); await w.quiet(); w.member = (await order(w))[(await order(w)).indexOf(id) + 1]; },
      x: (w) => ({ until: ON, arg: w.member }), after: escape, look: near });
    await each("close", (w) => badge(w, id).click(), { before: hover, x: { root: GRID }, look: near, after: top });
    const n = 1 + ((round + 3) % 3);
    await each("viewer", (w) => w.card(n).dblclick(), { x: { root: ".lightbox", until: SHOWN }, look: (w) => w.text(".lightbox-position"), after: async (w) => { await w.page.keyboard.press("Escape"); await w.page.locator(".lightbox").first().waitFor({ state: "hidden" }); await w.quiet(); } });
    for (const down of [false, true]) await each("sort", (w) => w.page.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`), { x: { root: GRID }, look: near });
    await each("scroll", (w) => wheel(w, 10), { x: { until: FILLED, arg: 6700, frames: true }, look: async (w) => (await order(w)).length > 0, after: top });
    await each("keys", async (w) => { for (const k of ["Right", "Right", "Right", "Down", "Down", "Left", "Up", "Up", "Left", "Left"]) { await w.page.keyboard.press("Arrow" + k); await sleep(80); } },
      { before: async (w) => { await w.card(0).click(); await w.quiet(); }, look: (w) => w.page.locator(".image-card-cursor").first().getAttribute("data-picture-id"), after: escape });
    await each("pointer", async (w) => { for (const i of leads) { await badge(w, i).hover(); await sleep(700); } const b = await w.page.locator(GRID).boundingBox(); await w.page.mouse.move(b.x + 3, b.y + b.height - 3); await w.page.mouse.down(); await w.page.mouse.up(); }, { look: near });
    await each("select", async (w) => { await w.select(6); await w.card(20).click({ modifiers: ["Shift"] }); }, { look: (w) => w.text(".selection-ctx-bar .selection-count"), after: async (w) => { await escape(w); await top(w); } });
    writeFileSync(arg.out, JSON.stringify({ round, got, same, leads }));
  }
  const heap = {}; for (const [n, w] of Object.entries(W)) heap[n] = await w.heap();
  writeFileSync(arg.out, JSON.stringify({ round, got, same, leads, heap }));
  return { rounds: arg.rounds, _check: same.length, _notes: { same: same.slice(0, 4), heap } };
});
