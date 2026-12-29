// Diagnosis, not a measurement: where the time of open, close, arrow key, viewer and star goes. DIAG=plain,dom,trace,cpu,calls (rounds, in order).
import { open, main, arg, median } from "./web_lib.mjs";
import { writeFileSync, readFileSync } from "node:fs";

const GRID = ".grid-scroll-wrapper", OUT = process.env.DIAG_OUT || "/tmp";
const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };
const ON = (id) => document.querySelector(".image-card-cursor")?.dataset.pictureId === String(id);
const rounds = (process.env.DIAG || "plain,plain,plain,dom,trace").split(","), WHAT = (process.env.DIAG_WHAT || "open,step,close,viewer,star").split(",");

// In the page: every change in the grid with its time; a card element keeps a mark, so a rebuilt card is told from a kept one.
const startLog = (root) => {
  const r = document.querySelector(root), L = (window.__diag = { rows: [], loads: [], frames: [], t0: null, before: [] });
  for (const c of r.querySelectorAll(".image-card")) { c.__was = c.dataset.pictureId; L.before.push(c.dataset.pictureId); }
  for (const i of r.querySelectorAll("img")) i.__was = i.src;
  for (const k of ["pointerdown", "keydown"]) addEventListener(k, (L.on = (e) => { L.t0 ??= e.timeStamp; }), true);
  L.mo = new MutationObserver((l) => {
    const row = { t: performance.now(), add: 0, del: 0, cardsAdd: [], cardsDel: [], attr: {} };
    for (const m of l) {
      if (m.type === "childList") {
        for (const n of m.addedNodes) if (n.nodeType === 1) { row.add += 1 + n.querySelectorAll("*").length; if (n.classList?.contains("image-card")) row.cardsAdd.push(n.dataset.pictureId); }
        for (const n of m.removedNodes) if (n.nodeType === 1) { row.del += 1 + n.querySelectorAll("*").length; if (n.classList?.contains("image-card")) row.cardsDel.push(n.dataset.pictureId); }
      } else { const k = m.type === "attributes" ? m.attributeName + "@" + String(m.target.className?.baseVal ?? m.target.className ?? m.target.tagName).split(" ")[0] : "text"; row.attr[k] = (row.attr[k] || 0) + 1; }
    }
    L.rows.push(row);
  });
  L.mo.observe(document.documentElement, { childList: true, subtree: true, attributes: true, characterData: true });
  L.load = (e) => { if (e.target?.tagName === "IMG") L.loads.push([performance.now(), e.target.closest(".image-card")?.dataset.pictureId || null]); };
  addEventListener("load", L.load, true);
  L.trans = []; for (const k of ["transitionstart", "transitionend", "animationstart", "animationend"]) addEventListener(k, (e) => L.trans.push([Math.round(performance.now()), k, e.propertyName || e.animationName, String(e.target.className?.baseVal ?? e.target.className).slice(0, 40)]), true);
  L.go = true; const f = () => { L.frames.push(performance.now()); if (L.go) requestAnimationFrame(f); }; requestAnimationFrame(f);
};
const stopLog = (root) => {
  const L = window.__diag, r = document.querySelector(root), z = L.t0 ?? 0; L.go = false; L.mo.disconnect(); removeEventListener("load", L.load, true);
  const cards = [...r.querySelectorAll(".image-card")], before = new Set(L.before), n = (t) => Math.round(t - z);
  return {
    cards_before: before.size, cards_after: cards.length, shown_before_and_after: cards.filter((c) => before.has(c.dataset.pictureId)).length,
    kept_elements: cards.filter((c) => c.__was === c.dataset.pictureId).length, rebuilt: cards.filter((c) => before.has(c.dataset.pictureId) && c.__was !== c.dataset.pictureId).length,
    batches: L.rows.map((q) => ({ t: n(q.t), add: q.add, del: q.del, cards_add: q.cardsAdd.length, cards_new: q.cardsAdd.filter((i) => !before.has(i)).length, cards_del: q.cardsDel.length, attr: Object.fromEntries(Object.entries(q.attr).sort((a, b) => b[1] - a[1]).slice(0, 7)) })),
    loads: L.loads.length, loads_of_old_cards: L.loads.filter(([, i]) => before.has(i)).length, first_load: L.loads.length ? n(L.loads[0][0]) : null, last_load: L.loads.length ? n(L.loads.at(-1)[0]) : null,
    transitions: L.trans.map((q) => [q[0] - Math.round(z), ...q.slice(1)]).slice(0, 12), transition_events: L.trans.length,
    frames_over30: L.frames.slice(1).map((t, k) => [n(L.frames[k]), Math.round(t - L.frames[k])]).filter((q) => q[1] > 30).slice(0, 12),
  };
};

