// See xstartfiles.py. A real browser opens the app with an empty cache, then three times with the cache it has.
import { open, main, arg, sleep, median } from "./web_lib.mjs";
import { readFileSync, readdirSync } from "node:fs";

const { latency, mbit, away, look } = arg.case, FOLDER = arg.tmp + "/browser";
const start = async () => {
  const w = await open({ persistent: FOLDER, net: latency || mbit ? { latency, mbit } : null, host: away || latency || mbit ? "pixlstash.test" : undefined });
  await w.ctx.addInitScript(() => document.addEventListener("load", (e) => { if (!window.__shown && e.target?.classList?.contains("thumbnail-img")) window.__shown = performance.now(); }, true));
  return w;
};

/** The processes of this browser: {pid: {cpu ms, page: is it a page's process, mib of its own memory}}. */
const processes = () => {
  const all = {};
  for (const pid of readdirSync("/proc").filter((n) => /^\d+$/.test(n))) {
    try {
      const st = readFileSync(`/proc/${pid}/stat`, "utf8").split(") ").pop().split(" "), cmd = readFileSync(`/proc/${pid}/cmdline`, "utf8");
      all[pid] = { up: st[1], cmd, cpu: (Number(st[11]) + Number(st[12])) * 10, page: cmd.includes("--type=renderer"), mib: Number(/RssAnon:\s+(\d+)/.exec(readFileSync(`/proc/${pid}/status`, "utf8"))?.[1] || 0) / 1024 };
    } catch { /* the process ended while its files were read */ }
  }
  const ours = (p) => { for (let i = 0; all[p] && i < 9; p = all[p].up, i++) if (all[p].cmd.includes("--user-data-dir=" + FOLDER)) return true; return false; };
  return Object.fromEntries(Object.entries(all).filter(([p]) => ours(p)));
};

