import { open, main, slim, med, step, wheel, screens } from "./E2_lib.mjs";
main(async () => {
  const w = await open(); await w.goto("/");
  const end = Math.floor(await screens(w)) - 8, count = () => w.page.locator(".selection-ctx-bar .selection-count").first().textContent();
  const marked = () => w.page.locator(".image-card[aria-selected='true']").count(), sel = [];
  // Every place once before it is measured, so its rows and thumbnails are there in both arms and only the drawing is left.
  for (const p of [2, 5, end, end + 3, 0]) await step(w, p);
  const none = await wheel(w, end); await step(w, 0);
  const all = await w.act("all", async () => { await w.card(0).click(); await w.page.keyboard.press("ControlOrMeta+a"); }); sel.push(await count(), await marked());
  const top = await wheel(w, 1), jumps = [await step(w, end), await step(w, 3), await step(w, end + 1)], far = [await wheel(w, end), await wheel(w, end)]; sel.push(await marked());
  const toggle = async (n) => { const l = []; for (const i of [n, n + 1, n, n + 1]) { l.push(await w.act("toggle", () => w.card(i).click({ modifiers: ["ControlOrMeta"] }))); sel.push(await count()); } return l; };
  const near = await visibleCard(w), farToggle = await toggle(near); await w.shot("u4742-end"); await step(w, 0); const topToggle = await toggle(4);
  const ranges = []; for (const i of [6, 9]) { ranges.push(await w.act("range", () => w.card(i).click({ modifiers: ["Shift"] }))); sel.push(await count()); }
  await w.page.keyboard.press("ControlOrMeta+a"); await w.quiet(); sel.push(await count());
  const clear = await w.act("clear", () => w.page.keyboard.press("Escape")); sel.push(await marked());
  return { wheel_end_task_ms: med(far, "task_ms"), wheel_end_script_ms: med(far, "script_ms"), wheel_top_task_ms: top.task_ms, wheel_none_task_ms: none.task_ms, jump_end_ms: med([jumps[0], jumps[2]], "until_ms"), all_ms: all.last_ms, all_task_ms: all.task_ms,
    toggle_top_ms: med(topToggle), toggle_end_ms: med(farToggle), range_ms: med(ranges), clear_ms: clear.last_ms, _check: sel,
    _notes: { none: slim(none), top: slim(top), far: far.map(slim), all: slim(all), jumps: jumps.map(slim), toggles: [...topToggle, ...farToggle].map(slim), ranges: ranges.map(slim), clear: slim(clear) } };
});
/** The number of the first card that lies whole on screen (cards above the window are drawn too). */
const visibleCard = (w) => w.page.evaluate(() => { const b = document.querySelector(".grid-scroll-wrapper").getBoundingClientRect(); return [...document.querySelectorAll(".thumbnail-card")].findIndex((c) => c.getBoundingClientRect().top > b.top + 80); });
