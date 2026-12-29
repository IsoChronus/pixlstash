// Diagnosis: b/xgrid2.mjs line for line up to its step 4, then the sort with a log. See xgrid2_where.py.
import { renameSync, writeFileSync } from "node:fs";
import { open, main, arg, median, sleep, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };
const ON = (id) => document.querySelector(".image-card-cursor")?.dataset.pictureId === String(id);
const HEARD = (key) => document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("ws").wsDescriptionUpdate.key > key;

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, out = {}, check = {}, notes = {};
  const all = {}, keep = (name, value, a) => { (all[name] ||= []).push(value); (notes[a.name] ||= []).push({ last: Math.round(a.last_ms), free: Math.round(a.free_ms), until: Math.round(a.until_ms ?? 0), script: Math.round(a.script_ms), long: Math.round(a.long_ms), api: a.api, names: a.names }); };
  const card = (id) => p.locator(`.image-card[data-picture-id="${id}"]`), badge = (id) => card(id).locator('[data-testid="stack-badge"]');
  const order = () => p.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
  const escape = async () => { await p.keyboard.press("Escape"); await w.quiet(); };
  /** A caption run ends for the first `n` pictures that are drawn: the server sends the event that it sends then. */
  const captions = async (name, n = 32) => {
    const ids = (await order()).slice(0, n), key = await p.evaluate(`${STORE}.get("ws").wsDescriptionUpdate.key`);
    if (ids.length < n) throw new Error("only " + ids.length + " cards are drawn");
    return w.act(name, async () => { writeFileSync(arg.lib + "/captions.new", JSON.stringify(ids)); renameSync(arg.lib + "/captions.new", arg.lib + "/captions"); }, { until: HEARD, arg: key });
  };

  await w.goto("/"); check.order = await order();

  // 1. Captions arrive while the grid is on screen. Before anything was opened: an opened picture keeps its caption in the list.
  for (let i = 0; i < 3; i++) { const a = await captions("captions"); keep("caption_ms", a.task_ms, a); keep("caption_api", a.api, a); }
  // A batch of two, as a run without a GPU sends it. ids: the pictures that the thumbnail requests ask for, on screen or not.
  let ids = 0; p.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/pictures/thumbnails")) ids += r.postDataJSON().ids.length; });
  for (let i = 0; i < 3; i++) { ids = 0; const a = await captions("captions_two", 2); keep("caption_two_api", a.api, a); keep("caption_two_ids", ids, a); }
  check.after_captions = await order();

  // 2. Stacks. The pointer is on the badge first, as a user's is: the app asks for the members then, and the click finds them there.
  const leads = (await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))).slice(0, 3);
  if (leads.length < 3) throw new Error("only " + leads.length + " stacks are drawn"); // the first is the guard, the others are the claim
  check.stacks = [];
  for (const id of leads) {
    await badge(id).hover(); await w.quiet();
    const before = await order(), o = await w.act("open", () => badge(id).click(), { root: GRID });
    const opened = await order(), at = opened.indexOf(id), members = opened.slice(at, at + 4), marks = [];
    if (opened.length && before.includes(members[1])) throw new Error("the stack did not open");
    for (const m of members) marks.push(await badge(m).innerText());
    if (all.open_ms) keep("open_ms", o.free_ms, o); else { all.open_ms = []; keep("first_open_ms", o.free_ms, o); }
    // The new cards have their places: the arrow key goes to the next member, Shift goes on from there.
    await card(id).click(); await w.quiet();
    const s = await w.act("step", () => p.keyboard.press("ArrowRight"), { until: ON, arg: members[1] }); keep("step_ms", s.until_ms, s);
    await p.keyboard.press("Shift+ArrowRight"); await p.keyboard.press("Shift+ArrowRight"); await w.quiet();
    const picked = await w.text(".selection-ctx-bar .selection-count"); await escape();
    await badge(id).hover(); await w.quiet();
    const c = await w.act("close", () => badge(id).click(), { root: GRID }); keep("close_ms", c.free_ms, c);
    check.stacks.push({ opened, marks, picked, closed: await order(), mark: await badge(id).innerText() });
  }
  await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet();

  // 3. The viewer: the first opening also loads its code, so it is not counted. Then stars and a heart on the last one.
  const shown = async (n) => { const id = await w.card(n).evaluate((c) => Number(c.closest(".image-card").dataset.pictureId)); return [id, await w.act("viewer", () => w.card(n).dblclick(), { root: ".lightbox", until: SHOWN })]; };
  const leave = async () => { await p.keyboard.press("Escape"); await p.locator(".lightbox").first().waitFor({ state: "hidden" }); await w.quiet(); };
  await shown(0); await leave(); check.viewer = []; let id;
  for (const n of [1, 2, 3]) {
    if (id) await leave();
    const [i, a] = await shown(n); id = i; keep("viewer_ms", a.until_ms, a); check.viewer.push([i, await w.text(".lightbox-position")]);
  }
  const strip = p.locator(".filmstrip-thumb--active"), stars = async () => ({ number: (await strip.locator(".filmstrip-rate").innerText()).trim(), lit: await strip.locator(".filmstrip-star--on").count() });
  const old = (await w.api("GET", `/pictures/${id}/metadata`)).score, keys = [1, 2, 3, 4, 5].filter((k) => k !== old); check.stars = [old || 0, await stars()]; // no stars is null before the first rating and 0 after one is taken away: an earlier run in this library did that
  for (const k of [keys[0], keys[1], keys[2]]) { const a = await w.act("star", () => p.keyboard.press(String(k)), { root: ".lightbox" }); keep("star_ms", a.free_ms, a); check.stars.push(await stars()); }
  await p.keyboard.press(String(old || keys[2])); await w.quiet(); check.stars.push(await stars(), (await w.api("GET", `/pictures/${id}/metadata`)).score); // the stars as they were, 0 for none: the next run finds the same picture
  const heart = () => strip.locator(".filmstrip-fav--on").count(); check.hearts = [await heart()];
  for (let i = 0; i < 2; i++) { await p.keyboard.press("h"); await w.quiet(); check.hearts.push(await heart()); }
  await w.shot("xgrid-viewer"); await leave();
  out.heap_mib = await w.heap();

  // The diagnosis. A log in the page: writes of scrollTop, and what a frame shows whenever it changed.
  const startLog = () => p.evaluate(() => {
    const g = document.querySelector(".grid-scroll-wrapper"), d = Object.getOwnPropertyDescriptor(Element.prototype, "scrollTop"), t0 = performance.now(), log = (window.__log = []), t = () => Math.round(performance.now() - t0);
    const drawn = () => { const l = [...g.querySelectorAll(".image-card[data-picture-id]")]; return [l.length, Number(l[0]?.dataset.pictureId), Number(l.at(-1)?.dataset.pictureId)]; };
    Object.defineProperty(g, "scrollTop", { configurable: true, get() { return d.get.call(this); }, set(v) { const from = d.get.call(this); d.set.call(this, v); log.push([t(), "set", Math.round(from), Math.round(v), Math.round(d.get.call(this)), (new Error().stack.split("\n")[2] || "").replace(/.*:(\d+:\d+)\)?$/, "$1")]); } });
    for (const n of ["scrollTo", "scrollBy", "scroll"]) { const f = g[n]; g[n] = function (...a) { log.push([t(), n, JSON.stringify(a)]); return f.apply(this, a); }; }
    const into = Element.prototype.scrollIntoView; Element.prototype.scrollIntoView = function (...a) { log.push([t(), "scrollIntoView", this.className.slice(0, 40)]); return into.apply(this, a); }; window.__into = into;
    let last = ""; const frame = () => { if (window.__log !== log) return; const s = [Math.round(d.get.call(g)), g.scrollHeight, ...drawn()], k = JSON.stringify(s); if (k !== last && log.length < 400) { last = k; log.push([t(), "frame", ...s]); } requestAnimationFrame(frame); }; frame();
  });
  const stopLog = () => p.evaluate(() => { const l = window.__log; window.__log = null; delete document.querySelector(".grid-scroll-wrapper").scrollTop; for (const n of ["scrollTo", "scrollBy", "scroll"]) delete document.querySelector(".grid-scroll-wrapper")[n]; Element.prototype.scrollIntoView = window.__into; return l; });
  const place = () => p.evaluate(() => {
    const g = document.querySelector(".grid-scroll-wrapper"), b = g.getBoundingClientRect(), l = [...g.querySelectorAll(".image-card[data-picture-id]")].map((c) => [Number(c.dataset.pictureId), Math.round(c.getBoundingClientRect().top - b.top), Math.round(c.getBoundingClientRect().height)]);
    const seen = l.filter(([, y, h]) => y + h > 2 && y < b.height - 2);
    return { top: Math.round(g.scrollTop), height: g.scrollHeight, view: Math.round(b.height), drawn: l, seen: seen.map(([i]) => i), selected: [...g.querySelectorAll(".image-card.selected, .image-card[aria-selected=true], .image-card--selected")].map((c) => Number(c.dataset.pictureId)), cursor: Number(document.querySelector(".image-card-cursor")?.dataset.pictureId), bar: document.querySelector(".selection-ctx-bar .selection-count")?.innerText ?? null, anchor: getComputedStyle(g).overflowAnchor };
  });
  const lists = []; p.on("response", async (r) => { const u = r.url(); if (r.request().method() !== "GET" || !/sort=/.test(u)) return; try { const j = JSON.parse(await r.text()), l = Array.isArray(j) ? j : j.pictures ?? j.items ?? j.rows ?? []; if (l.length > 1) lists.push({ url: u.replace(/^.*?\/api/, "/api").slice(0, 300), n: l.length, ids: l.map((x) => (Array.isArray(x) ? x[0] : x.id)) }); } catch (e) { lists.push({ url: u.slice(0, 200), n: -1, why: String(e).slice(0, 80) }); } });
  const sortOf = (v) => p.evaluate(`${STORE}.get("sort").selectedSort = "${v}"`);
  const where = async (name, followed) => {
    const before = await place(); lists.length = 0; const apis = [], on = (r) => { if (/\/api\//.test(r.url())) apis.push(r.method() + " " + r.url().replace(/^.*?\/api\/v1/, "").slice(0, 70)); }; p.on("request", on);
    await startLog(); await sortOf("SMART_SCORE"); await w.quiet(); await p.waitForFunction(FILLED, 0); await w.quiet(); const asBench = await place(); await sleep(3000); await w.quiet(); const later = await place(); const log = await stopLog(); p.off("request", on);
    const list = [...lists].reverse().find((l) => l.n > 200), ids = list?.ids ?? [], idx = ids.indexOf(followed), me = asBench.drawn.find(([i]) => i === followed);
    out[name + "_top"] = asBench.top; out[name + "_index"] = idx; out[name + "_first"] = ids.indexOf(asBench.drawn[0][0]); out[name + "_follow_y"] = me ? me[1] : -99999;
    notes[name] = { followed, idx, before: { top: before.top, y: before.drawn.find(([i]) => i === followed)?.slice(1), selected: before.selected, cursor: before.cursor, bar: before.bar, n: before.drawn.length }, after: { top: asBench.top, height: asBench.height, view: asBench.view, n: asBench.drawn.length, y: me?.slice(1) ?? null, first: asBench.drawn[0], seen: [ids.indexOf(asBench.seen[0]), ids.indexOf(asBench.seen.at(-1)), asBench.seen.length], selected: asBench.selected, cursor: asBench.cursor, bar: asBench.bar, anchor: asBench.anchor },
      later: { top: later.top, n: later.drawn.length, first: ids.indexOf(later.drawn[0]?.[0]), y: later.drawn.find(([i]) => i === followed)?.slice(1) ?? null }, lists: lists.map((l) => ({ url: l.url, n: l.n, at: l.ids?.indexOf(followed), why: l.why })), apis: apis.slice(0, 40), log: log.slice(0, 120), logged: log.length };
    check[name] = [asBench.top, idx];
  };
  const again = async (withStars) => { // back to the date and the same picture in the viewer again
    await escape(); await sortOf("DATE"); await w.quiet(); await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); await p.waitForFunction(FILLED, null); await w.quiet();
    const [i] = await shown(3); if (withStars) { for (const k of [keys[0], keys[1], keys[2], old || keys[2]]) { await p.keyboard.press(String(k)); await w.quiet(); } for (let j = 0; j < 2; j++) { await p.keyboard.press("h"); await w.quiet(); } } await leave(); return i;
  };
  await where("a", id);
  await where("b", await again(false));
  await p.addStyleTag({ content: ".grid-scroll-wrapper { overflow-anchor: none !important; }" });
  await where("c", await again(false));
  await where("d", await again(true));
  return { a_top: out.a_top, ...Object.fromEntries(Object.entries(out).filter(([k]) => /^[abcd]_/.test(k))), _check: check, _notes: notes };
});
