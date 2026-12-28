// Diagnosis: quick clicks as in step 5 of xfirstpage.mjs, many rounds, and the state of every tile that is not loaded afterwards.
import { open, main, FILLED, sleep } from "./web_lib.mjs";
const FIRST = `document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId`;
const READY = `(id) => ${FIRST} === String(id) && (${FILLED})(null)`;
function recorder() {
  window.__img = [];
  for (const k of ["load", "error"]) addEventListener(k, (e) => { if (e.target?.tagName === "IMG") window.__img.push([Math.round(performance.now()), k, Number(e.target.src.match(/thumbnails\/(\d+)/)?.[1]), e.target.isConnected, e.target.naturalWidth]); }, true);
}
const look = () => {
  const g = document.querySelector(".grid-scroll-wrapper"), b = g.getBoundingClientRect();
  const l = [...g.querySelectorAll(".image-card")].filter((c) => { const r = c.getBoundingClientRect(); return r.bottom > b.top + 2 && r.top < b.bottom - 2; });
  return l.map((c, at) => { const i = c.querySelector(".thumbnail-img"), id = Number(c.dataset.pictureId);
    return { at, id, img: !!i, complete: i?.complete, nw: i?.naturalWidth, shown: i ? getComputedStyle(i).display : null, broken: !!c.querySelector(".thumbnail-placeholder"), src: i?.currentSrc || i?.src, ev: window.__img.filter((e) => e[2] === id).slice(-6) }; });
};
main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, reqs = [], byId = new Map(), said = [], out = { stuck_80: 0, stuck_300: 0, stuck_single: 0 }, notes = { rounds: [] };
  await w.ctx.addInitScript(recorder);
  p.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") said.push([Date.now(), m.text().slice(0, 160)]); });
  const ms = (e) => Math.round(e.timestamp * 1000);
  w.cdp.on("Network.requestWillBeSent", (e) => { const m = e.request.url.match(/thumbnails\/(\d+)\.webp/); const r = { id: m && Number(m[1]), url: e.request.url.split("/api/v1").pop().slice(0, 120), t: ms(e), state: "open", wall: Date.now() }; byId.set(e.requestId, r); reqs.push(r); });
  w.cdp.on("Network.requestServedFromCache", (e) => { const r = byId.get(e.requestId); if (r) r.mem = true; });
  w.cdp.on("Network.responseReceived", (e) => { const r = byId.get(e.requestId); if (r) { r.status = e.response.status; r.disk = e.response.fromDiskCache; } });
  w.cdp.on("Network.loadingFinished", (e) => { const r = byId.get(e.requestId); if (r) { r.state = "done"; r.end = ms(e); } });
  w.cdp.on("Network.loadingFailed", (e) => { const r = byId.get(e.requestId); if (r) { r.state = e.canceled ? "cancelled" : "failed"; r.why = e.errorText; r.end = ms(e); } });
  const row = (name) => p.locator("button.sidebar-list-item", { hasText: name }).first(), set = (name) => p.locator(".sidebar-set-item", { hasText: name }).first();
  await p.goto("/", { waitUntil: "domcontentloaded" }); await p.evaluate(`window.__web.watch(${FILLED}, null)`);
  const first = await p.evaluate(FIRST); await w.quiet();
  notes.first = first; notes.set1 = null;
  const scrap = async () => { await row("Scrapheap").click(); await sleep(300); await w.quiet({ ms: 400 }); };
  await scrap();
  const round = async (kind, gap) => {
    const from = reqs.length, wall = Date.now(), said0 = said.length;
    await set("Set 1").scrollIntoViewIfNeeded();
    const l = kind === "single" ? [row("All media")] : [set("Set 1"), set("Set 2"), set("Set 1"), row("All media")];
    for (const x of l) { const b = await x.boundingBox(); await p.mouse.click(b.x + b.width / 2, b.y + b.height / 2); await sleep(gap); }
    let ok = false; const end = Date.now() + 10000;
    while (!ok && Date.now() < end) { ok = await p.evaluate(`(${READY})(${JSON.stringify(first)})`); if (!ok) await sleep(50); }
    const took = Date.now() - wall, mine = reqs.slice(from).filter((r) => r.id), n = (f) => mine.filter(f).length;
    const res = { kind, gap, ok, took, thumbs: mine.length, done: n((r) => r.state === "done"), cancelled: n((r) => r.state === "cancelled"), failed: n((r) => r.state === "failed"), open: n((r) => r.state === "open"), bad: n((r) => r.status >= 400), mem: n((r) => r.mem), disk: n((r) => r.disk), said: said.slice(said0).slice(0, 3), said_n: said.length - said0 };
    if (!ok) {
      out["stuck_" + (kind === "single" ? "single" : gap)]++;
      const tiles = await p.evaluate(look), open = tiles.filter((t) => !(t.complete && t.nw > 0)), t0 = mine[0]?.t ?? 0;
      res.tiles = tiles.length; res.empty = open.length; res.why = await p.evaluate(() => JSON.stringify(window.__web.why)?.slice(0, 80));
      res.kinds = open.reduce((a, t) => { const k = `img=${t.img} complete=${t.complete} nw=${t.nw} display=${t.shown} broken=${t.broken}`; a[k] = (a[k] || 0) + 1; return a; }, {});
      const hist = (id) => mine.filter((r) => r.id === id).map((r) => [r.t - t0, r.end ? r.end - t0 : null, r.state, r.status, r.mem ? "mem" : r.disk ? "disk" : "net", r.why || "", r.url.split("?")[1]]);
      res.examples = open.slice(0, 4).map((t) => ({ ...t, hist: hist(t.id) }));
      res.loaded = tiles.filter((t) => t.complete && t.nw > 0).slice(0, 2).map((t) => ({ ...t, hist: hist(t.id) }));
      res.last = open.reduce((a, t) => { const h = hist(t.id).at(-1), k = h ? `${h[2]} ${h[3]} ${h[4]} ${h[5]}` : "never asked"; a[k] = (a[k] || 0) + 1; return a; }, {});
      // The same address asked again: by fetch, by a new image, and by the same element.
      if (open[0]?.src) res.again = await p.evaluate(async ([src, id]) => {
        const f = await fetch(src).then((r) => r.status, (e) => String(e)), i = new Image(); i.src = src; const n = await Promise.race([i.decode().then(() => "ok " + i.naturalWidth, (e) => String(e)), new Promise((r) => setTimeout(() => r("no answer in 3 s"), 3000))]);
        const same = document.querySelector(`.image-card[data-picture-id="${id}"] .thumbnail-img`); return { fetch: f, image: n, tile_after: same && [same.complete, same.naturalWidth] }; }, [open[0].src, open[0].id]);
      await sleep(3000); const later = (await p.evaluate(look)).filter((t) => !(t.complete && t.nw > 0)).length; res.empty_3s_later = later;
    }
    notes.rounds.push(res); await scrap();
  };
  for (let i = 0; i < 12; i++) { await round("quick", 80); if (i % 3 === 0) { await round("quick", 300); await round("single", 80); } }
  return { ...out, _check: { ok: true }, _notes: notes };
});
