// One headless Chromium on the arm's own built frontend. How to use it: see b/_web.py.
import { createRequire } from "node:module";
import { readFileSync, mkdirSync, appendFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import http from "node:http";
import net from "node:net";

const require = createRequire(process.cwd() + "/");
const { chromium } = require("playwright-core");
export const arg = JSON.parse(process.env.WEB_ARG || "{}"); // what web(ctx, …) passed: {base, pid, case, …}
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const median = (v) => { const s = [...v].sort((a, b) => a - b), h = s.length >> 1; return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2; };
export const sum = (v) => v.reduce((a, b) => a + b, 0);
/** A line in the file that WEB_DEBUG names, at once: where a slow run spends its time. */
const born = Date.now();
export const note = (line) => { if (process.env.WEB_DEBUG) appendFileSync(process.env.WEB_DEBUG, `${((Date.now() - born) / 1000).toFixed(1)} s ${line}\n`); };
/** Processor milliseconds the server has used until now (Linux). */
export const serverCpu = () => { const f = readFileSync(`/proc/${arg.pid}/stat`, "utf8").split(") ").pop().split(" "); return (Number(f[11]) + Number(f[12])) * 10; };
/** Polls that go on for ever: they never keep the page from being quiet. */
const POLLS = /\/workers\/progress|\/version|\/ws\/|\/operations\/state/;
/** Counts of a list of requests. api = asked of the server's API, without picture files and thumbnails: the same in every run.
 *  (The number of thumbnail requests is not: a card that is drawn again asks the browser's cache again.) */
const tally = (l) => { const g = l.filter((q) => !q.poll), n = (f) => g.filter(f).length; return { requests: g.length, api: n(isApi), sent: n((q) => q.sent), not_modified: n((q) => q.status === 304), cancelled: n((q) => q.state === "cancelled"), bytes: sum(g.map((q) => q.bytes)),
  slow: g.filter((q) => q.end).sort((a, b) => b.end - b.t - a.end + a.t).slice(0, 4).map((q) => [q.name, Math.round(q.end - q.t)]) }; };
export const isApi = (q) => q.url.includes("/api/v1/") && !/\/thumbnails\/|\/pictures\/\d+\.\w+/.test(q.url);
/** "GET /pictures/#/metadata": the address without the API prefix, query and numbers. */
export const shape = (method, url) => method + " " + new URL(url).pathname.replace("/api/v1", "").replace(/\d+/g, "#");

// Runs in the page before its own code: what changed last, and when.
function probe() {
  const W = (window.__web = { t0: null, armed: 0, root: null, last: 0, n: 0, dom: 0, busy: 0, long: [], frames: [], on: false, errors: [] });
  const after = (fn) => requestAnimationFrame(() => { const c = new MessageChannel(); c.port1.onmessage = () => fn(performance.now()); c.port2.postMessage(0); });
  const changed = (el) => {
    const now = performance.now(); W.dom = now;
    const e = el?.nodeType === 1 ? el : el?.parentElement;
    if (W.root && !(e?.closest?.(W.root) || e?.querySelector?.(W.root))) return;
    W.n++; after((t) => { W.last = Math.max(W.last, t); });
  };
  const start = () => new MutationObserver((l) => { for (const m of l) if (!m.target.closest?.("[data-web-ignore]")) { changed(m.target); break; } })
    .observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["src", "hidden", "aria-busy", "aria-pressed", "aria-current"] });
  if (document.documentElement) start(); else document.addEventListener("readystatechange", start, { once: true });
  addEventListener("load", (e) => { if (e.target?.tagName === "IMG") changed(e.target); }, true);
  for (const k of ["pointerdown", "keydown", "wheel"]) addEventListener(k, (e) => { if (W.t0 === null) W.t0 = e.timeStamp; }, true);
  new PerformanceObserver((l) => { for (const e of l.getEntries()) { W.long.push([e.startTime, e.duration]); W.busy = Math.max(W.busy, e.startTime + e.duration); } }).observe({ type: "longtask", buffered: true });
  W.arm = (root, frames) => { W.root = root; W.t0 = null; W.armed = performance.now(); W.last = 0; W.n = 0; W.long = []; W.frames = []; W.on = frames;
    let p = performance.now(); const f = (t) => { W.frames.push(t - p); p = t; if (W.on) requestAnimationFrame(f); }; if (frames) requestAnimationFrame(f); };
  W.watch = (fn, a) => new Promise((ok, no) => { const end = performance.now() + 240000; const f = () => { let r; try { r = fn(a); } catch (e) { return no(e); } if (r) return after(ok); if (performance.now() > end) return no(new Error("until: never true in 240 s: " + JSON.stringify(W.why) + fn)); requestAnimationFrame(f); }; f(); });
}

