// Counts instead of times, for a machine that is too busy to time anything: what the page has to do for each action, develop against the new branch.
// nodes = elements added + removed, cards = card elements added, styled = elements whose style was worked out, laid = objects in the layout passes, calls = calls of functions of the app.
import { writeFileSync } from "node:fs";
import { front } from "./xgrid2_front.mjs";
import { open, main, arg, sleep, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const watchNodes = () => { const L = (window.__n = { add: 0, del: 0, cards: 0, attr: 0 }); (L.mo = new MutationObserver((l) => { for (const m of l) {
  if (m.type !== "childList") { L.attr++; continue; }
  for (const n of m.addedNodes) if (n.nodeType === 1) { L.add += 1 + n.querySelectorAll("*").length; L.cards += n.classList.contains("image-card") ? 1 : 0; }
  for (const n of m.removedNodes) if (n.nodeType === 1) L.del += 1 + n.querySelectorAll("*").length; } })).observe(document.documentElement, { childList: true, subtree: true, attributes: true }); };

main(async () => {
  const W = {}, got = {};
  for (const [name, arm] of Object.entries({ develop: "develop", new: "xgrid2", again: "develop" })) { W[name] = await open({ base: await front(arm), user: { sort: "DATE", descending: true } }); await W[name].goto("/"); got[name] = {}; }
  const order = (w) => w.page.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
  const badge = (w, id) => w.page.locator(`.image-card[data-picture-id="${id}"] [data-testid="stack-badge"]`);
  const leads = (await W.develop.page.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))).slice(0, 3);
  let warm = true, turn = 0;
  const each = async (name, fn, { before, after, x } = {}) => {
    const names = Object.keys(W); for (let k = turn++ % names.length; k > 0; k--) names.push(names.shift());
    for (const n of names) { const w = W[n], from = w.log.length;
      await before?.(w); if (warm) { await w.act(name, () => fn(w), x); await after?.(w); continue; }
      await w.page.evaluate(watchNodes); await w.cdp.send("Profiler.enable"); await w.cdp.send("Profiler.startPreciseCoverage", { callCount: true, detailed: false }); await w.cdp.send("Profiler.takePreciseCoverage");
      await w.browser.startTracing(w.page, { categories: ["devtools.timeline"] });
      const a = await w.act(name, () => fn(w), x), ev = JSON.parse((await w.browser.stopTracing()).toString()).traceEvents;
      const { result } = await w.cdp.send("Profiler.takePreciseCoverage"); await w.cdp.send("Profiler.stopPreciseCoverage"); await w.cdp.send("Profiler.disable");
      const d = await w.page.evaluate(() => { const { add, del, cards, attr, mo } = window.__n; mo.disconnect(); return { add, del, cards, attr }; });
      const s = ev.filter((e) => e.name === "UpdateLayoutTree"), l = ev.filter((e) => e.name === "Layout" && e.args?.beginData);
      let calls = 0; for (const f of result) if (f.url.includes("/assets/")) for (const q of f.functions) calls += q.ranges[0].count;
      (got[n][name] ||= []).push({ nodes: d.add + d.del, cards: d.cards, attr: d.attr, style_passes: s.length, styled: s.reduce((t, e) => t + (e.args.elementCount || 0), 0), layouts: l.length, laid: l.reduce((t, e) => t + (e.args.beginData.dirtyObjects || 0), 0), calls, requests: a.requests, kinds: w.log.slice(from).filter((q) => !q.poll && !q.name.includes('#.webp')).map((q) => q.name.slice(0, 60) + ' ' + q.url.replace(/^.*\/api\/v1/, '').slice(0, 200)), files: w.log.slice(from).filter((q) => !q.poll && q.name.includes('#.webp')).map((q) => [q.url.split('/').pop(), q.cache, q.status, q.bytes]) });
      await after?.(w);
    }
  };
  const top = async (w) => { await w.page.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); }, escape = async (w) => { await w.page.keyboard.press("Escape"); await w.quiet(); };
  for (let r = 0; r <= arg.rounds; r++) {
    warm = r === 0; const id = leads[r % 3], hover = async (w) => { await badge(w, id).hover(); await w.quiet(); };
    await each("open", (w) => badge(w, id).click(), { before: hover }); await each("close", (w) => badge(w, id).click(), { before: hover, after: top });
    for (const down of [false, true]) await each("sort", (w) => w.page.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`));
    await each("scroll", (w) => wheel(w, 10), { x: { until: FILLED, arg: 6700 }, after: top });
    await each("keys", async (w) => { for (const k of ["Right", "Right", "Right", "Down", "Down", "Left", "Up", "Up", "Left", "Left"]) { await w.page.keyboard.press("Arrow" + k); await w.quiet({ ms: 200 }); } }, { before: async (w) => { await w.card(0).click(); await w.quiet(); }, after: escape });
    await each("pointer", async (w) => { for (const i of leads) { await badge(w, i).hover(); await w.quiet({ ms: 900 }); } const b = await w.page.locator(GRID).boundingBox(); await w.page.mouse.move(b.x + 3, b.y + b.height - 3); await w.page.mouse.down(); await w.page.mouse.up(); });
    await each("select", async (w) => { await w.select(6); await w.card(20).click({ modifiers: ["Shift"] }); }, { after: async (w) => { await escape(w); await top(w); } });
    await each("viewer", (w) => w.card(1 + (r % 3)).dblclick(), { x: { root: ".lightbox" }, after: async (w) => { await w.page.keyboard.press("Escape"); await w.page.locator(".lightbox").first().waitFor({ state: "hidden" }); await w.quiet(); } });
    writeFileSync(arg.out, JSON.stringify(got));
  }
  return { rounds: arg.rounds, _check: 0 };
});
