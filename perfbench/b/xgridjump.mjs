// The first jump after the page was loaded: where the grid stands afterwards, and what it cost. See xgridjump.py.
import { open, main, median, sleep, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };

// When the pictures that are in view at the end were all loaded and the grid stood still. The last change of all also counts what follows
// from the pointer, such as the tooltip of a star that comes to lie under it.
const watch = (sel) => { const g = document.querySelector(sel), L = (window.__right = { scroll: 0, img: new Map(), off: [] }), on = (t, f) => { g.addEventListener(t, f, true); L.off.push(() => g.removeEventListener(t, f, true)); };
  on("scroll", (e) => { if (e.target === g) L.scroll = performance.now(); }); on("load", (e) => { const c = e.target.closest?.(".image-card[data-picture-id]"); if (c) L.img.set(c.dataset.pictureId, performance.now()); }); };
const right = (sel) => { const L = window.__right, W = window.__web, g = document.querySelector(sel), b = g.getBoundingClientRect(); for (const f of L.off) f();
  const seen = [...g.querySelectorAll(".image-card[data-picture-id]")].filter((c) => { const r = c.getBoundingClientRect(); return r.bottom > b.top + 2 && r.top < b.bottom - 2; });
  const t = seen.map((c) => L.img.get(c.dataset.pictureId) ?? 0); return { ms: Math.max(L.scroll, ...t) - (W.t0 ?? W.armed), late: t.filter(Boolean).length, seen: seen.length }; };

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, all = {}, notes = {}, check = {};
  const keep = (name, value) => (all[name] ||= []).push(value);
  const sortOf = (v) => p.evaluate(`${STORE}.get("sort").selectedSort = "${v}"`);
  const place = () => p.evaluate((sel) => {
    const g = document.querySelector(sel), b = g.getBoundingClientRect(), id = (c) => Number(c.dataset.pictureId);
    const l = [...g.querySelectorAll(".image-card[data-picture-id]")].map((c) => { const r = c.getBoundingClientRect(); return [id(c), Math.round(r.top - b.top), Math.round(r.height), Number(c.dataset.index ?? -1)]; });
    const seen = l.filter(([, y, h]) => y + h > 2 && y < b.height - 2), a = document.activeElement;
    return { top: Math.round(g.scrollTop), left: Math.round(g.scrollHeight - g.clientHeight - g.scrollTop), view: Math.round(b.height), n: l.length, last: l.at(-1), seen: [seen[0], seen.at(-1), seen.length],
      cards: Object.fromEntries(l.map(([i, y, h]) => [i, [y, h]])), cursor: Number(document.querySelector(".image-card-cursor")?.dataset.pictureId ?? 0),
      focus: a?.classList.contains("image-card") ? id(a) : a?.tagName, sizes: g.scrollHeight };
  }, GRID);
  const load = async () => { const a = await w.goto("/"); await p.waitForFunction(FILLED, null); return a; };
  const settle = async () => { await w.quiet(); await p.waitForFunction(FILLED, null, { timeout: 60000 }).catch(() => {}); await sleep(400); await w.quiet(); return place(); };
  const show = async (n) => { await w.card(n).dblclick(); await p.waitForFunction(SHOWN); await w.quiet(); };
  const leave = async () => { await p.keyboard.press("Escape"); await p.locator(".lightbox").first().waitFor({ state: "hidden" }); };
  // How far a card is from being wholly in view: 0 is right, and 1e6 says that it is not even drawn.
  const off = (at, id) => { const c = at.cards[id]; return c ? Math.max(0, -c[0], c[0] + c[1] - at.view - 12) : 1e6; };
  const brief = (at) => ({ ...at, cards: undefined });
  const timed = async (name, act) => { await p.evaluate(watch, GRID); const a = await w.act(name, act, { root: GRID }), r = await p.evaluate(right, GRID); keep(`${name}_right_ms`, r.ms); (notes.right ||= []).push([name, Math.round(r.ms), r.late, r.seen]); return a; };

  await load(); const first = await place(), fourth = await w.card(3).evaluate((c) => Number(c.closest(".image-card").dataset.pictureId));
  await p.keyboard.press("End"); await settle(); await p.keyboard.press("End"); const end = await settle(), lastId = end.last[0]; notes.bottom = brief(end); // the second End always reaches the real end
  check.last = lastId; check.first = first.seen[0][0];

  for (let i = 0; i < 3; i++) {
    keep("load_ms", (await load()).quiet_ms);
    const e = await timed("end", () => p.keyboard.press("End")), at = await settle();
    keep("end_ms", e.free_ms); keep("end_task_ms", e.task_ms); keep("end_api", e.api); keep("end_off", off(at, lastId)); (notes.end ||= []).push(brief(at));

    keep("load_ms", (await load()).quiet_ms);
    await show(0); await p.keyboard.press("ArrowLeft"); await p.waitForFunction(SHOWN); await w.quiet();
    const l = await timed("leave", leave), back = await settle();
    keep("leave_ms", l.free_ms); keep("leave_task_ms", l.task_ms); keep("leave_api", l.api); keep("leave_off", off(back, back.cursor || lastId)); (notes.leave ||= []).push({ ...brief(back), wanted: lastId });

    keep("load_ms", (await load()).quiet_ms);
    await show(3); await leave(); const was = await settle();
    const s = await timed("sort", () => sortOf("SMART_SCORE")), sorted = await settle();
    keep("sort_ms", s.free_ms); keep("sort_task_ms", s.task_ms); keep("sort_api", s.api); keep("sort_off", off(sorted, fourth)); (notes.sort ||= []).push({ ...brief(sorted), wanted: fourth, was: was.cards[fourth], now: sorted.cards[fourth] ?? null });
    await p.keyboard.press("Escape"); await sortOf("DATE"); await w.quiet();
  }
  await load(); await w.card(0).click(); await w.quiet();
  for (let i = 0; i < 3; i++) { const a = await w.act("keys", async () => { for (let k = 0; k < 10; k++) await p.keyboard.press(i % 2 ? "ArrowUp" : "ArrowDown"); }, { root: GRID }); keep("keys_ms", a.task_ms); }
  await load(); const g = await w.act("wheel", () => wheel(w, 10)); keep("wheel_ms", g.task_ms);
  return { ...Object.fromEntries(Object.entries(all).map(([k, v]) => [k, median(v)])), _check: check, _notes: notes };
});
