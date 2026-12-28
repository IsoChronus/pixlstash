import { open, main, slim } from "./E2_lib.mjs";
main(async () => {
  const w = await open(); await w.goto("/"); const check = [], acts = {};
  const go = async (name, fn) => { const a = (acts[name] = await w.act(name, fn)); check.push([name, await w.page.title(), (await w.ids()).slice(0, 20)]); return a; };
  const set = (n) => w.page.locator(".sidebar-set-item", { hasText: `Set ${n}` }).first();
  const person = (n) => w.page.locator(".sidebar-character-group > .sidebar-list-item:not(.sidebar-set-item)").nth(n);
  await go("small", () => set(3).click());
  await go("cold", () => person(1).click());        // nothing large was read before
  await go("small2", () => set(3).click());
  await go("big", () => set(1).click());
  await go("after", () => person(2).click());       // straight after the large set, this person for the first time
  await go("small3", () => set(3).click());
  await go("again", () => person(2).click());       // the same person a second time
  return { cold_ms: acts.cold.last_ms, after_ms: acts.after.last_ms, again_ms: acts.again.last_ms, cold_server_ms: acts.cold.server_ms, after_server_ms: acts.after.server_ms, again_server_ms: acts.again.server_ms, big_ms: acts.big.last_ms,
    _check: check, _notes: { acts: Object.fromEntries(Object.entries(acts).map(([k, a]) => [k, { ...slim(a), slow: a.slow }])) } };
});
