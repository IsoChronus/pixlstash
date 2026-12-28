import { open, main, sleep, slim, med, SHOWN, GONE, step } from "./E2_lib.mjs";
main(async () => {
  const w = await open(); await w.goto("/");
  const key = (k) => w.page.keyboard.press(k);
  // Where the strip's marked thumbnail is, after its scroll has ended: inside the strip, and near its middle.
  const strip = async () => { await w.quiet(); await sleep(400); return w.page.evaluate(() => { const v = document.querySelector(".filmstrip-viewport"), c = v?.querySelector(".filmstrip-thumb--active"); if (!c) return "none"; const a = v.getBoundingClientRect(), b = c.getBoundingClientRect(); return b.left < a.left - 1 || b.right > a.right + 1 ? "outside" : Math.abs(b.left + b.right - a.left - a.right) / 2 < 3 * b.width ? "middle" : "edge"; }); };
  const look = (n) => w.act("open", () => w.card(n).dblclick(), { root: ".lightbox", until: SHOWN });
  const shut = () => w.act("close", () => key("Escape"), { until: GONE, arg: ".lightbox" });
  const opens = [], closes = [], nexts = [], strips = [];
  for (const n of [3, 5, 8]) { opens.push(await look(n)); strips.push(await strip()); if (n === 3) { await w.shot("u4776-open"); for (let i = 0; i < 4; i++) nexts.push(await w.act("next", () => key(i < 3 ? "ArrowRight" : "ArrowLeft"), { root: ".lightbox-media-inner" })); } closes.push(await shut()); }
  const again = await look(8); strips.push(await strip()); closes.push(await shut());
  const ids = await w.ids(); const after = await step(w, 2);
  await w.page.locator(".grid-scroll-wrapper").evaluate((e) => { e.scrollTop = e.scrollHeight; }); await w.quiet();
  const far = await w.ids(), farOpen = [], farClose = [];
  for (const n of [4, 6]) { farOpen.push(await look(n)); strips.push(await strip()); farClose.push(await shut()); }
  await w.shot("u4776-far");
  return { close_ms: med(closes), close_far_ms: med(farClose), close_task_ms: med([...closes, ...farClose], "task_ms"), open_ms: med(opens, "until_ms"), open_far_ms: med(farOpen, "until_ms"), reopen_ms: again.until_ms, next_ms: med(nexts), after_step_ms: after.until_ms,
    _check: [ids, far, strips], _notes: { closes: closes.map(slim), far: farClose.map(slim), opens: opens.map(slim), nexts: nexts.map(slim) } };
});