/**
 * Open a signed-in browser. Nothing is loaded yet: call goto().
 * o: viewport, user (more fields for the user's settings), storage {localStorage key: value}, base (another
 * address, e.g. of proxy()), persistent (a folder: the browser keeps its disk cache there for the next open),
 * net {latency ms, mbit} (a slow connection), host (the page opens the server under this name, like another device), token (a share token: open as a visitor).
 */
export async function open(o = {}) {
  const base = o.base || arg.base, at = o.host ? base.replace(/\/\/[^:/]+/, "//" + o.host) : base, view = { baseURL: at, viewport: o.viewport || { width: 1600, height: 1000 } };
  const args = o.host ? [`--host-resolver-rules=MAP ${o.host} ${new URL(base).hostname}`] : [];
  const browser = o.persistent ? null : await chromium.launch({ headless: true, args });
  const ctx = o.persistent ? await chromium.launchPersistentContext(o.persistent, { headless: true, args, ...view }) : await browser.newContext(view);
  ctx.setDefaultTimeout(60000);
  const api = async (method, path, data, more = {}) => {
    const r = await ctx.request.fetch(base + "/api/v1" + path, { method, data, timeout: 600000, ...more });
    if (!r.ok()) throw new Error(`${method} ${path}: ${r.status()} ${(await r.text()).slice(0, 500)}`);
    return /json/.test(r.headers()["content-type"] || "") ? r.json() : r.body();
  };
  if (!o.token) {
    await api("POST", "/login", { username: "owner", password: "example-owner-password" });
    // The welcome guide, the release notes and the telemetry question count as seen, as in the repository's browser tests.
    const { version } = await (await ctx.request.get(base + "/version")).json();
    const { WELCOME_EDITION } = await import(pathToFileURL(process.cwd() + "/src/guide/catalogue.js"));
    await api("PATCH", "/users/me/config", { last_seen_version: version, guide_welcome_seen: WELCOME_EDITION, check_for_updates: false, telemetry_send_install_id: false,
      telemetry_send_feature_usage: false, telemetry_send_error_reports: false, telemetry_send_hardware_profile: false, telemetry_consent_prompted: true, ...o.user });
  }
  if (o.host) await ctx.addCookies((await ctx.cookies(base)).map(({ domain, ...c }) => ({ ...c, domain: o.host })));
  await ctx.addInitScript(probe);
  if (o.storage) await ctx.addInitScript((s) => { for (const [k, v] of Object.entries(s)) if (localStorage.getItem(k) === null) localStorage.setItem(k, v); }, o.storage);
  const page = o.persistent ? ctx.pages()[0] || (await ctx.newPage()) : await ctx.newPage();
  const w = { page, ctx, api, base, log: [], errors: [], browser };
  page.on("pageerror", (e) => w.errors.push(String(e).slice(0, 300)));

  // Every request of the page, as the network layer saw it.
  const cdp = (w.cdp = await ctx.newCDPSession(page)), byId = new Map();
  await cdp.send("Network.enable"); await cdp.send("Performance.enable");
  if (o.net) await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: o.net.latency || 0, downloadThroughput: o.net.mbit ? o.net.mbit * 125000 : -1, uploadThroughput: o.net.mbit ? o.net.mbit * 125000 : -1 });
  if (process.env.WEB_DEBUG) { // a page that hangs: where its code is, every 20 s
    await cdp.send("Debugger.enable"); cdp.on("Debugger.paused", (e) => { note("page is at " + e.callFrames.slice(0, 14).map((f) => `${f.functionName || "?"} ${f.url.split("/").pop()}:${f.location.lineNumber + 1}:${f.location.columnNumber}`).join(" < ")); cdp.send("Debugger.resume").catch(() => {}); });
    w.stuck = setInterval(() => cdp.send("Debugger.pause").catch(() => {}), 20000);
  }
  let touched = Date.now();
  cdp.on("Network.requestWillBeSent", (e) => {
    if (/^(data|blob):/.test(e.request.url)) return;
    const r = { url: e.request.url, name: shape(e.request.method, e.request.url), type: e.type, t: e.timestamp * 1000, wall: Date.now(), sent: false, status: 0, bytes: 0, cache: false, state: "open" };
    r.poll = POLLS.test(r.url); byId.set(e.requestId, r); w.log.push(r); if (!r.poll) touched = Date.now();
  });
  const on = (name, fn) => cdp.on("Network." + name, (e) => { const r = byId.get(e.requestId); if (r) fn(r, e); });
  on("requestWillBeSentExtraInfo", (r) => { r.sent = true; });
  on("requestServedFromCache", (r) => { r.cache = true; });
  on("responseReceived", (r, e) => { r.status ||= e.response.status; r.cache ||= !!e.response.fromDiskCache; r.first = e.timestamp * 1000; });
  on("responseReceivedExtraInfo", (r, e) => { r.status = e.statusCode; });
  on("dataReceived", (r, e) => { r.bytes += e.encodedDataLength; });
  const end = (state) => (r, e) => { r.state = state; r.end = e.timestamp * 1000; if (e.encodedDataLength) r.bytes = e.encodedDataLength; if (!r.poll) touched = Date.now(); };
  on("loadingFinished", end("done")); on("loadingFailed", (r, e) => end(e.canceled ? "cancelled" : "failed")(r, e));

  /** Wait until no request but a poll is out, none came or went for `ms`, and the page did not change and had no long task for `ms`. */
  w.quiet = async ({ ms = 600, max = 300000, ignore } = {}) => {
    const begun = Date.now(), end = begun + max; // an effect can start late: never quiet before ms have passed
    for (;;) {
      const busy = w.log.filter((r) => r.state === "open" && !r.poll && !(ignore && ignore.test(r.url)));
      const still = Date.now() - Math.max(touched, begun) > ms && (await page.evaluate((x) => performance.now() - Math.max(window.__web.dom, window.__web.busy) > x, ms));
      if (!busy.length && still) return;
      if (Date.now() > end) throw new Error("not quiet after " + max + " ms: " + JSON.stringify(busy.slice(0, 5).map((r) => [r.name, r.sent, Date.now() - begun])) + " asked meanwhile: " + JSON.stringify(w.log.filter((r) => r.wall > begun).reduce((n, r) => { n[r.name] = (n[r.name] || 0) + 1; return n; }, {})));
      await sleep(50);
    }
  };
  /** Requests since `from` (a log length), without the polls: {name: number}. */
  w.names = (from = 0, polls = false) => { const n = {}; for (const r of w.log.slice(from)) if (polls || !r.poll) n[r.name] = (n[r.name] || 0) + 1; return Object.fromEntries(Object.entries(n).sort()); };
  w.count = (re, from = 0) => w.log.slice(from).filter((r) => re.test(r.name) || re.test(r.url)).length;
  const cpu = async () => Object.fromEntries((await cdp.send("Performance.getMetrics")).metrics.map((m) => [m.name, m.value]));
  /** The page's JavaScript heap in MiB, after a collection. */
  w.heap = async () => { await cdp.send("HeapProfiler.collectGarbage"); return (await cpu()).JSHeapUsedSize / 2 ** 20; };

  /**
   * One action of the user: do(), then wait until the page is quiet. Times start at the first click, key or wheel
   * that the page got (or at the start of do() when there was none).
   * x: root (a selector: only changes in there count as painted), until (a function in the page: the time of the
   * first frame in which it is true), arg (for until), frames (also record the frames), quiet (options, or false).
   * -> {t0 the start on the page's clock, last_ms last change painted, free_ms the same or the end of the last long task (a page that hangs), until_ms, requests, api, sent, not_modified, bytes, cancelled, slow, script_ms, layout_ms,
   *     task_ms, long_ms longest task, blocked_ms (time over 50 ms in long tasks), server_ms, names}
   */
  w.act = async (name, fn, x = {}) => {
    const from = w.log.length, a = await cpu(), s0 = serverCpu();
    await page.evaluate(([r, f]) => window.__web.arm(r, f), [x.root || null, !!x.frames]);
    let seen = null;
    if (x.until) { const h = await page.evaluateHandle(`({f: ${x.until}})`); seen = page.evaluate(([h, a]) => window.__web.watch(h.f, a), [h, x.arg ?? null]); seen.catch(() => {}); }
    const wall = Date.now(), extra = await fn();
    const until = seen && (await seen);
    if (x.quiet !== false) await w.quiet(x.quiet);
    note(`${name}: ${Date.now() - wall} ms, ${w.log.length - from} requests, server ${serverCpu() - s0} ms`);
    const r = await page.evaluate(() => { const W = window.__web; W.on = false; return { t0: W.t0 ?? W.armed, last: W.last, long: W.long, frames: W.frames, n: W.n }; });
    const b = await cpu(), log = w.log.slice(from), ms = (k) => (b[k] - a[k]) * 1000;
    const out = { name, t0: r.t0, last_ms: r.last ? r.last - r.t0 : 0, free_ms: Math.max(0, r.last - r.t0, ...r.long.map((l) => l[0] + l[1] - r.t0)), ...(seen ? { until_ms: until - r.t0 } : {}), ...tally(log), script_ms: ms("ScriptDuration"), layout_ms: ms("LayoutDuration") + ms("RecalcStyleDuration"), task_ms: ms("TaskDuration"),
      long_ms: Math.max(0, ...r.long.map((l) => l[1])), blocked_ms: sum(r.long.map((l) => Math.max(0, l[1] - 50))), changes: r.n, server_ms: serverCpu() - s0, names: w.names(from), extra };
    if (x.frames) { const f = r.frames.slice(1); Object.assign(out, { frames: f.length, frame_max_ms: Math.max(0, ...f), frames_over50: f.filter((q) => q > 50).length }); }
    return out;
  };

  /** Load the app and wait for the first thumbnail and for quiet; act()'s numbers of the load. */
  w.goto = async (path = "/", { ready = ".thumbnail-img", quiet } = {}) => {
    const from = w.log.length, t = Date.now(), s0 = serverCpu(); await page.goto(path); if (ready) await page.locator(ready).first().waitFor({ timeout: 120000 });
    const ready_ms = Date.now() - t; await w.quiet(quiet); const log = w.log.slice(from); note(`goto ${path}: ready ${ready_ms} ms, quiet ${Date.now() - t} ms, ${log.length} requests, server ${serverCpu() - s0} ms`);
    return { ready_ms, quiet_ms: Date.now() - t, ...tally(log), server_ms: serverCpu() - s0, names: w.names(from) };
  };
  /** The ids of the pictures on screen, in order. */
  w.ids = () => page.locator(".thumbnail-img").evaluateAll((l) => l.map((i) => Number(i.src.match(/thumbnails\/(\d+)\./)?.[1])));
  w.card = (n) => page.locator(".thumbnail-card").nth(n);
  /** Scroll the grid to fixed places (in screens) and wait for quiet at each: the same requests in every run. */
  w.scroll = async (places) => { for (const p of places) { await page.locator(".grid-scroll-wrapper").evaluate((e, p) => { e.scrollTop = Math.round(p * e.clientHeight); }, p); await w.quiet(); } };
  /** Select the first n cards, and only these, with Ctrl+click (n = "all": the whole view with Ctrl+A). */
  w.select = async (n) => {
    await w.card(0).click();
    if (n === "all") await page.keyboard.press("ControlOrMeta+a");
    else for (let i = 1; i < n; i++) await w.card(i).click({ modifiers: ["ControlOrMeta"] });
    return page.locator(".selection-ctx-bar .selection-count").first().textContent();
  };
  w.text = (sel) => page.locator(sel).first().evaluate((e) => e.innerText.replace(/\s+/g, " ").trim());
  /** A picture of the page for the author of the bench: only when WEB_SHOTS names a folder. */
  w.shot = async (name) => { if (process.env.WEB_SHOTS) { mkdirSync(process.env.WEB_SHOTS, { recursive: true }); await page.screenshot({ path: `${process.env.WEB_SHOTS}/${name}.png` }); } };
  w.close = async () => { await ctx.close(); await browser?.close(); };
  opened.push(w); return w;
}
const opened = [];

