import { open, main, slim, med, tot, median, sum, search, jump, topOf, FILLED, sleep } from "./E2_lib.mjs";
main(async () => {
  const notes = {}, checks = {}; let w = await open(); const p = () => w.page;
  const TH = /^GET \/pictures\/thumbnails\/#\.webp$/, thumbs = (from) => { const l = w.log.slice(from).filter((q) => TH.test(q.name) && q.sent), ids = new Set(l.map((q) => q.url.match(/thumbnails\/(\d+)/)[1])); return { sent: l.length, pictures: ids.size, urls: new Set(l.map((q) => q.url)).size, bytes: sum(l.map((q) => q.bytes)) }; };
  const act = async (name, fn, x = {}) => { const from = w.log.length, a = await w.act(name, fn, { until: FILLED, arg: null, ...x }); a.th = thumbs(from); (notes[name] ??= []).push({ ...slim(a), ...a.th }); return a; };
  const load = await w.goto("/"); load.th = thumbs(0); notes.load = { ...slim(load), ...load.th }; await w.shot("u4731-load"); checks.start = (await w.ids()).slice(0, 40);
  const places = [5, 10, 15, 20, 25], fills = []; for (const x of places) fills.push(await act("fill", () => jump(w, x), { arg: await topOf(w, x) }));
  checks.scrolled = (await w.ids()).slice(0, 40); for (const x of [0, 10]) await act("back", () => jump(w, x), { arg: await topOf(w, x) });
  // One page of the listing as the page itself asked for it, ten times.
  const url = w.log.filter((q) => /\/pictures\/stream\?/.test(q.url)).sort((a, b) => b.bytes - a.bytes)[0].url.split("/api/v1")[1], stream = [];
  for (let i = 0; i < 10; i++) stream.push(await w.act("stream", () => w.page.evaluate(async (u) => { const r = await fetch(u, { cache: "no-store" }); window.__n = (await r.arrayBuffer()).byteLength; }, "/api/v1" + url), { quiet: { ms: 150 } }));
  const bytes = await w.page.evaluate(() => window.__n), ms = stream.map((a) => a.slow[0]?.[1] ?? 0); notes.stream = { url, bytes, ms, server: stream.map((a) => a.server_ms) };
  await jump(w, 0); await w.quiet(); const badge = p().locator('.thumbnail-card [data-testid="stack-badge"]').first(); notes.stackBadge = await badge.count();
  const stack = await act("stack", () => badge.click(), { until: undefined }); await w.shot("u4731-stack"); checks.stack = (await w.ids()).slice(0, 12);
  const set = await act("set", () => p().locator(".sidebar-set-item").first().click(), { until: undefined }); checks.set = (await w.ids()).slice(0, 40);
  await act("home", () => p().locator(".sidebar-list-item", { hasText: "All media" }).first().click(), { until: undefined });
  const found = await act("search", () => search(w, "harbour at dawn"), { until: undefined, quiet: { ms: 1000 } }); await w.shot("u4731-search"); checks.search = (await w.ids()).slice(0, 40); await w.close();
  // The same scrolling over a slow line.
  w = await open({ net: { latency: 40, mbit: 20 } }); await w.goto("/"); const slow = []; for (const x of places) slow.push(await act("slow_fill", () => jump(w, x), { arg: await topOf(w, x) })); await w.close();
  const all = [load, ...fills]; const per = sum(all.map((a) => a.th.sent)) / sum(all.map((a) => a.th.pictures));
  return { sent_per_picture: per, load_thumb_bytes: load.th.bytes, scroll_thumb_bytes: sum(fills.map((a) => a.th.bytes)), scroll_server_ms: tot(fills, "server_ms"), load_ms: load.ready_ms, fill_ms: med(fills, "until_ms"), slow_fill_ms: med(slow, "until_ms"), full_ms: load.quiet_ms,
    stream_ms: median(ms), stream_server_ms: med(stream, "server_ms"), stream_bytes: bytes, stack_ms: stack.last_ms, set_ms: set.last_ms, search_ms: found.last_ms, search_sent_per_picture: found.th.sent / Math.max(1, found.th.pictures), _check: checks, _notes: notes };
});
