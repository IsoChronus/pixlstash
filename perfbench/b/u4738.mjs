import { open, main, slim, search, step, FILLED, sleep } from "./E2_lib.mjs";
main(async () => {
  const notes = {}, shown = {}; let w;
  const NEW = (id) => { const g = document.querySelector(".grid-scroll-wrapper"); return g.scrollTop < 2 && document.querySelector(".image-grid").getAttribute("aria-busy") !== "true" && !!g.querySelector(`.thumbnail-img[src*="/thumbnails/${id}."]`) && FILLED(null); }; // the first picture of the view, and a full screen
  const until = `(id) => { const FILLED = ${FILLED}; return (${NEW})(id); }`;
  const total = () => w.page.locator(".image-grid").evaluate((e) => Math.round(e.scrollHeight / 100));
  // The first picture of a set's view, asked of the server.
  const firstOf = {}; const top = async (n) => (firstOf[n] ??= (await w.api("GET", `/pictures/stream?set_id=${n}&fields=grid&grid_lite=true&stack_leaders_only=true&sort=DATE&descending=true&offset=0&batch_limit=20`)).pictures[0].id);
  const act = async (name, fn, id, x = {}) => { const a = await w.act(name, fn, { until, arg: id, ...x }); notes[name] = slim(a); shown[name] = [(await w.ids()).slice(0, 20), await total(), await w.page.locator(".notice-card").allInnerTexts()]; return a; };
  const home = async () => { await w.page.locator(".sidebar-list-item", { hasText: "All media" }).first().click(); await w.quiet({ ms: 1000 }); };
  const set = (n) => w.page.locator(".sidebar-set-item").nth(n);
  const session = async (net, tag) => {
    w = await open(net); await w.goto("/"); let t; const r = {}, order = await w.page.locator(".sidebar-set-item").allInnerTexts();
    const ids = []; for (let i = 0; i < 5; i++) ids.push(await top(Number(order[i].match(/Set (\d+)/)[1])));
    r.open = await act("open" + tag, () => set(0).click(), ids[0]);
    r.switch = await act("switch" + tag, async () => { const s = Date.now(); for (let i = 1; i < 5; i++) { if (i === 4) t = Date.now() - s; await set(i).click(); if (i < 4) await sleep(150); } }, ids[4]); r.switch.until_ms -= t; // from the last click
    if (!tag) { r.back = await act("back", () => w.page.goBack(), ids[3]); r.scroll = await step(w, 5); await step(w, 0); }
    await home(); r.search = await w.act("search" + tag, () => search(w, "harbour at dawn")); notes["search" + tag] = slim(r.search); shown["search" + tag] = (await w.ids()).slice(0, 20); await w.shot("u4738-search" + tag);
    await w.page.locator(".clear-search-btn").click(); await w.quiet({ ms: 1500 });
    r.leave = await act("leave_search" + tag, async () => { const s = Date.now(); await search(w, "a boat in the harbour"); await sleep(400); t = Date.now() - s; await set(2).click(); }, ids[2]); r.leave.last_ms -= t; // from the click to the last paint; until_ms can be true too early here
    await w.shot("u4738-left" + tag); shown["errors" + tag] = w.errors.splice(0); await w.close(); return r;
  };
  const fast = await session({}, ""), slow = await session({ net: { latency: 40, mbit: 20 } }, "_slow");
  return { leave_search_ms: slow.leave.last_ms, leave_search_bytes: slow.leave.bytes, switch_slow_ms: slow.switch.until_ms, switch_slow_bytes: slow.switch.bytes, switch_ms: fast.switch.until_ms, switch_server_ms: fast.switch.server_ms,
    open_ms: fast.open.last_ms, open_slow_ms: slow.open.last_ms, back_ms: fast.back.until_ms, search_ms: fast.search.last_ms, scroll_ms: fast.scroll.last_ms, _check: shown, _notes: notes };
});
