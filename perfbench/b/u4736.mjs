import { open, main, slim, put, store, median, sum, FILLED } from "./E2_lib.mjs";
main(async () => {
  const w = await open(), notes = {}, shown = {}, p = w.page, SUM = /^GET \/(characters\/(ALL|#)|projects\/#)\/summary/;
  const counts = async () => [await p.locator(".sidebar-list-count").allInnerTexts(), (await p.locator(".grid-count, .gb-count, [data-testid='grid-count']").allInnerTexts()).slice(0, 3)];
  const of = (from) => { const l = w.log.slice(from).filter((q) => SUM.test(q.name)), t0 = Math.min(...w.log.slice(from).map((q) => q.wall)); return { n: l.length, all: l.filter((q) => /ALL/.test(q.name)).length, ms: sum(l.map((q) => q.end - q.t)), end: Math.max(...l.map((q) => q.wall + q.end - q.t)) - t0, asked: l.map((q) => q.url.split("/api/v1")[1]) }; };
  const act = async (name, fn, x = {}) => { const from = w.log.length, a = await w.act(name, fn, { until: FILLED, arg: null, quiet: { ms: 1500 }, ...x }); a.sum = of(from); notes[name] = { ...slim(a), ...a.sum }; shown[name] = await counts(); return a; };
  const home = await w.goto("/"); home.sum = of(0); notes.home = { ...slim(home), ...home.sum }; shown.home = await counts();
  const set = () => act("set", () => p.locator(".sidebar-set-item").first().click()), back = () => act("back", () => p.locator(".sidebar-list-item", { hasText: "All media" }).first().click());
  const sets = [], backs = []; for (let i = 0; i < 3; i++) { sets.push(await set()); backs.push(await back()); }
  const fresh = []; for (let i = 0; i < 3; i++) fresh.push(await act("refresh", () => store(w, "grid", "refreshGridVersion"), { quiet: { ms: 2500 } }));
  const filter = await act("filter", () => put(w, "filter", "minScoreFilter", 4)); await w.shot("u4736-filter"); await put(w, "filter", "minScoreFilter", null); await w.quiet({ ms: 1500 });
  await act("person", () => p.locator(".sidebar-character-group > .sidebar-list-item:not(.sidebar-set-item)").first().click());
  const mine = [home, ...backs, ...fresh], m = (l, f) => median(l.map(f));
  return { summary_requests: sum(mine.map((a) => a.sum.all)), summary_ms: m([...backs, ...fresh], (a) => a.sum.ms), refresh_server_ms: m(fresh, (a) => a.server_ms), counts_ms: m(fresh, (a) => a.sum.end), home_ms: home.ready_ms, back_ms: m(backs, (a) => a.last_ms),
    set_counts_ms: m(sets, (a) => a.sum.end), set_ms: m(sets, (a) => a.last_ms), filter_ms: filter.last_ms, session_api: w.log.filter((q) => q.url.includes("/api/v1/") && !q.poll && !/thumbnails/.test(q.url)).length, _check: shown, _notes: notes };
});
