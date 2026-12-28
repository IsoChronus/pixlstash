import { open, main, slim, calls } from "./E2_lib.mjs";
main(async () => {
  const w = await open(); await w.goto("/"); const check = [], acts = {};
  const title = async () => [await w.page.title(), (await w.ids()).slice(0, 20), await w.page.locator(".image-grid").getAttribute("aria-label")];
  const go = async (name, fn) => { const t = Date.now(), a = (acts[name] = await w.act(name, fn)); a.quiet_ms = Date.now() - t; check.push([name, await title()]); return a; };
  const set = (n) => w.page.locator(".sidebar-set-item", { hasText: `Set ${n}` }).first();
  await go("small", () => set(3).click()); const big = await go("big", () => set(1).click()); await w.shot("u4732-big");
  await go("person", () => w.page.locator(".sidebar-character-group > .sidebar-list-item:not(.sidebar-set-item)").first().click());
  await go("back", () => w.page.goBack()); await go("all", () => w.page.getByText("All media", { exact: true }).first().click());
  const heap = await w.heap();
  const from = w.log.length, deep = await w.goto("/set/1"); check.push(["deep", await title()]);
  return { open_bytes: big.bytes, open_server_ms: big.server_ms, open_quiet_ms: big.quiet_ms, open_filled_ms: big.last_ms, small_filled_ms: acts.small.last_ms, deep_ready_ms: deep.ready_ms, person_ms: acts.person.last_ms, all_ms: acts.all.last_ms, heap_mib: heap,
    _check: check, _notes: { acts: Object.fromEntries(Object.entries(acts).map(([k, a]) => [k, slim(a)])), calls: calls(big), deep: slim(deep), deep_calls: w.names(from), slow: big.slow } };
});