/** Elements that Vue did not know: a tag without a registered component stays in the page under its own name. */
const unknown = () => [...new Set([...document.querySelectorAll("*")].map((e) => e.localName).filter((n) => n.startsWith("v-")))].sort();
const MENU = ".gb-sort-panel", NAV = ".app-dialog .settings-nav", GEAR = ".bar-btn:has(.mdi-cog-outline)";
const failed = (w) => w.log.filter((r) => /\/assets\//.test(r.url) && (r.state === "failed" || r.status >= 400)).length;

async function visit(clicks) {
  const w = await start(), p0 = processes(), g = await w.goto("/"), p1 = processes();
  const m = Object.fromEntries((await w.cdp.send("Performance.getMetrics")).metrics.map((x) => [x.name, x.value * 1000]));
  const r = await w.page.evaluate(() => {
    const l = performance.getEntriesByType("resource"), big = l.filter((e) => /\/assets\//.test(e.name)).sort((a, b) => b.decodedBodySize - a.decodedBodySize).slice(0, 2);
    return { files: Math.max(...big.map((e) => e.responseEnd)), paint: performance.getEntriesByName("first-contentful-paint")[0].startTime, open: window.__shown, first_api: Math.min(...l.filter((e) => /\/api\/v1\//.test(e.name)).map((e) => e.startTime)), elements: document.querySelectorAll("*").length };
  });
  if (!r.open) throw new Error("no picture was loaded");
  Object.assign(r, { script: m.ScriptDuration, style: m.RecalcStyleDuration + m.LayoutDuration, task: m.TaskDuration, quiet: g.quiet_ms, requests: g.requests, page: Object.values(p1).reduce((n, p) => n + (p.page ? p.mib : 0), 0),
    browser_cpu: Object.entries(p1).reduce((n, [k, p]) => n + p.cpu - (p0[k]?.cpu || 0), 0), heap: await w.heap(), failed: failed(w), unknown: await w.page.evaluate(unknown) });
  if (clicks) {
    r.ids = await w.ids();
    r.menu = (await w.act("menu", () => w.page.locator(".bar-split-menu").first().click(), { until: `() => document.querySelector("${MENU}")?.getBoundingClientRect().width > 0` })).until_ms;
    r.menu_text = await w.text(MENU); await w.page.keyboard.press("Escape"); await w.page.locator(MENU).waitFor({ state: "hidden" }); await w.quiet();
    r.settings = (await w.act("settings", () => w.page.locator(GEAR).first().click(), { until: `() => document.querySelector("${NAV}")?.getBoundingClientRect().width > 0` })).until_ms;
    r.settings_text = await w.text(NAV); r.unknown = [...r.unknown, ...(await w.page.evaluate(unknown))];
  }
  await w.close(); await sleep(300);
  return r;
}

/** Computed style of the first element of every tag and class list: {signature: two characters per property}. */
const style = () => {
  const h = (s) => { let x = 5381; for (let i = 0; i < s.length; i++) x = ((x * 33) ^ s.charCodeAt(i)) >>> 0; return (x % 1296).toString(36).padStart(2, "0"); };
  const by = {};
  for (const e of document.querySelectorAll("body, body *")) {
    const k = e.localName + "." + [...e.classList].sort().join("."); if (by[k]) continue;
    const c = getComputedStyle(e); let s = ""; for (const p of c) s += h(c.getPropertyValue(p)); by[k] = s;
  }
  return { by, props: [...getComputedStyle(document.body)] };
};

/** What the page's main thread did, from a trace: [name, ms from the start of the visit, ms], and sums per name before the first paint and in all. */
async function trace(w) {
  const got = []; w.cdp.on("Tracing.dataCollected", (e) => { for (const x of e.value) got.push(x); });
  await w.cdp.send("Tracing.start", { transferMode: "ReportEvents", traceConfig: { includedCategories: ["devtools.timeline", "v8", "loading", "blink.user_timing", "disabled-by-default-v8.compile", "__metadata"] } });
  await w.goto("/"); const done = new Promise((r) => w.cdp.once("Tracing.tracingComplete", r)); await w.cdp.send("Tracing.end"); await done;
  const mains = new Set(got.filter((e) => e.name === "thread_name" && e.args.name === "CrRendererMain").map((e) => e.pid + ":" + e.tid));
  const t0 = got.filter((e) => e.name === "navigationStart" && /^http/.test(e.args?.data?.documentLoaderURL || "")).pop()?.ts ?? Math.min(...got.filter((e) => e.ts).map((e) => e.ts));
  const paint = got.filter((e) => e.name === "firstContentfulPaint" && e.ts >= t0).shift()?.ts, r = (x) => Math.round(x / 100) / 10;
  const add = (l) => { const n = {}; for (const e of l) { const x = (n[e.name] ||= [0, 0, 0]); if (e.ts < paint) x[0] += e.dur; x[1] += e.dur; x[2]++; } return Object.entries(n).sort((a, b) => b[1][1] - a[1][1]).slice(0, 30).map(([k, [a, b, c]]) => [k, r(a), r(b), c]); };
  const done_ = got.filter((e) => e.ph === "X" && e.dur && e.ts >= t0), on = (e) => mains.has(e.pid + ":" + e.tid);
  return { paint: paint && r(paint - t0), events: got.length, main: add(done_.filter(on)), other: add(done_.filter((e) => !on(e))),
    long: done_.filter((e) => on(e) && e.dur > 3000).sort((a, b) => a.ts - b.ts).slice(0, 80).map((e) => [e.name, r(e.ts - t0), r(e.dur), String(e.args?.data?.url || e.args?.fileName || "").split("/").pop().slice(0, 40)]) };
}

async function views() {
  const notes = { style: {}, unknown: {}, skipped: {} }, w0 = await start();
  notes.trace_first = await trace(w0); await w0.close(); await sleep(300);
  const w1 = await start(); notes.trace_later = await trace(w1); await w1.close(); await sleep(300);
  const w = await start(), p = w.page;
  const see = async (k) => { const s = await p.evaluate(style); notes.props = s.props; notes.style[k] = s.by; notes.unknown[k] = await p.evaluate(unknown); await w.shot(k.replace(/\W+/g, "_")); };
  const step = async (k, fn) => { try { await fn(); await w.quiet({ max: 40000 }); } catch (e) { notes.skipped[k] = String(e).slice(0, 300); return; } await see(k); };
  for (const path of ["/", "/models", "/workflows", "/insights", "/duplicates", "/studio", "/guide", "/scrapheap", "/inbox", "/moves"]) await step(path, () => p.goto(path));
  await step("home", () => w.goto("/"));
  await step("sort menu", () => p.locator(".bar-split-menu").first().click()); await p.keyboard.press("Escape");
  await step("settings", () => p.locator(GEAR).first().click());
  const tabs = await p.locator(".settings-nav-item").allTextContents();
  for (let i = 0; i < tabs.length; i++) await step("settings " + tabs[i].trim(), () => p.locator(".settings-nav-item").nth(i).click());
  await p.keyboard.press("Escape");
  await step("again home", () => w.goto("/")); await step("lightbox", () => w.card(3).dblclick());
  notes.tabs = tabs;
  const all = [...new Set(Object.values(notes.unknown).flat())];
  return { unknown_tags: all.length, _check: [all, Object.keys(notes.style), Object.keys(notes.skipped)], _notes: notes };
}

main(async () => {
  if (look) return views();
  const cold = await visit(false), later = []; for (let i = 0; i < 3; i++) later.push(await visit(true));
  const mid = (k) => median(later.map((v) => v[k])), out = {};
  for (const k of ["files", "paint", "open", "script", "style", "task", "browser_cpu"]) { out[k + "_ms"] = cold[k]; out[`again_${k}_ms`] = mid(k); }
  Object.assign(out, { heap_mib: mid("heap"), page_mib: mid("page"), menu_ms: mid("menu"), settings_ms: mid("settings"), unknown_tags: new Set([cold, ...later].flatMap((v) => v.unknown)).size });
  const { ids, menu_text, settings_text } = later[2];
  return { ...out, _check: [ids, menu_text, settings_text, [cold, ...later].map((v) => v.failed), out.unknown_tags], _notes: { cold, later: later.map(({ ids, menu_text, settings_text, ...v }) => v) } };
});