/** For until: the grid is filled from top to bottom and every thumbnail on screen is loaded. arg = the least scrollTop that is waited for, or null. */
export const FILLED = (top) => {
  const g = document.querySelector(".grid-scroll-wrapper"), b = g?.getBoundingClientRect(), no = (why) => { window.__web.why = why; return false; };
  if (!g) return no("no grid");
  if (top !== null && g.scrollTop < top) return no(["scrollTop", g.scrollTop, top]);
  const l = [...g.querySelectorAll(".image-card")].map((c) => [c, c.getBoundingClientRect()]).filter(([, r]) => r.bottom > b.top + 2 && r.top < b.bottom - 2);
  if (!l.length || Math.max(...l.map(([, r]) => r.bottom)) < b.bottom - 60) return no(["cards", l.length]);
  const open = l.filter(([c]) => { const i = c.querySelector(".thumbnail-img"); return !(i?.complete && i.naturalWidth > 0); });
  return open.length ? no(["not loaded", open.length, l.length, open[0][0].outerHTML.slice(0, 600)]) : true;
};
/** Turn the mouse wheel over the grid n times by 700 pixels, one every 60 ms: use it with until: FILLED, arg: n * 700 - 300. */
export const wheel = async (w, n) => { const b = await w.page.locator(".grid-scroll-wrapper").boundingBox(); await w.page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); for (let i = 0; i < n; i++) { await w.page.mouse.wheel(0, 700); await sleep(60); } };

