import { open, main, arg, median, FILLED, wheel, sum } from "./web_lib.mjs";
main(async () => {
  const w = await open({ storage: { "pixlstash:statsSidebarOpen": "true" } }), F = arg.case.events;
  await w.goto("/");
  const tag = (id, t) => w.api("POST", `/pictures/${id}/tags`, { tag: t });
  const read = (from) => [...new Set(w.log.slice(from).map((r) => r.url.match(/pictures\/(\d+)\/tag_predictions/)?.[1]).filter(Boolean))].map(Number);
  let from = w.log.length;
  const all = await w.act("select all", () => w.select("all"), { root: ".stats-sidebar" });
  const near = read(from), N = arg.case.pictures;
  const far = [...Array(N).keys()].map((i) => N - 3 * i).filter((id) => id > 0 && !near.includes(id) && (id - 1) % 18 >= 4).slice(300, 303 + F);
  const event = (name, ids) => ids.reduce(async (l, id, i) => [...(await l), await w.act(name, () => tag(id, `bench ${name} ${i}`), { root: ".stats-sidebar" })], []);
  const farRuns = await event("far", far.slice(0, F)), nearRuns = await event("near", near.slice(5, 6));
  const text = await w.text(".stats-sidebar"); await w.shot("f683-all");
  // The user scrolls while the panel reads: the panel starts to read 250 ms after the event.
  const besides = [];
  for (let k = 0; k < 3; k++) { await tag(far[F + k], "bench beside"); await w.page.waitForTimeout(300); besides.push(await w.act("beside", () => wheel(w, 6), { until: FILLED, arg: 4200 * k + 3900 })); }
  await w.scroll([0]); await w.page.keyboard.press("Escape"); await w.quiet();
  const count = await w.select(20); await w.quiet(); const ids = await w.ids();
  const few = await w.act("few", () => tag(ids[2], "bench few"), { root: ".stats-sidebar" });
  const text2 = await w.text(".stats-sidebar"), slim = (a) => ({ api: a.api, last_ms: a.last_ms, free_ms: a.free_ms, blocked_ms: a.blocked_ms, server_ms: a.server_ms, bytes: a.bytes, names: a.names });
  return { far_api: sum(farRuns.map((a) => a.api)), far_bytes: sum(farRuns.map((a) => a.bytes)), far_server_ms: sum(farRuns.map((a) => a.server_ms)), far_free_ms: median(farRuns.map((a) => a.free_ms)), beside_ms: median(besides.map((b) => b.until_ms)),
    near_api: nearRuns[0].api, near_free_ms: nearRuns[0].free_ms, few_api: few.api, few_free_ms: few.free_ms, select_ms: all.free_ms,
    _check: [near.length, count, text, text2], _notes: { all: slim(all), far: farRuns.map(slim), near: nearRuns.map(slim), few: slim(few), beside: besides.map((b) => ({ ...slim(b), until_ms: b.until_ms })) } };
});
