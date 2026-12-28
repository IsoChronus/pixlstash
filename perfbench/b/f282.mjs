import { open, main, median, FILLED, wheel } from "./web_lib.mjs";
main(async () => {
  const w = await open(), root = ".app-dialog"; await w.goto("/");
  const cog = () => w.page.locator(".bar-btn:has(.mdi-cog-outline)").click();
  const close = async () => { await w.page.keyboard.press("Escape"); await w.page.locator(root).first().waitFor({ state: "hidden" }); };
  const tab = (id, more) => w.act(id, () => w.page.locator("#settings-nav-" + id).click(), { root, ...more });
  // The VRAM limit waits for /workers/progress, which quiet() leaves out as a poll: the pane is ready when the number shows.
  const LIMIT = () => /max \d+ GB/.test(document.querySelector("#settings-pane-compute")?.innerText ?? "");
  // "just now", "1m ago", "3d ago" depend on the moment of the run.
  const still = (t) => t.replace(/just now|\b\d+\s?(s|m|h|d|mo|w|y)( ago)?\b/g, "T");
  const slim = (a) => ({ api: a.api, last_ms: a.last_ms, free_ms: a.free_ms, server_ms: a.server_ms, bytes: a.bytes, slow: a.slow, names: a.names });
  const first = await w.act("open", cog, { root }), text = await w.text(root); await w.shot("f282-open");
  const recovery = await tab("recovery"), t1 = await w.text("#settings-pane-recovery"); await w.shot("f282-recovery");
  const compute = await tab("compute", { until: LIMIT }), t2 = await w.text("#settings-pane-compute"); await w.shot("f282-compute");
  const backend = await tab("backend"), t3 = await w.text("#settings-pane-backend");
  await close(); await w.quiet();
  // A new snapshot from a second window shows when the tab is shown again.
  const again = []; for (let i = 0; i < 3; i++) { again.push(await w.act("again", cog, { root })); await close(); await w.quiet(); }
  const beside = [];
  for (let k = 0; k < 3; k++) { await cog(); await w.page.locator("#settings-nav-compute").waitFor(); await close(); beside.push(await w.act("beside", () => wheel(w, 6), { until: FILLED, arg: 4200 * k + 3900 })); }
  return { open_api: first.api, open_bytes: first.bytes, open_server_ms: first.server_ms, open_ms: first.free_ms, again_ms: median(again.map((a) => a.free_ms)), beside_ms: median(beside.map((a) => a.until_ms)),
    compute_ms: compute.free_ms, backend_ms: backend.free_ms, recovery_ms: recovery.free_ms, all_api: first.api + recovery.api + compute.api + backend.api,
    _check: [text, t1, t2, t3].map(still), _notes: { texts: [text, t1, t2, t3], open: slim(first), recovery: slim(recovery), compute: slim(compute), backend: slim(backend), again: again.map(slim), beside: beside.map((a) => ({ ...slim(a), until_ms: a.until_ms })) } };
});