/** Self time per kind of event on the page's main thread, from the click to `end` ms after it. */
function readTrace(buf, end) {
  const ev = JSON.parse(buf).traceEvents, main = ev.find((e) => e.name === "thread_name" && e.args.name === "CrRendererMain" && ev.some((q) => q.pid === e.pid && q.tid === e.tid && q.name === "EventDispatch"));
  const on = ev.filter((e) => e.pid === main.pid && e.tid === main.tid && e.ph === "X").sort((a, b) => a.ts - b.ts || b.dur - a.dur);
  const t0 = on.find((e) => e.name === "EventDispatch" && ["pointerdown", "mousedown", "keydown"].includes(e.args.data.type)).ts, stop = t0 + end * 1000;
  const self = {}, count = {}, st = [];
  const pop = (upto) => { while (st.length && st.at(-1).end <= upto) { const e = st.pop(); self[e.name] = (self[e.name] || 0) + Math.max(0, e.dur - e.kids); count[e.name] = (count[e.name] || 0) + 1; } };
  const big = [];
  for (const e of on) {
    if (e.ts < t0 || e.ts > stop) continue; pop(e.ts);
    if (st.length) st.at(-1).kids += e.dur;
    st.push({ name: e.name === "EventDispatch" ? "EventDispatch:" + e.args.data.type : e.name, end: e.ts + (e.dur || 0), dur: e.dur || 0, kids: 0 });
    if ((e.dur || 0) > 4000 && /EventDispatch|FunctionCall|FireAnimationFrame|TimerFire|RunMicrotasks|UpdateLayoutTree|^Layout$|PrePaint|^Paint$|Layerize|Commit|GC|HitTest|v8.callFunction/.test(e.name)) big.push([Math.round((e.ts - t0) / 100) / 10, Math.round(e.dur / 100) / 10, e.name, e.args?.data?.type || e.args?.data?.functionName || e.args?.elementCount || e.args?.beginData?.dirtyObjects || ""]);
  }
  pop(Infinity);
  const paints = ev.filter((e) => e.pid === main.pid && /^(firstPaint|DrawFrame|Commit)$/.test(e.name) && e.ts > t0 && e.ts < stop + 2e5).map((e) => [e.name, Math.round((e.ts - t0) / 100) / 10]).slice(0, 14);
  const other = {}; for (const e of ev) if (e.ph === "X" && !(e.pid === main.pid && e.tid === main.tid) && e.ts >= t0 && e.ts <= stop && /Decode|RasterTask|ImageUpload/.test(e.name)) { other[e.name] = (other[e.name] || 0) + e.dur / 1000; other[e.name + " n"] = (other[e.name + " n"] || 0) + 1; }
  const group = { script: 0, style: 0, layout: 0, paint: 0, gc: 0, other: 0 };
  for (const [k, v] of Object.entries(self)) group[/GC/.test(k) ? "gc" : /UpdateLayoutTree|RecalcStyle|StyleRecalc/.test(k) ? "style" : /^Layout$|IntersectionObserver|HitTest/.test(k) ? "layout" : /Paint|Layerize|Commit|UpdateLayer|Composite/.test(k) ? "paint" : /EventDispatch|FunctionCall|Timer|Animation|Microtask|v8|V8|Evaluate/.test(k) ? "script" : "other"] += v / 1000;
  return { group: Object.fromEntries(Object.entries(group).map(([k, v]) => [k, Math.round(v * 10) / 10])), self: Object.fromEntries(Object.entries(self).sort((a, b) => b[1] - a[1]).slice(0, 14).map(([k, v]) => [k, [Math.round(v / 100) / 10, count[k]]])), big: big.slice(0, 40), paints, other: Object.fromEntries(Object.entries(other).map(([k, v]) => [k, Math.round(v * 10) / 10])) };
}

