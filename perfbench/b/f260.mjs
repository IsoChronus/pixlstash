import { spawnSync } from "node:child_process";
import { open, main, arg, proxy, sleep, wheel, FILLED } from "./web_lib.mjs";
import { watch, FILLED60 } from "./e1_slow.mjs";
const db = (set) => { const r = spawnSync(arg.py, ["-c", "import sqlite3,sys; d=sqlite3.connect(sys.argv[1], timeout=30); d.execute('UPDATE reference_folder SET ' + sys.argv[2] + ' WHERE id=2'); d.commit()", arg.vault, set], { encoding: "utf8" }); if (r.status) throw new Error(r.stderr); };
main(async () => {
  // In its first moment, before its finders are taken off, the server may have seen that this folder is not there.
  db("status='active', last_scanned=NULL");
  const c = arg.case, F = /\/api\/v1\/reference-folders$/, T = /\/api\/v1\/taggers$/, ignore = /\/api\/v1\/(reference-folders|taggers)$/;
  const p = await proxy({ delay: (u, m) => (m === "GET" && ignore.test(u) ? c.slow * 1000 : 0) }), w = await open({ base: p.base, storage: c.busy ? { "pixlstash:statsSidebarOpen": "true" } : {} });
  const load = await w.goto("/", { quiet: { ignore } });
  // busy: the user works meanwhile: the whole view selected, another order, a search.
  const work = c.busy ? (async () => { await w.card(0).click(); await w.page.keyboard.press("ControlOrMeta+a"); await sleep(4000); await w.page.keyboard.press("Escape"); for (let i = 0; i < 6; i++) { await wheel(w, 6); await sleep(1500); } })() : null;
  const folders = await watch(w, F, 21); await work;
  const from = await w.page.locator(".grid-scroll-wrapper").evaluate((e) => Math.round(e.scrollTop));
  const beside = await w.act("beside", () => wheel(w, 6), { until: c.slow ? FILLED60 : FILLED, arg: from + 3900, quiet: false });
  // The price: the user looks at a folder whose first scan is running, and the scan ends. The notice goes at the next answer of the poll.
  await w.page.evaluate((u) => { history.pushState(history.state, "", u); dispatchEvent(new PopStateEvent("popstate", { state: history.state })); }, "/ref-folder/2");
  const notice = w.page.locator(".empty-state", { hasText: /scanning/i }).first(); let scan_ms = null;
  await notice.waitFor({ timeout: 240000 }); await w.shot("f260-scan"); await sleep(Math.random() * (c.slow ? c.slow * 1200 : 3000)); // any moment of the poll
  const at = Date.now(); db("last_scanned=1.75e9");
  await notice.waitFor({ state: "detached", timeout: 420000 }); // develop: the reads that queue up hold every connection, for minutes
  scan_ms = Date.now() - at;
  await w.quiet({ ignore }); await sleep(1000);
  // The folder is empty. Develop shows then either "No pictures match" or nothing at all, by chance: a note, not the answer.
  const after = [await w.page.locator(".image-card").count(), await notice.count()], empty = (await w.page.locator(".empty-state").count()) ? await w.text(".empty-state") : "nothing";
  await w.page.locator(".bar-btn:has(.mdi-cog-outline)").click(); await w.page.locator("#settings-nav-behaviour").click(); await w.page.locator("#settings-pane-behaviour").waitFor();
  const taggers = await watch(w, T, 21); await w.shot("f260-taggers"); await p.close?.();
  return { folder_reads: folders.reads, folder_most: folders.most, tagger_reads: taggers.reads, tagger_most: taggers.most, beside_ms: beside.until_ms, scan_ms, page_ms: load.ready_ms,
    _check: [after], _notes: { empty, folders, taggers, beside } };
});
