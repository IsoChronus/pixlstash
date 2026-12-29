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

  // 4. The same event under a sort that prints a value on the card: only the whole read brings that value.
  await p.evaluate(`${STORE}.get("sort").selectedSort = "SMART_SCORE"`); await w.quiet(); await p.waitForFunction(FILLED, 0); await w.quiet();
  check.sorted = await order(); const sorted = await captions("captions_sorted"); keep("caption_sorted_api", sorted.api, sorted);

  // 5. A change of the sort: every card gets another picture. The first one goes back to the date and is not counted.
  const store = (code) => p.evaluate(`{ const s = ${STORE}.get("sort"); ${code}; }`), GRIDS = { root: GRID };
  await store('s.selectedSort = "DATE"'); await w.quiet(); check.sorts = [];
  for (const down of [false, true, false, true]) { const a = await w.act("sort", () => store(`s.selectedDescending = ${down}`), GRIDS); keep("sort_ms", a.free_ms, a); check.sorts.push(await order()); }

  // 6. The wheel: ten turns down, and the way back. Processor time of the page, and the longest frame.
  for (let i = 0; i < 2; i++) {
    const a = await w.act("scroll", () => wheel(w, 10), { until: FILLED, arg: 6700, frames: true }); keep("scroll_ms", a.task_ms, a); (all.scroll_frame_ms ||= []).push(a.frame_max_ms);
    (check.scrolled ||= []).push((await order()).length > 0); await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet();
  }

  // 7. Arrow keys: along the row and down, one at a time as a user presses them.
  await w.card(0).click(); await w.quiet();
  for (let i = 0; i < 2; i++) {
    const a = await w.act("keys", async () => { for (const k of ["Right", "Right", "Right", "Down", "Down", "Left", "Up", "Up", "Left", "Left"]) { await p.keyboard.press("Arrow" + k); await sleep(80); } }); keep("keys_ms", a.task_ms, a);
    (check.cursor ||= []).push(await p.locator(".image-card-cursor").first().getAttribute("data-picture-id"));
  }
  await escape();

  // 8. The pointer rests on four cards and their badges, so that their tooltips open and close; and a press on empty ground.
  for (let i = 0; i < 2; i++) {
    const a = await w.act("pointer", async () => { for (const id of leads) { await badge(id).hover(); await sleep(700); } const b = await p.locator(GRID).boundingBox(); await p.mouse.move(b.x + 3, b.y + b.height - 3); await p.mouse.down(); await p.mouse.up(); await sleep(200); });
    keep("pointer_ms", a.task_ms, a);
  }

  // 9. A selection of six cards with Ctrl, and of a range with Shift.
  for (let i = 0; i < 2; i++) {
    const a = await w.act("select", async () => { await w.select(6); await w.card(20).click({ modifiers: ["Shift"] }); }); keep("select_ms", a.task_ms, a);
    (check.selected ||= []).push(await w.text(".selection-ctx-bar .selection-count")); await escape();
  }

  // 10. The page is loaded again: until the first thumbnail stands there.
  for (let i = 0; i < 3; i++) { const r = await w.goto("/"); (all.load_ms ||= []).push(r.ready_ms); }
  check.end = await order();

  // 11. New captions for two pictures at both ends of the drawn cards. Last, so that everything before it is as it was.
  for (let i = 0; i < 3; i++) {
    const drawn = await order(), ends = [drawn[0], drawn.at(-1)], key = await p.evaluate(`${STORE}.get("ws").wsDescriptionUpdate.key`); ids = 0;
    const a = await w.act("captions_far", async () => { writeFileSync(arg.lib + "/captions.new", JSON.stringify(ends)); renameSync(arg.lib + "/captions.new", arg.lib + "/captions"); }, { until: HEARD, arg: key });
    keep("caption_far_api", a.api, a); keep("caption_far_ids", ids, a); (all.caption_far_kb ||= []).push(a.bytes / 1000);
  }

  for (const [name, values] of Object.entries(all)) out[name] = median(values);
  return { ...out, _check: check, _notes: { leads, each: notes, server_errors: w.log.filter((r) => r.status >= 400).map((r) => [r.name, r.status]).slice(0, 5) } };
});
