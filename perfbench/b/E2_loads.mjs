// How often the grid loads its whole list for one click (u4740, u4741): the lists begun (the read at offset 0, or a search), all API requests, bytes and time per action.
import { open, main, slim, calls, put, search, FILLED, sleep } from "./E2_lib.mjs";
main(async () => {
  const w = await open(); await w.goto("/"); const acts = {}, shown = {}, p = w.page;
  const settle = { quiet: { ms: 1500 } }; // the second load of the old code starts about a second later
  const total = () => p.locator(".image-grid").evaluate((e) => Math.round(e.scrollHeight / 100));
  const act = async (name, fn, x = {}) => { const from = w.log.length, a = (acts[name] = await w.act(name, fn, { until: FILLED, arg: null, ...settle, ...x })); a.counts = w.count(/^GET \/pictures\/count$/, from); a.loads = w.count(/\/pictures\/(stream\?.*&offset=0&|search\?)/, from); shown[name] = [(await w.ids()).slice(0, 25), await total()]; return a; };
  const click = (sel, n = 0) => () => p.locator(sel).nth(n).click();
  const cards = () => { const g = document.querySelector(".image-grid"); return g.getAttribute("aria-busy") !== "true" && !!document.querySelector(".thumbnail-img"); };
  const ended = () => { const g = document.querySelector(".image-grid"); return !document.querySelector(".clear-search-btn")?.getClientRects().length && g.getAttribute("aria-busy") !== "true" && !!document.querySelector(".thumbnail-img"); };
  const first = shown.start = [(await w.ids()).slice(0, 25), await total()];
  // A text search: ended, and ended again right after an earlier end.
  await act("search", () => search(w, "harbour at dawn"), { until: cards }); await w.shot("loads-search");
  await act("clear_search", click(".clear-search-btn"), { until: ended });
  await act("search_again", () => search(w, "harbour at dawn"), { until: cards });
  await act("clear_quick", async () => { await p.locator(".clear-search-btn").click(); await sleep(150); await search(w, "harbour at dawn"); await p.locator(".clear-search-btn").waitFor(); await p.locator(".clear-search-btn").click(); });
  // The likeness sort: the menu picks the sort, then the person.
  const sort = async () => { if (!(await p.locator(".gb-sort-panel").isVisible())) await p.locator(".bar-split-menu").first().click(); };
  await sort(); await act("sort_likeness", click('[data-testid="sort-CHARACTER_LIKENESS"]'), { until: cards }); await w.shot("loads-likeness"); await sort();
  if ((await p.locator(".gb-sim-btn").count()) > 1) { await act("pick_person", click(".gb-sim-btn", 1), { until: cards }); await sort(); }
  await act("sort_date", click('[data-testid="sort-DATE"]')); await p.keyboard.press("Escape"); await w.quiet();
  // A filter that nothing passes, and the way out of it.
  const nothing = async () => { await put(w, "filter", "mediaTypeFilter", "videos"); await p.locator('[data-testid="show-all-pictures"]').waitFor(); await w.quiet(); };
  const showAll = click('[data-testid="show-all-pictures"]');
  await nothing(); await w.shot("loads-nothing"); await act("show_all", showAll);
  await act("open_person", click(".sidebar-character-group > .sidebar-list-item:not(.sidebar-set-item)")); await w.shot("loads-person");
  await nothing(); await act("show_all_person", showAll);
  // The neighbours: a filter, taking it away, a set, and back.
  await act("filter_on", () => put(w, "filter", "minScoreFilter", 4)); await act("filter_off", () => p.getByRole("button", { name: "Clear all" }).first().click());
  await act("open_set", click(".sidebar-set-item")); await act("back", () => p.goBack());
  const n = (k, l) => l.reduce((t, a) => t + (acts[a]?.[k] ?? 0), 0), all = Object.keys(acts), side = ["filter_on", "filter_off", "open_set", "back", "sort_date"];
  return { clear_loads: acts.clear_search.loads, clear_bytes: acts.clear_search.bytes, clear_server_ms: acts.clear_search.server_ms, clear_quick_loads: acts.clear_quick.loads,
    person_sort_loads: acts.pick_person?.loads ?? -1, show_all_loads: acts.show_all.loads, show_all_bytes: acts.show_all.bytes, show_all_person_loads: acts.show_all_person.loads, show_all_counts: acts.show_all.counts, show_all_person_counts: acts.show_all_person.counts, show_all_person_server_ms: acts.show_all_person.server_ms,
    clear_last_ms: acts.clear_search.last_ms, show_all_last_ms: acts.show_all.last_ms, show_all_person_last_ms: acts.show_all_person.last_ms, session_api: n("api", all),
    side_loads: n("loads", side), side_ms: n("last_ms", side), _check: [first, shown],
    _notes: { acts: Object.fromEntries(all.map((a) => [a, { loads: acts[a].loads, counts: acts[a].counts, ...slim(acts[a]) }])), calls: Object.fromEntries(all.map((a) => [a, calls(acts[a])])) } };
});