/**
 * A server in front of the real one, for a slow or changed answer. The browser opens .base instead of the server.
 * delay(url, method) -> ms before the request goes on to the server; headers(h, url) may change the headers of an answer.
 */
export async function proxy({ delay = () => 0, headers = () => {} } = {}) {
  const to = new URL(arg.base), agent = new http.Agent({ keepAlive: true, maxSockets: 64 });
  const s = http.createServer(async (q, a) => {
    let gone = false; a.on("close", () => { gone = true; up?.destroy(); }); let up;
    const wait = delay(q.url, q.method); if (wait) { q.pause(); await sleep(wait); if (gone) return; }
    up = http.request({ host: to.hostname, port: to.port, method: q.method, path: q.url, headers: q.headers, agent }, (r) => { const h = { ...r.headers }; headers(h, q.url); a.writeHead(r.statusCode, h); r.pipe(a); });
    up.on("error", () => a.destroy()); q.pipe(up);
  });
  s.on("upgrade", (q, sock, head) => {
    const c = net.connect(to.port, to.hostname, () => { c.write(`${q.method} ${q.url} HTTP/1.1\r\n` + Object.entries(q.headers).map(([k, v]) => `${k}: ${v}\r\n`).join("") + "\r\n"); c.write(head); sock.pipe(c); c.pipe(sock); });
    c.on("error", () => sock.destroy()); sock.on("error", () => c.destroy());
  });
  await new Promise((r) => s.listen(0, "127.0.0.1", r));
  return { base: `http://127.0.0.1:${s.address().port}`, close: () => { s.closeAllConnections(); s.close(); agent.destroy(); } };
}

/** Run the bench body; its result ({metric: value, _check, _notes}) is what web(ctx, …) returns. */
export async function main(body) {
  try {
    const r = await body();
    const errors = opened.flatMap((w) => w.errors); if (errors.length) (r._notes ||= {}).page_errors = errors.slice(0, 5);
    for (const w of opened) await w.close().catch(() => {});
    process.stdout.write("\n" + JSON.stringify(r) + "\n", () => process.exit(0));
  } catch (e) {
    console.error(e?.stack || String(e));
    for (const w of opened) { console.error("open requests:", w.log.filter((r) => r.state === "open").slice(0, 8).map((r) => r.name), "page errors:", w.errors.slice(0, 5)); if (arg.fail) await w.page.screenshot({ path: arg.fail }).catch(() => {}); }
    process.exit(1);
  }
}
