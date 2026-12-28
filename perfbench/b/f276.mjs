import { open, main, arg, sleep, median, FILLED, wheel } from "./web_lib.mjs";
main(async () => {
  const shut = !arg.case.open, w = await open({ storage: { "pixlstash:statsSidebarOpen": "true", "pixlstash:collapsedSections": JSON.stringify({ "rail:cooccurrences": shut, "rail:tagConfidence": shut }) } });
  await w.goto("/"); const root = ".stats-sidebar", late = { root, quiet: { ms: 2700 } }, first = await w.text(root); await w.shot("f276-" + arg.case.open);
  let n = 0; const tag = () => w.api("POST", `/pictures/${500 + 18 * n++ + 7}/tags`, { tag: "bench tag" });
  const reads = (from) => w.log.slice(from).filter((r) => /\/pictures\/stats/.test(r.url));
  const most = (l) => Math.max(0, ...l.map((r) => l.filter((q) => q.t <= r.t && (q.end ?? Infinity) > r.t).length));
  const slim = (a, l) => ({ api: a.api, last_ms: a.last_ms, free_ms: a.free_ms, blocked_ms: a.blocked_ms, server_ms: a.server_ms, reads: l && l.map((r) => [Math.round(r.t - l[0].t), Math.round(r.end - r.t), r.url.split("?")[1]?.slice(0, 60)]), names: a.names });
  const act = async (name, fn, x) => { const from = w.log.length, a = await w.act(name, fn, x); return [a, reads(from)]; };
  const [one, r1] = await act("one", tag, late); // a single tag change: the PR changes nothing. The panel waits 2 s before it reads.
  const [run, r8] = await act("stream", async () => { for (let i = 0; i < 8; i++) { if (i) await sleep(2300); await tag(); } return w.page.evaluate(() => performance.now()); }, late);
  const text = await w.text(root);
  // A click on Look again while the sections of a pass are read, or right after it when they are shut.
  const [again, ra] = await act("again", async () => { await tag(); await sleep(2100); await w.page.locator(".rail-refresh").click(); }, { root });
  const beside = []; for (let k = 0; k < 3; k++) { for (let i = 0; i < 2; i++) { await tag(); await sleep(2300); } beside.push(await w.act("beside", () => wheel(w, 6), { until: FILLED, arg: 4200 * k + 3900 })); }
  const [view, rv] = await act("view", async () => { await tag(); await sleep(2100); await w.page.getByText("Set 1", { exact: true }).first().click(); }, { root });
  const text2 = await w.text(root);
  return { reads: r8.length, most: most(r8), server_ms: run.server_ms, final_ms: run.t0 + run.free_ms - run.extra, beside_ms: median(beside.map((b) => b.until_ms)), one_ms: one.free_ms, again_ms: again.free_ms, view_ms: view.free_ms,
    _check: [first, text, text2], _notes: { one: slim(one, r1), stream: slim(run, r8), again: slim(again, ra), beside: beside.map((b) => ({ ...slim(b), until_ms: b.until_ms })), view: slim(view, rv) } };
});
