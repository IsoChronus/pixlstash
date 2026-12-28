import { open, main, median } from "./web_lib.mjs";
main(async () => {
  const w = await open({ storage: { "pixlstash:statsSidebarOpen": "true" } });
  await w.goto("/"); const root = ".stats-sidebar";
  // Shift+click from the first card to card n: the whole range, as a user does it.
  const range = async (n) => { await w.card(0).click(); await w.quiet(); return w.act("range " + n, async () => { await w.card(n - 1).click({ modifiers: ["Shift"] }); return w.page.locator(".selection-count").first().textContent(); }, { root }); };
  const clear = async () => { await w.page.keyboard.press("Escape"); await w.quiet(); };
  const one = []; for (const i of [2, 5, 9]) one.push(await w.act("one", () => w.card(i).click(), { root }));
  await clear();
  const ten = []; for (let i = 0; i < 3; i++) { ten.push(await range(10)); if (i < 2) await clear(); }
  const text10 = await w.text(root); await clear();
  const from = w.log.length, all = await w.act("all", () => w.select("all"), { root }), text = await w.text(root), ids = await w.ids();
  await w.shot("f274-all");
  const reads = w.log.slice(from).filter((r) => /tag_predictions/.test(r.url)), meta = reads.filter((r) => /include_meta=1/.test(r.url)).length;
  const change = await w.act("change", () => w.card(1).click({ modifiers: ["ControlOrMeta"] }), { root }); // one card fewer
  const event = await w.act("event", () => w.api("POST", `/pictures/${ids[5]}/tags`, { tag: "bench event" }), { root }), text2 = await w.text(root);
  const slim = (a) => ({ api: a.api, last_ms: a.last_ms, free_ms: a.free_ms, blocked_ms: a.blocked_ms, server_ms: a.server_ms, bytes: a.bytes, extra: a.extra, names: a.names });
  return { meta, bytes: all.bytes, server_ms: all.server_ms, all_ms: all.free_ms, change_ms: change.free_ms, event_ms: event.free_ms, ten_ms: median(ten.map((a) => a.free_ms)), one_ms: median(one.map((a) => a.free_ms)), api: all.api,
    _check: [all.extra, ten[0].extra, text10, text, text2], _notes: { all: slim(all), change: slim(change), event: slim(event), ten: ten.map(slim), one: one.map(slim), reads: reads.length } };
});
