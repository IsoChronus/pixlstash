import { open, main, arg, slim, store, sleep } from "./E2_lib.mjs";
main(async () => {
  const w = await open(), p = w.page, n = arg.case.queue, checks = {};
  await w.goto("/"); const pill = (id) => p.locator(`[data-testid="${id}-pill"]`), shows = async (id) => ((await pill(id).count()) ? (await pill(id).first().innerText()).trim() : "");
  // One group of ids after another, each in a task of its own as a message of the socket is.
  const grow = (method, first, count) => p.evaluate(async ([m, first, count]) => {
    const s = document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("ws"), t = [];
    for (let i = 0; i < count; i += 20) { const ids = Array.from({ length: 20 }, (_, k) => first + i + k); const t0 = performance.now(); s[m](ids); t.push(performance.now() - t0); await new Promise((r) => { const c = new MessageChannel(); c.port1.onmessage = r; c.port2.postMessage(0); }); }
    const last = t.slice(-Math.max(10, Math.round(t.length / 20))).sort((a, b) => a - b); return { sum: t.reduce((a, b) => a + b, 0), last: last[last.length >> 1], max: Math.max(...t) };
  }, [method, first, count]);
  let adds, sorts; const add = await w.act("adds", async () => { adds = await grow("addPendingExternalImportIds", 1e6, n); }, { quiet: { ms: 500 } });
  await grow("addPendingExternalImportIds", 1e6, 200); checks.pill = await shows("pending-imports"); await w.shot("u4735-pill"); // the same ids again
  sorts = await grow("addSortChangedExternalIds", 3e6, 400); checks.sort = await shows("sort-changed");
  const own = (m, a) => p.evaluate(([m, a]) => { const s = document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("ws"), t0 = performance.now(); s[m](a); return performance.now() - t0; }, [m, a]);
  const drop = await own("dropPendingExternalImportIds", [1e6 + 1, 1e6 + 2]); await sleep(200); checks.dropped = await shows("pending-imports");
  const clear = await own("clearPendingExternalImportIds"); await own("clearSortChangedExternalIds"); await sleep(200); checks.cleared = [await shows("pending-imports"), await shows("sort-changed")];
  // A new picture waits in the pill, the person changes the order (that load shows it), then its score is changed from outside.
  const sort = (v) => w.act("sort", async () => { await p.locator(".bar-split-menu").first().click(); await p.locator(`[data-testid="sort-${v}"]`).click(); await p.keyboard.press("Escape"); }, { quiet: { ms: 1500 } });
  const flow = async (id, wait) => {
    if (wait) { await store(w, "ws", "addPendingExternalImportIds", [id]); await sleep(300); }
    const before = await shows("pending-imports"), reload = await sort("SCORE");
    const after = await shows("pending-imports"); await w.api("PATCH", `/pictures/${id}?score=5`); await sleep(2500); const pillText = await shows("sort-changed"); await w.shot("u4735-" + (wait ? "waited" : "plain"));
    await own("clearSortChangedExternalIds"); await sort("DATE"); return { before, after, sort: pillText, reload };
  };
  const plain = await flow(arg.case.pictures - 3, false), waited = await flow(arg.case.pictures - 4, true);
  checks.plain = [plain.before, plain.after, plain.sort]; checks.waited = [waited.before, waited.after];
  return { adds_ms: adds.sum, last_add_ms: adds.last, adds_task_ms: add.task_ms, sort_adds_ms: sorts.sum, drop_ms: drop, clear_ms: clear, reload_ms: plain.reload.last_ms, lost_pills: plain.sort && !waited.sort ? 1 : 0,
    _check: checks, _notes: { adds, sorts, add: slim(add), plain: checks.plain, waited: [...checks.waited, waited.sort] } };
});
