// Counts, not times: what the page does while the grid is scrolled, develop against the new branch, and develop a second time to see what differs by chance.
// step = one turn of the wheel (700 px) and then quiet, ten in a row: nothing can overtake anything. fast = ten turns, one every 60 ms, as in b/xgrid2.mjs.
// First with no card ever focused (plain), then after a click on a card (focused), because the new branch follows the focused card.
import { writeFileSync } from "node:fs";
import { front } from "./xgrid2_front.mjs";
import { open, main, arg, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const prepare = () => {
  const N = (window.__n = { draws: 0, add: 0, del: 0, cards: 0, gone: 0, attr: 0, reads: 0, listen: 0, unlisten: 0 });
  const isCard = (n) => (n.classList.contains("image-card") ? 1 : 0), all = (n) => 1 + n.querySelectorAll("*").length;
  new MutationObserver((l) => { for (const m of l) {
    if (m.type !== "childList") { N.attr++; continue; }
    for (const n of m.addedNodes) if (n.nodeType === 1) { N.add += all(n); N.cards += isCard(n); }
    for (const n of m.removedNodes) if (n.nodeType === 1) { N.del += all(n); N.gone += isCard(n); } } }).observe(document.documentElement, { childList: true, subtree: true, attributes: true });
  for (const [proto, names] of [[Element.prototype, ["clientWidth", "clientHeight", "scrollTop", "scrollHeight"]], [HTMLElement.prototype, ["offsetWidth", "offsetHeight", "offsetTop", "offsetLeft"]]])
    for (const k of names) { const d = Object.getOwnPropertyDescriptor(proto, k); Object.defineProperty(proto, k, { ...d, get() { N.reads++; return d.get.call(this); } }); }
  const box = Element.prototype.getBoundingClientRect; Element.prototype.getBoundingClientRect = function () { N.reads++; return box.call(this); };
  for (const [k, c] of [["addEventListener", "listen"], ["removeEventListener", "unlisten"]]) { const f = EventTarget.prototype[k]; EventTarget.prototype[k] = function (...a) { N[c]++; return f.apply(this, a); }; }
  const find = (n) => {
    if (!n || typeof n !== "object") return null;
    if (n.component) return n.component.exposed?.refreshThumbnailUrls ? n.component : find(n.component.subTree);
    for (const c of n.suspense ? [n.suspense.activeBranch] : Array.isArray(n.children) ? n.children : []) { const i = find(c); if (i) return i; }
    return null;
  };
  const grid = find(document.querySelector("#app")._vnode), draw = grid.render;
  grid.render = function (...a) { N.draws++; return draw.apply(this, a); };
};

main(async () => {
  const W = {}, got = {}, seen = {};
  for (const [name, arm] of Object.entries({ develop: "develop", new: "xgrid2", again: "develop" })) {
    const w = (W[name] = await open({ base: await front(arm), user: { sort: "DATE", descending: true } })); got[name] = {}; seen[name] = {};
    await w.goto("/"); await w.page.evaluate(prepare);
    // One scroll first: develop takes the height of a row from the first one, and the two arms have to show the same pictures.
    await wheel(w, 2); await w.quiet(); await top(w);
    await resort(w);
  }
  // The order turns round and back: no thumbnail counts as loaded any more, as for the first scroll of b/xgrid2.mjs.
  async function resort(w) { for (const down of [false, true]) { await w.page.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`); await w.quiet(); } }
  async function top(w) { await w.page.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); }
  const order = (w) => w.page.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => c.dataset.pictureId).join());
  const count = async (n, name, fn, x) => {
    const w = W[n];
    await w.page.evaluate(() => { for (const k in window.__n) window.__n[k] = 0; });
    await w.cdp.send("Profiler.enable"); await w.cdp.send("Profiler.startPreciseCoverage", { callCount: true, detailed: false }); await w.cdp.send("Profiler.takePreciseCoverage");
    await w.browser.startTracing(w.page, { categories: ["devtools.timeline"] });
    const a = await w.act(name, () => fn(w), x), ev = JSON.parse((await w.browser.stopTracing()).toString()).traceEvents;
    const { result } = await w.cdp.send("Profiler.takePreciseCoverage"); await w.cdp.send("Profiler.stopPreciseCoverage"); await w.cdp.send("Profiler.disable");
    const d = await w.page.evaluate(() => ({ ...window.__n }));
    const s = ev.filter((e) => e.name === "UpdateLayoutTree"), l = ev.filter((e) => e.name === "Layout" && e.args?.beginData);
    let calls = 0; for (const f of result) if (f.url.includes("/assets/")) for (const q of f.functions) calls += q.ranges[0].count;
    const batches = Object.entries(a.names).filter(([k]) => /^POST .*thumbnails/.test(k)).reduce((t, [, v]) => t + v, 0);
    (got[n][name] ||= []).push({ ...d, style_passes: s.length, styled: s.reduce((t, e) => t + (e.args.elementCount || 0), 0), layouts: l.length, laid: l.reduce((t, e) => t + (e.args.beginData.dirtyObjects || 0), 0), kcalls: Math.round(calls / 1000), requests: a.requests, batches, task_ms: Math.round(a.task_ms) });
    (seen[n][name] ||= []).push(await order(w));
  };
  let turn = 0;
  const each = async (fn) => { const names = Object.keys(W); for (let k = turn++ % names.length; k > 0; k--) names.push(names.shift()); for (const n of names) await fn(n); };
  for (const kind of ["plain", "focused"]) {
    if (kind === "focused") for (const w of Object.values(W)) { await w.card(3).click(); await w.quiet(); await w.page.keyboard.press("Escape"); await w.quiet(); }
    for (let r = 0; r < arg.rounds; r++) {
      await each(async (n) => { await resort(W[n]); for (let i = 0; i < 10; i++) await count(n, `step ${kind}`, (w) => wheel(w, 1)); await top(W[n]); });
      for (const range of ["fresh", "loaded"]) await each(async (n) => { if (range === "fresh") await resort(W[n]); await count(n, `fast ${range} ${kind}`, (w) => wheel(w, 10), { until: FILLED, arg: 6700 }); await top(W[n]); });
      writeFileSync(arg.out, JSON.stringify({ got, same: Object.fromEntries(Object.keys(seen.new).map((k) => [k, [seen.new, seen.again].map((x) => x[k].filter((v, i) => v === seen.develop[k][i]).length + "/" + x[k].length)])) }));
    }
  }
  return { rounds: arg.rounds, _check: 0 };
});
