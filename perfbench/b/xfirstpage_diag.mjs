// Diagnosis, temporary: four views clicked quickly, at four rhythms. Where does the time after the last click go?
import { open, main, arg, median, FILLED, sleep } from "./web_lib.mjs";

const FIRST = `document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId`;
const READY = `(id) => ${FIRST} === String(id) && (${FILLED})(null)`;
const ANY = `() => ${FIRST} !== undefined && (${FILLED})(null)`;
const EMPTY = `(text) => ${FIRST} === undefined && document.querySelector(".empty-state-title")?.textContent.trim() === text`;

function recorder() {
  const R = (window.__rec = { cards: [], calls: [], thumbs: [], clicks: [] }); let last = "";
  const frame = () => { const v = document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId ?? ""; if (v !== last) { last = v; R.cards.push([performance.now(), v]); } requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
  addEventListener("pointerdown", (e) => R.clicks.push(e.timeStamp), true);
  new PerformanceObserver((l) => l.getEntries().forEach((e) => {
    const m = e.name.match(/\/pictures\/(stream|count)\?(.*)/);
    if (m) R.calls.push([m[1], m[2], e.startTime, e.responseEnd, e.requestStart]); else if (/\/thumbnails\/\d+/.test(e.name)) R.thumbs.push([e.startTime, e.responseEnd]);
  })).observe({ type: "resource", buffered: true });
}

async function bench() {
  const large = arg.case.pictures > 2000, w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, out = {};
  await w.ctx.addInitScript(recorder);
  const row = (name) => p.locator("button.sidebar-list-item", { hasText: name }).first(), set = (name) => p.locator(".sidebar-set-item", { hasText: name }).first();
  const first = () => p.evaluate(`Number(${FIRST})`);
  const toScrap = async () => { await w.act("scrap", () => row("Scrapheap").click(), { until: EMPTY, arg: "No pictures in the scrap heap", quiet: false }); await w.quiet(); };
  await p.goto("/", { waitUntil: "domcontentloaded" }); await p.evaluate(`window.__web.watch(${FILLED}, null)`);
  const all = (out.first_all = await first()); await toScrap();
  // Each view by itself: how long it takes, and whether its first card is another one than that of All media.
  for (const [k, l] of [["all", row("All media")], ["set1", set("Set 1")], ["set2", set("Set 2")]]) {
    const t = [];
    for (let i = 0; i < 3; i++) { await l.scrollIntoViewIfNeeded(); t.push((await w.act(k, () => l.click(), { until: ANY, quiet: false })).until_ms); out["first_" + k] = await first(); await toScrap(); }
    out["alone_" + k] = Math.round(median(t));
  }

  for (const gap of [80, 160, 320, 640]) {
    const got = {}, keep = (k, v) => (got[k] ||= []).push(v);
    for (let i = 0; i < 4; i++) {
      await set("Set 1").scrollIntoViewIfNeeded(); await p.evaluate(() => { const R = window.__rec; R.cards = []; R.calls = []; R.thumbs = []; R.clicks = []; });
      const quick = async () => { for (const l of [set("Set 1"), set("Set 2"), set("Set 1"), row("All media")]) { const b = await l.boundingBox(); await p.mouse.click(b.x + b.width / 2, b.y + b.height / 2); await sleep(gap); } };
      const a = await w.act("g" + gap, quick, { until: READY, arg: all, quiet: false }); await sleep(300);
      const rec = await p.evaluate(() => window.__rec), t = rec.clicks[3], end = a.t0 + a.until_ms;
      if (rec.clicks.length !== 4) throw new Error("clicks: " + rec.clicks.length);
      const pages = rec.calls.filter((c) => c[0] === "stream" && /(^|&)offset=0(&|$)/.test(c[1])), counts = rec.calls.filter((c) => c[0] === "count" && /stack_leaders_only=true/.test(c[1])), mine = (l) => l.find((c) => c[2] >= t - 2 && !/set_id/.test(c[1])) ?? [];
      keep("ms", end - t); keep("span", t - a.t0);
      keep("drawn", rec.cards.filter((c) => c[1] !== "" && c[1] !== String(all)).length); // left views whose pictures were drawn
      keep("pages", pages.length); keep("counts", counts.length); keep("counts_all", rec.calls.filter((c) => c[0] === "count").length);
      for (const [k, c] of [["count", mine(counts)], ["page", mine(pages)]]) { keep(k + "_start", c[2] - t); keep(k + "_sent", c[4] - t); keep(k + "_end", c[3] - t); }
      keep("card", (rec.cards.filter((c) => c[1] === String(all)).at(-1)?.[0] ?? NaN) - t);
      keep("thumbs_old", rec.thumbs.filter((x) => x[0] < t).length); keep("thumbs_open", rec.thumbs.filter((x) => x[0] < t && x[1] > t).length); keep("thumbs_new", rec.thumbs.filter((x) => x[0] >= t && x[0] < end).length);
      keep("server", a.server_ms); keep("task", a.task_ms); keep("script", a.script_ms); keep("layout", a.layout_ms);
      await toScrap();
    }
    for (const [k, v] of Object.entries(got)) out[`g${gap}_${k}`] = Math.round(median(v));
    out[`g${gap}_each`] = got.ms.map(Math.round).join("/");
  }
  return { ...out, large, _check: { all } };
}

main(bench);
