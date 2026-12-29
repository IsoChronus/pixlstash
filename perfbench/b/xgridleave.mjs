// A timeline of leaving the viewer after the arrow key went round to the last picture. For finding a cause, not for figures. See xgridleave.py.
import { open, main, median, sleep, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper";
const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };
const watch = (sel) => {
  const g = document.querySelector(sel), L = (window.__tl = { rows: [], off: [] }), cls = (n) => String(n.className?.baseVal ?? n.className ?? n.tagName ?? "#text").split(" ").slice(0, 2).join(".") || n.tagName;
  const mo = new MutationObserver((l) => {
    const k = {}; const add = (s) => { k[s] = (k[s] || 0) + 1; };
    for (const m of l) {
      if (m.type === "attributes") add("@" + m.attributeName + " " + cls(m.target)); else if (m.type === "characterData") add("text " + cls(m.target.parentNode || m.target));
      else { const t = (n) => cls(n) + (n.nodeType === 3 ? " <" + cls(m.target) + "/" + cls(m.target.parentNode || m.target) + "> " + n.data.trim().slice(0, 40) : ""); for (const n of m.addedNodes) add("+" + t(n)); for (const n of m.removedNodes) add("-" + t(n)); }
    }
    L.rows.push([performance.now(), "dom", Object.entries(k).sort((a, b) => b[1] - a[1]).slice(0, 8), Math.round(g.scrollTop)]);
  });
  mo.observe(g, { childList: true, subtree: true, attributes: true, characterData: true });
  const on = (t, el, f) => { el.addEventListener(t, f, true); L.off.push(() => el.removeEventListener(t, f, true)); };
  on("scroll", g, (e) => { if (e.target === g) L.rows.push([performance.now(), "scroll", [], Math.round(g.scrollTop)]); });
  on("load", g, () => { const r = L.rows.at(-1); if (r?.[1] === "img") { r[2]++; r[4] = performance.now(); } else L.rows.push([performance.now(), "img", 1, Math.round(g.scrollTop), 0]); });
  L.off.push(() => mo.disconnect());
};
const read = () => { const L = window.__tl, W = window.__web; for (const f of L.off) f(); const t0 = W.t0 ?? W.armed, r = (x) => Math.round((x - t0) * 10) / 10;
  return { last: r(W.last), long: W.long.map((l) => [r(l[0]), Math.round(l[1])]), rows: L.rows.map((x) => [r(x[0]), x[1], x[2], x[3], ...(x[4] ? [r(x[4])] : [])]) }; };

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, all = {}, notes = { leave: [] };
  const keep = (name, value) => (all[name] ||= []).push(value);
  const leave = async () => { await p.keyboard.press("Escape"); await p.locator(".lightbox").first().waitFor({ state: "hidden" }); };
  for (let i = 0; i < 4; i++) {
    await w.goto("/"); await p.waitForFunction(FILLED, null);
    await w.card(0).dblclick(); await p.waitForFunction(SHOWN); await w.quiet();
    await p.keyboard.press("ArrowLeft"); await p.waitForFunction(SHOWN); await w.quiet();
    if (i) await p.evaluate(watch, GRID); // the first round is timed without the log
    const l = await w.act("leave", leave, { root: GRID });
    keep(i ? "logged_ms" : "leave_ms", l.free_ms); keep(i ? "logged_last_ms" : "leave_last_ms", l.last_ms); keep("leave_task_ms", l.task_ms);
    if (i) notes.leave.push({ free: l.free_ms, last: l.last_ms, names: l.names, ...(await p.evaluate(read)) });
  }
  return { ...Object.fromEntries(Object.entries(all).map(([k, v]) => [k, median(v)])), _check: {}, _notes: notes };
});
