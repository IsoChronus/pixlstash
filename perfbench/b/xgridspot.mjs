// b/xgrid.mjs line for line (parts 1 to 4; caption_ms is the whole processor time of the page here, there it was only script), then the neighbours that a change of the cards can touch: sort, wheel, arrow keys, pointer, selection, a new load.
import { renameSync, writeFileSync } from "node:fs";
import { open, main, arg, median, sleep, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };
const ON = (id) => document.querySelector(".image-card-cursor")?.dataset.pictureId === String(id);
const HEARD = (key) => document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("ws").wsDescriptionUpdate.key > key;

/** From now on window.__draws counts how often the grid component draws itself. Vue calls instance.render for each drawing, in the production build too. */
const countDraws = () => {
  const find = (n) => {
    if (!n || typeof n !== "object") return null;
    if (n.component) return n.component.exposed?.refreshThumbnailUrls ? n.component : find(n.component.subTree);
    for (const c of n.suspense ? [n.suspense.activeBranch] : Array.isArray(n.children) ? n.children : []) { const i = find(c); if (i) return i; }
    return null;
  };
  const grid = find(document.querySelector("#app")._vnode), draw = grid.render; window.__draws = 0;
  grid.render = function (...a) { window.__draws++; return draw.apply(this, a); };
};