/** Time per function, own and with what it calls. */
function readCpu({ nodes, samples, timeDeltas }) {
  const by = new Map(nodes.map((n) => [n.id, n])), dad = new Map(); for (const n of nodes) for (const c of n.children || []) dad.set(c, n.id);
  const self = {}, incl = {}, name = (n) => `${n.callFrame.functionName || "(anonymous)"} ${n.callFrame.url.split("/").pop().replace(/-[\w-]{8}\.js/, "")}:${n.callFrame.lineNumber + 1}`;
  samples.forEach((s, k) => { const d = timeDeltas[k] / 1000; let n = by.get(s); self[name(n)] = (self[name(n)] || 0) + d; const seen = new Set(); for (; n; n = by.get(dad.get(n.id))) { const q = name(n); if (!seen.has(q)) { seen.add(q); incl[q] = (incl[q] || 0) + d; } } });
  const top = (o, n) => Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, n).map(([k, v]) => [Math.round(v * 10) / 10, k]);
  return { self: top(self, 45), incl: top(incl, 90) };
}

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, res = {};
  const card = (id) => p.locator(`.image-card[data-picture-id="${id}"]`), badge = (id) => card(id).locator('[data-testid="stack-badge"]');
  const act = async (mode, name, fn, x) => {
    if (!WHAT.includes(name)) mode = "plain";
    if (mode === "dom") await p.evaluate(startLog, x.log || GRID);
    if (mode === "trace") await w.browser.startTracing(p, { categories: ["devtools.timeline", "disabled-by-default-devtools.timeline", "disabled-by-default-devtools.timeline.frame", "blink.user_timing", "v8", "disabled-by-default-v8.gc", "toplevel", "cc"] });
    if (mode === "cpu") { await w.cdp.send("Profiler.enable"); await w.cdp.send("Profiler.setSamplingInterval", { interval: 100 }); await w.cdp.send("Profiler.start"); }
    if (mode === "calls") { await w.cdp.send("Profiler.enable"); await w.cdp.send("Profiler.startPreciseCoverage", { callCount: true, detailed: false }); await w.cdp.send("Profiler.takePreciseCoverage"); }
    const a = await w.act(name, fn, x);
    const row = { free: Math.round(a.free_ms), last: Math.round(a.last_ms), until: Math.round(a.until_ms ?? 0), long: Math.round(a.long_ms), script: Math.round(a.script_ms), layout: Math.round(a.layout_ms), task: Math.round(a.task_ms), requests: a.requests, names: a.names };
    if (mode === "dom") row.dom = await p.evaluate(stopLog, x.log || GRID);
    if (mode === "trace") { const b = await w.browser.stopTracing(); writeFileSync(`${OUT}/trace-${name}-${(res[name + ":trace"] || []).length}.json`, b); row.trace = readTrace(b.toString(), a.until_ms && !x.root ? a.until_ms : a.free_ms); }
    if (mode === "cpu") { const { profile } = await w.cdp.send("Profiler.stop"); writeFileSync(`${OUT}/cpu-${name}.cpuprofile`, JSON.stringify(profile)); row.cpu = readCpu(profile); }
    if (mode === "calls") { const { result } = await w.cdp.send("Profiler.takePreciseCoverage"); await w.cdp.send("Profiler.stopPreciseCoverage");
      const n = []; for (const s of result) { for (const f of s.functions) { const c = f.ranges[0].count; if (c > 20) n.push([c, f.functionName || "(anonymous)", s.url.split("/").pop().replace(/-[\w-]{8}\.js/, "") + "@" + f.ranges[0].startOffset]); } } row.calls = n.sort((x, y) => y[0] - x[0]).slice(0, 130); }
    (res[`${name}:${mode}`] ||= []).push(row); return a;
  };
  for (const mode of rounds) {
    await w.goto("/");
    const leads = (await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))).slice(0, 3);
    for (const [k, id] of leads.entries()) {
      const m = k ? mode : "plain", tag = k ? m : "first"; // the first stack of a visit is only a warm-up
      await badge(id).hover(); await w.quiet();
      const run = tag === "first" ? (n, f, x) => w.act(n, f, x) : (n, f, x) => act(m, n, f, x);
      const before = await p.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
      await run("open", () => badge(id).click(), { root: GRID });
      const now = await p.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId))), next = now[now.indexOf(id) + 1];
      if (before.includes(next)) throw new Error("did not open");
      (res.where ||= []).push([before.length, before.indexOf(id), now.length]);
      await card(id).click(); await w.quiet();
      await run("step", () => p.keyboard.press("ArrowRight"), { until: ON, arg: next });
      await p.keyboard.press("Escape"); await w.quiet(); await badge(id).hover(); await w.quiet();
      await run("close", () => badge(id).click(), { root: GRID });
    }
    await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet();
    if (!WHAT.includes("viewer") && !WHAT.includes("star")) continue;
    for (const n of [0, 1, 2]) {
      const f = () => w.card(n).dblclick(), x = { root: ".lightbox", until: SHOWN, log: "body" };
      if (n) await act(mode, "viewer", f, x); else await w.act("viewer", f, x);
      if (n === 2) for (const k of ["1", "2"]) await act(mode, "star", () => p.keyboard.press(k), { root: ".lightbox", log: "body" });
      await p.keyboard.press("Escape"); await p.locator(".lightbox").first().waitFor({ state: "hidden" }); await w.quiet();
    }
  }
  writeFileSync(`${OUT}/diag.json`, JSON.stringify(res, null, 1));
  const short = {}; for (const [k, l] of Object.entries(res)) if (k !== "where") short[k] = { free: median(l.map((r) => r.free)), until: median(l.map((r) => r.until)), long: median(l.map((r) => r.long)) };
  return { ok: 1, _check: 0, _notes: { short } };
});
