import { open, main, slim, med, tot, jump, topOf, wheel, screens, FILLED, sleep } from "./E2_lib.mjs";
// The page asks for the shared pictures only when a step reaches rows that are not loaded yet, so every step goes five screens on.
main(async () => {
  const w = await open(); await w.goto("/"); const badges = [], asked = [], met = [], PLACES = Array.from({ length: Math.min(9, Math.floor((await screens(w)) / 5)) }, (_, i) => 5 * (i + 1)), half = Math.ceil(PLACES.length / 2);
  const count = () => w.page.evaluate(() => { const g = document.querySelector(".grid-scroll-wrapper").getBoundingClientRect(); return [...document.querySelectorAll(".thumbnail-card")].filter((c) => { const r = c.getBoundingClientRect(); return r.bottom > g.top && r.top < g.bottom && c.querySelector(".thumbnail-share-badge"); }).length; });
  const here = () => w.page.evaluate(() => { const g = document.querySelector(".grid-scroll-wrapper").getBoundingClientRect(); return [...document.querySelectorAll(".thumbnail-card")].filter((c) => { const r = c.getBoundingClientRect(); return r.top >= g.top && r.bottom <= g.bottom; }).map((c) => Number(c.querySelector(".thumbnail-img")?.src.match(/thumbnails\/(\d+)\./)?.[1])).filter(Boolean); });
  // A step is two acts: until the grid is filled, and the rest until the page is quiet (the answer about shared pictures comes in there).
  const steps = async (places) => { const l = [], b = []; for (const p of places) { const n = w.log.length, arg = await topOf(w, p), a = await w.act("fill", () => jump(w, p), { until: FILLED, arg, quiet: false }), r = await w.act("rest", () => sleep(1)); l.push([a, r]); b.push(await count()); if (met.length < PLACES.length) met.push(await here()); asked.push(w.count(/shared-picture-ids/, n)); } badges.push(b); return l; };
  const plain = await steps(PLACES), back = await steps([PLACES[0], PLACES[half], PLACES.at(-1)]);
  const select = await w.act("select", () => w.card(3).click()); await w.page.keyboard.press("Escape"); await w.quiet();
  const wheeled = await wheel(w, 1);
  // Links to single pictures, one in six of those seen on the way (a shared set gives no badge). The second half is shared while the page is open: those badges come with the next new rows.
  const linked = met.map((l) => l.filter((_, i) => i % 6 === 3)), all = [...new Set(linked.flat())], share = async (l) => { for (const id of new Set(l)) await w.api("POST", "/users/me/token", { description: "bench", scope: "READ", resource_type: "picture", resource_id: id }); };
  await w.goto("/"); await share(linked.slice(0, half).flat()); const come = await w.act("badge", () => jump(w, 5), { until: () => !!document.querySelector(".thumbnail-share-badge") });
  await w.goto("/"); const one = await steps(PLACES.slice(0, half)); await share(linked.slice(half).flat().filter((id) => !linked.slice(0, half).flat().includes(id))); const two = await steps(PLACES.slice(half)); await w.shot("u4734-shared");
  for (const id of all) await w.api("DELETE", `/users/me/tokens/by-resource?resource_type=picture&resource_id=${id}`);
  await w.goto("/"); await steps([5, 10]);
  const both = (l, k) => med(l.map(([a, r]) => ({ v: a[k] + r[k] })), "v"), rest = plain.map((l) => l[1]), shared = [...one, ...two];
  return { step_task_ms: both(plain, "task_ms"), rest_task_ms: med(rest, "task_ms"), rest_script_ms: med(rest, "script_ms"), step_script_ms: both(plain, "script_ms"), session_script_ms: tot([...plain, ...back].flat(), "script_ms"), shared_step_script_ms: both(shared, "script_ms"), session_task_ms: tot([...plain, ...back].flat(), "task_ms"),
    shared_step_task_ms: both(shared, "task_ms"), fill_ms: med(plain.map((l) => l[0]), "until_ms"), back_task_ms: both(back, "task_ms"), wheel_task_ms: wheeled.task_ms, frame_max_ms: wheeled.frame_max_ms, select_ms: select.last_ms, badge_ms: come.until_ms,
    _check: [badges, await w.ids()], _notes: { asked, linked: all.length, plain: plain.map((l) => l.map(slim)), shared: shared.map((l) => l.map(slim)), wheel: slim(wheeled), select: slim(select) } };
});