/** Time per function inside the longest busy stretch of a processor profile: [own ms, ms with callees, name, place]. */
function longest({ nodes, samples, timeDeltas, startTime }) {
  const by = new Map(nodes.map((n) => [n.id, n])), up = new Map(); for (const n of nodes) for (const c of n.children || []) up.set(c, n.id);
  const idle = (id) => by.get(id).callFrame.functionName === "(idle)";
  let t = startTime, best = [0, 0, 0, 0], from = null; const at = [];
  samples.forEach((id, i) => { t += timeDeltas[i]; at.push(t); });
  for (let i = 0; i <= samples.length; i++) {
    const end = i === samples.length || idle(samples[i]);
    if (!end && from === null) from = i;
    if (end && from !== null) { const len = at[Math.min(i, samples.length - 1)] - at[from]; if (len > best[0]) best = [len, from, i, (at[from] - startTime) / 1000]; from = null; }
  }
  const own = new Map(), all = new Map(), add = (m, k, v) => m.set(k, (m.get(k) || 0) + v), key = (n) => { const f = n.callFrame; return `${f.functionName || "(anonymous)"}|${f.url.split("/").pop()}:${f.lineNumber}:${f.columnNumber}`; };
  for (let i = best[1]; i < best[2]; i++) {
    const dt = (at[Math.min(i + 1, at.length - 1)] - at[i]) / 1000, seen = new Set(); add(own, key(by.get(samples[i])), dt);
    for (let id = samples[i]; id !== undefined; id = up.get(id)) { const k = key(by.get(id)); if (!seen.has(k)) { seen.add(k); add(all, k, dt); } }
  }
  const r = (x) => Math.round(x * 10) / 10;
  return { ms: r(best[0] / 1000), start: r(best[3]), own: [...own].sort((a, b) => b[1] - a[1]).slice(0, 25).map(([k, v]) => [r(v), k]), all: [...all].sort((a, b) => b[1] - a[1]).slice(0, 45).map(([k, v]) => [r(v), k]) };
}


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

  // The packed layout with face boxes on has cases of its own: the fixture needs faces for it, and nothing else of this script runs there.
  if (arg.case.packed) {
    const grid = (code) => p.evaluate(`{ const g = ${STORE}.get("grid"); ${code}; }`), boxes = () => p.locator(".image-card .face-bbox-overlay").count();
    const act = async (name, fn, x, time) => { await p.evaluate("window.__draws = 0"); const a = await w.act(name, fn, x), draws = await p.evaluate("window.__draws"); keep(`${name}_ms`, a[time], a); (all[`${name}_draws`] ||= []).push(draws); return a; };
    await grid('g.thumbnailMode = "justified"; g.compactMode = false; g.showFaceBboxes = true'); await w.quiet(); await p.waitForFunction(FILLED, 0); await w.quiet(); await p.evaluate(countDraws);
    check.packed = await order(); check.boxes = [await boxes()]; if (!check.boxes[0]) throw new Error("no face box is drawn");
    // a. A thumbnail batch for the cards on screen, the same request in both arms: the boxes of objects are switched on. The fixture has no objects.
    for (let i = 0; i < 3; i++) {
      const a = await act("packed_batch", () => grid("g.showDetections = true"), {}, "task_ms"); if (!a.names["POST /pictures/thumbnails"]) throw new Error("no thumbnail batch: " + JSON.stringify(a.names));
      await grid("g.showDetections = false"); await w.quiet(); check.boxes.push(await boxes());
    }
    // b. One row of the list is replaced: the heart on a card, given and taken back. The sidebar follows after 0.8 s, so the wait is longer than that.
    const third = card(check.packed[2]), heart = third.locator(".star-overlay__heart-button"); check.packed_hearts = []; await third.hover(); await heart.hover(); await w.quiet();
    for (let i = 0; i < 4; i++) { await act("packed_row", () => heart.click(), { quiet: { ms: 1200 } }, "task_ms"); check.packed_hearts.push(await heart.getAttribute("aria-pressed")); }
    // c. A stack opens and closes. The first one is not counted.
    const packed = (await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))).slice(0, 3); let counted = false; check.packed_stacks = [];
    if (packed.length < 3) throw new Error("only " + packed.length + " stacks are drawn");
    for (const id of packed) for (const name of ["packed_open", "packed_close"]) {
      await badge(id).hover(); await w.quiet();
      if (counted) await act(name, () => badge(id).click(), { root: GRID }, "free_ms"); else { await badge(id).click(); await w.quiet(); counted = name === "packed_close"; }
      check.packed_stacks.push([await order(), await boxes()]);
    }
    for (const [name, values] of Object.entries(all)) out[name] = median(values);
    return { ...out, _check: check, _notes: { leads: packed, each: notes, raw: all } };
  }

  const pre = arg.case.pre || "all", has = (n) => pre === "all" || pre.includes(n);
  if (has("1")) {
  // 1. Captions arrive while the grid is on screen. Before anything was opened: an opened picture keeps its caption in the list.
  for (let i = 0; i < 3; i++) { const a = await captions("captions"); keep("caption_ms", a.task_ms, a); keep("caption_api", a.api, a); }
  // A batch of two, as a run without a GPU sends it. ids: the pictures that the thumbnail requests ask for, on screen or not.
  let ids = 0; p.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/pictures/thumbnails")) ids += r.postDataJSON().ids.length; });
  for (let i = 0; i < 3; i++) { ids = 0; const a = await captions("captions_two", 2); keep("caption_two_api", a.api, a); keep("caption_two_ids", ids, a); }
  check.after_captions = await order();

  }
  if (has("2")) {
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

  }
  if (has("3")) {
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

  }
  // Where the grid stands, before the sort, on every frame of it, and after it.
  if (arg.case.anchor === false) await p.addStyleTag({ content: "*, *::before, *::after { overflow-anchor: none !important; }" });
  const place = () => p.evaluate(() => {
    const g = document.querySelector(".grid-scroll-wrapper"), top = g.getBoundingClientRect().top, cards = [...g.querySelectorAll(".image-card[data-picture-id]")];
    const seen = cards.findIndex((c) => c.getBoundingClientRect().bottom > top + 1), id = (c) => Number(c?.dataset.pictureId), cur = g.querySelector(".image-card-cursor");
    return { top: Math.round(g.scrollTop), height: g.scrollHeight, view: g.clientHeight, drawn: cards.length, first: id(cards[0]), at: seen, seen: id(cards[seen]), y: Math.round(cards[seen].getBoundingClientRect().top - top), cursor: cur ? [id(cur), Math.round(cur.getBoundingClientRect().top - top)] : null, picked: g.querySelectorAll(".image-card.selected, .image-card--selected, .image-card-selected").length };
  });
  const store = (code) => p.evaluate(`{ const s = ${STORE}.get("sort"); ${code}; }`); check.places = [];
  await p.evaluate(() => {
    const g = document.querySelector(".grid-scroll-wrapper"), T = window.__trace = []; let was = "";
    const at = (why) => { const c = g.querySelectorAll(".image-card[data-picture-id]"), now = [Math.round(g.scrollTop), g.scrollHeight, c.length, Number(c[0]?.dataset.pictureId)].join(); if (now !== was || why === "scroll") T.push([Math.round(performance.now() - (window.__from || 0)), why, now]); was = now; };
    g.addEventListener("scroll", () => at("scroll")); const f = () => { at("frame"); requestAnimationFrame(f); }; f();
    const d = Object.getOwnPropertyDescriptor(Element.prototype, "scrollTop"); // who sets it
    Object.defineProperty(g, "scrollTop", { get() { return d.get.call(g); }, set(v) { const b = d.get.call(g); d.set.call(g, v); T.push([Math.round(performance.now() - (window.__from || 0)), "set", [Math.round(v), Math.round(b), Math.round(d.get.call(g)), (new Error().stack.split("\n")[2] || "").replace(/.*assets\//, "").slice(0, 60)].join()]); }, configurable: true });
  });
  const trace = {};
  for (const [name, code] of [["smart", 's.selectedSort = "SMART_SCORE"'], ["date", 's.selectedSort = "DATE"'], ["up", "s.selectedDescending = false"]]) {
    const before = await place(); await p.evaluate("window.__trace.length = 0; window.__from = performance.now()");
    await store(code); await w.quiet(); await p.waitForFunction(FILLED, 0); await w.quiet();
    const after = await place(), list = await order(); trace[name] = { before, after, t: await p.evaluate("window.__trace.slice(0, 40)") };
    check.places.push([name, after.top, after.first, after.seen, after.y, list.length]);
  }
  out.top_px = trace.smart.after.top;
  return { ...out, _check: { places: check.places }, _notes: { trace } };
});
