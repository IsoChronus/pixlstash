import { open, main, arg, median, proxy, sleep, wheel, FILLED, sum, serverCpu } from "./web_lib.mjs";
// The picture n of the walk is on screen, decoded: the first card is the newest picture.
const SHOWN = (id) => { const i = document.querySelector(".lightbox-media-inner img"); return !!(i && i.src.includes(`/pictures/${id}.`) && i.complete && i.naturalWidth > 0); };
const media = (l) => l.filter((r) => /\/pictures\/\d+\.\w+|\/thumbnails\/\d+/.test(r.url));
main(async () => {
  const { latency, mbit, pictures: N } = arg.case; let first = true;
  const p = await proxy({ headers: (h, url) => { if (first && /\/thumbnails\/\d+/.test(url) && h["cache-control"]) h["cache-control"] = h["cache-control"].replace("max-age=3600", "max-age=1"); } });
  const visit = async (name) => {
    const w = await open({ base: p.base, persistent: arg.tmp + "/browser", net: latency || mbit ? { latency, mbit } : null }), step = async (key, id) => (await w.act(name + " " + key, () => w.page.keyboard.press(key), { until: SHOWN, arg: id })).until_ms;
    const t = Date.now(), g = await w.goto("/"); const filled = await w.page.evaluate(() => performance.getEntriesByType("resource").filter((e) => /thumbnails\/\d+/.test(e.name)).reduce((m, e) => Math.max(m, e.responseEnd), 0));
    const open1 = await w.act(name + " open", () => w.card(0).dblclick(), { until: SHOWN, arg: N }), right = [], back = [];
    for (let i = 1; i <= 8; i++) right.push(await step("ArrowRight", N - i));
    const b0 = w.log.length; for (let i = 7; i >= 0; i--) back.push(await step("ArrowLeft", N - i));
    const b1 = w.log.length; await w.page.keyboard.press("Escape"); await w.quiet();
    const scroll = await w.act(name + " scroll", () => wheel(w, 4), { until: FILLED, arg: 2500 });
    const n = (l, s) => l.filter((r) => r.status === s && r.sent).length, seen = media(w.log), backLog = media(w.log.slice(b0, b1));
    return { w, grid_ms: filled, open_ms: open1.until_ms, right, back, scroll_ms: scroll.until_ms, bytes: sum(seen.map((r) => r.bytes)), back_bytes: sum(backLog.map((r) => r.bytes)), back_asked: [n(backLog, 200), n(backLog, 304), backLog.length], answers: [n(seen, 200), n(seen, 304), seen.length], ms: Date.now() - t, ready: g.ready_ms };
  };
  const cpu = async (f) => { const a = serverCpu(), r = await f(); r.server_ms = serverCpu() - a; return r; };
  const a = await cpu(() => visit("first")); await a.w.close(); await sleep(1500); first = false;
  const b = await cpu(() => visit("again")), w = b.w;
  // Turned in another window between two looks: the grid and the picture must show the turn, and four turns give the first address again.
  const size = () => w.page.evaluate(() => { const i = document.querySelector(".lightbox-media-inner img"); return [i.naturalWidth, i.naturalHeight, i.src.split("?")[1] || ""]; });
  await w.page.locator(".grid-scroll-wrapper").evaluate((e) => { e.scrollTop = 0; }); await w.quiet();
  const looks = [], turn = async () => { const r = await w.api("POST", "/pictures/rotate", { picture_ids: [N - 2], direction: "cw" }); await w.quiet({ ms: 1500 }); return r.rotated_picture_ids; };
  const look = async () => { await w.card(2).dblclick(); await w.page.waitForFunction(SHOWN, N - 2); await w.quiet(); looks.push(await size()); await w.shot(`f244-${looks.length}`); await w.page.keyboard.press("Escape"); await w.quiet(); };
  await look(); for (let i = 0; i < 2; i++) { looks.push(await turn()); await look(); } looks.push(await turn(), await turn()); await look();
  p.close(); const m = (v) => median(v), slim = (v) => ({ ...v, w: 0 });
  return { back_bytes: a.back_bytes, back_ms: m(a.back), again_bytes: b.bytes, again_grid_ms: b.grid_ms, again_scroll_ms: b.scroll_ms, again_step_ms: m([b.open_ms, ...b.right]), again_server_ms: b.server_ms,
    first_grid_ms: a.grid_ms, first_step_ms: m([a.open_ms, ...a.right]), first_bytes: a.bytes - a.back_bytes, _check: [looks], _notes: { first: slim(a), again: slim(b) } };
});
