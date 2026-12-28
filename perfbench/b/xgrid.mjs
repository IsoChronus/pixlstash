// The grid of the whole library in a real browser: captions arrive, stacks open and close, the viewer opens, a picture gets stars.
import { renameSync, writeFileSync } from "node:fs";
import { open, main, arg, median, FILLED } from "./web_lib.mjs";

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
  for (let i = 0; i < 3; i++) { const a = await captions("captions"); keep("caption_ms", a.script_ms, a); keep("caption_api", a.api, a); }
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

  for (const [name, values] of Object.entries(all)) out[name] = median(values);
  return { ...out, _check: check, _notes: { leads, each: notes, server_errors: w.log.filter((r) => r.status >= 400).map((r) => [r.name, r.status]).slice(0, 5) } };
});
