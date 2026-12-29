// Four changes of the sort, again and again, with a list of what changed on the page and when. See xgridsort.py.
import { open, main, arg, median, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, all = {}, notes = { acts: [] };
  const keep = (name, value) => (all[name] ||= []).push(value);
  await w.goto("/"); await p.waitForFunction(FILLED, null); await w.quiet();
  await p.evaluate(() => {
    const L = (window.__list = []), name = (e) => e?.nodeType === 1 ? `${e.tagName.toLowerCase()}.${String(e.className?.baseVal ?? e.className).split(/\s+/).slice(0, 3).join(".")}` : `#${e?.nodeName}<${name(e?.parentElement)}`;
    const add = (kind, e, more = "") => { if (L.length < 20000) L.push([Math.round(performance.now()), kind, name(e), more]); };
    new MutationObserver((l) => { for (const m of l) { if (m.type === "childList") { for (const n of m.addedNodes) add("+", n, name(m.target)); for (const n of m.removedNodes) add("-", n, name(m.target)); } else add(m.type === "attributes" ? "@" + m.attributeName : "text", m.target, m.type === "attributes" ? String(m.target.getAttribute(m.attributeName)).slice(-60) : ""); } })
      .observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["src", "hidden", "aria-busy", "aria-pressed", "aria-current"] });
    addEventListener("load", (e) => { if (e.target?.tagName === "IMG") add("load", e.target, e.target.src.split("/").pop().slice(0, 30)); }, true);
  });
  await p.evaluate(() => {
    // Who opens a pop-up layer, and what lies under the pointer at that moment.
    window.__layers = []; const under = () => [...document.querySelectorAll(":hover")].slice(-3).map((e) => `${e.tagName.toLowerCase()}.${String(e.className?.baseVal ?? e.className).split(/\s+/).slice(0, 3).join(".")}`).join(" > ");
    window.__under = under;
    // When a star or a card comes under the pointer or leaves it, and whether the browser still sees it there.
    window.__points = [];
    for (const type of ["mouseenter", "mouseleave"]) document.addEventListener(type, (e) => {
      const el = e.target; if (el?.nodeType !== 1 || !el.matches(".star-slot, .image-card")) return;
      const card = el.closest(".image-card");
      window.__points.push({ t: performance.now(), type: type.slice(5), what: el.matches(".star-slot") ? "star" : "card", id: card?.dataset.pictureId, moving: card?.getAnimations().length ?? 0 });
    }, true);
    for (const name of ["append", "appendChild", "insertBefore"]) {
      const old = Element.prototype[name] === undefined ? Node.prototype : (Object.hasOwn(Element.prototype, name) ? Element.prototype : Node.prototype), fn = old[name];
      old[name] = function (...args) {
        for (const e of args) if (e?.nodeType === 1 && /v-overlay/.test(String(e.className?.baseVal ?? e.className))) window.__layers.push({ t: performance.now(), what: String(e.className).slice(0, 60), text: (e.textContent || "").trim().slice(0, 60), under: under(), stack: new Error().stack.split("\n").slice(2, 9).map((l) => l.trim().replace(/https?:\/\/[^/]+\//, "").slice(0, 90)) });
        return fn.apply(this, args);
      };
    }
  });
  const store = (code) => p.evaluate(`{ const s = ${STORE}.get("sort"); ${code}; }`);
  if (arg.case.held) {
    for (const n of [0, 1, 2, 3]) {
      await w.card(n).dblclick(); await p.waitForFunction(() => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; }); await w.quiet();
      if (n === 3) for (const k of ["1", "2", "3"]) { await p.keyboard.press(k); await w.quiet(); }
      await p.keyboard.press("Escape"); await p.locator(".lightbox").first().waitFor({ state: "hidden" }); await w.quiet();
    }
    await store('s.selectedSort = "SMART_SCORE"'); await w.quiet(); await p.waitForFunction(FILLED, 0); await w.quiet();
    await store('s.selectedSort = "DATE"'); await w.quiet();
  }
  for (let round = 0; round < 3; round++) {
    let n = 0;
    for (const down of [false, true, false, true]) {
      n++;
      await p.evaluate(() => { window.__list.length = 0; window.__layers.length = 0; window.__points.length = 0; });
      const before = await p.evaluate(() => ({ layer: !!document.querySelector('.v-overlay-container'), under: window.__under() }));
      const from = w.log.length, a = await w.act("sort", () => p.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`), { root: GRID, until: FILLED, arg: null });
      if (!round) { keep(`act${n}_free_ms`, a.free_ms); keep(`act${n}_filled_ms`, a.until_ms); keep(`act${n}_task_ms`, a.task_ms); keep(`act${n}_long_ms`, a.long_ms); }
      const got = await p.evaluate((t0) => { const by = {}; for (const [t, ...k] of window.__list) { const key = [Math.round((t - t0) / 10) * 10, ...k.slice(0, 2)].join(" "); by[key] = (by[key] || 0) + 1; } return Object.entries(by); }, a.t0);
      const long = await p.evaluate((t0) => window.__web.long.map(([t, d]) => [Math.round(t - t0), Math.round(d)]), a.t0);
      const log = w.log.slice(from).filter((q) => !q.poll), t0 = log[0]?.t ?? 0;
      const layers = await p.evaluate((t0) => window.__layers.map((l) => ({ ...l, t: Math.round(l.t - t0) })), a.t0);
      const points = await p.evaluate((t0) => window.__points.map((l) => ({ ...l, t: Math.round(l.t - t0) })), a.t0);
      notes.acts.push({ points, before, layers, round, n, free: a.free_ms, last: a.last_ms, tasks: long, shot: a.requests, filled: a.until_ms, long: a.long_ms, got, selected: await p.locator(".image-card .selection-overlay").count(), req: log.map((q) => [q.name, Math.round(q.t - t0), Math.round(q.first - t0), Math.round(q.end - t0)]) });
    }
  }
  return { ...Object.fromEntries(Object.entries(all).map(([k, v]) => [k, median(v)])), _check: {}, _notes: notes };
});
