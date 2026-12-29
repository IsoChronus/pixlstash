// Experiment, temporary: every form of the early first page (window.__fp) in the same browser and server, one after the other.
import { existsSync, unlinkSync, writeFileSync } from "node:fs";
import { open, main, arg, FILLED, sleep } from "./web_lib.mjs";

/** As in xfirstpage.mjs, which cannot be imported: it starts itself. */
const heightTime = (rec, t0) => { const l = rec.seen.filter((s) => s[1] === "height"), end = l.at(-1)[2]; let i = l.length - 1; while (i > 0 && Math.abs(l[i - 1][2] - end) <= end / 100) i--; return Math.max(0, l[i][0] - t0); };

const V = {
  v0: { early: "never" }, // as develop
  v1: { early: "never", abort: true }, // as #4738
  v2: { early: "always" }, // the branch as it is
  v3: { early: "always", abort: true, countFirst: true, paint: true },
  v4: { early: "guard", abort: true, countFirst: true, paint: true },
  v5: { early: "guard", abort: true, countFirst: true },
  v6: { early: "always", abort: true, countFirst: true, paint: true, hedge: 100 },
  v7: { early: "guard", abort: true, countFirst: true, hold: 60 },
};
const FIRST = `document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId`;
const READY = `(id) => ${FIRST} === String(id) && (${FILLED})(null)`;
const ANY = `() => ${FIRST} !== undefined && (${FILLED})(null)`;
const OTHER = `(old) => ${FIRST} !== undefined && ${FIRST} !== String(old) && (${FILLED})(null)`;
const EMPTY = `(text) => ${FIRST} === undefined && document.querySelector(".empty-state-title")?.textContent.trim() === text`;
const EMPTY_AGAIN = `(text) => { const t = window.__web.t0; return t !== null && window.__rec.calls.some((c) => c[0] === "count" && c[2] >= t) && (${EMPTY})(text); }`;
const SCRAP = "No pictures in the scrap heap", NONE = "No pictures match the current filters";

function recorder() {
  const R = (window.__rec = { seen: [], calls: [], clicks: [] }); let last = -1;
  const frame = () => { const v = document.querySelector(".grid-scroll-wrapper")?.scrollHeight ?? 0; if (v !== last) { last = v; R.seen.push([performance.now(), "height", v]); } requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
  addEventListener("pointerdown", (e) => R.clicks.push(e.timeStamp), true);
  new PerformanceObserver((l) => l.getEntries().forEach((e) => { const m = e.name.match(/\/pictures\/(stream|count)\?(.*)/); if (m) R.calls.push([m[1], m[2], e.startTime, e.responseEnd]); })).observe({ type: "resource", buffered: true });
}

async function bench() {
  const n = arg.case.pictures, flag = arg.lib + "/one-reader", w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, out = {}, got = {};
  await w.ctx.addInitScript(recorder);
  const keep = (k, v) => (got[k] ||= []).push(Math.round(v));
  const row = (name) => p.locator("button.sidebar-list-item", { hasText: name }).first(), set = (name) => p.locator(".sidebar-set-item", { hasText: name }).first();
  const tick = (name) => p.locator(".fm-sub-slot .fm-check", { hasText: name }).click();
  const first = () => p.evaluate(`Number(${FIRST})`);
  const act = async (key, click, until, a) => {
    const r = await w.act(key, click, { until, arg: a, quiet: false }).catch((e) => { throw new Error(key + ": " + e.message); });
    await sleep(300); return { ...r, rec: await p.evaluate(() => window.__rec) };
  };
  const toScrap = async () => { await act("scrap", () => row("Scrapheap").click(), EMPTY, SCRAP); await w.quiet(); };
  const use = async (v) => { await p.evaluate((f) => { window.__fp = f; const R = window.__rec; R.calls = []; R.clicks = []; R.seen = R.seen.slice(-1); }, V[v]); };
  const one = (key, a) => { keep(key + "_ms", a.until_ms); keep(key + "_h", heightTime(a.rec, a.t0)); keep(key + "_cpu", a.server_ms); };
  const variants = arg.switches ? Object.keys(V) : ["v0"], orders = [variants, [...variants].reverse()];

  await p.goto("/", { waitUntil: "domcontentloaded" }); await p.evaluate(`window.__web.watch(${FILLED}, null)`);
  const all = (out.first_all = await first()); await toScrap();
  const warm = async () => { for (const l of [set("Set 1"), set("Set 2"), row("All media")]) { await l.scrollIntoViewIfNeeded(); await act("warm", () => l.click(), ANY); await toScrap(); } };
  await act("learn", () => set("Set 1").click(), ANY); const set1 = await first(); await toScrap(); await warm();

  // A. Views: alone, out of a view that is still loading, and four quick clicks at four rhythms and with an empty browser cache.
  for (const order of orders) for (const v of order) {
    const k = (s) => v + "_" + s;
    await use(v); one(k("all"), await act("all", () => row("All media").click(), READY, all)); await toScrap();
    await use(v); one(k("set"), await act("set", () => set("Set 1").click(), READY, set1)); await toScrap();
    await use(v); await act("from", () => row("All media").click(), READY, all); await use(v);
    const b = await act("busy", () => set("Set 1").click(), READY, set1); keep(k("busy_ms"), b.until_ms); keep(k("busy_cpu"), b.server_ms); await toScrap();
    for (const gap of [80, 160, 320, 640, "cold"]) {
      if (gap === "cold") await w.cdp.send("Network.clearBrowserCache");
      await set("Set 1").scrollIntoViewIfNeeded(); await use(v);
      const quick = async () => { for (const l of [set("Set 1"), set("Set 2"), set("Set 1"), row("All media")]) { const b = await l.boundingBox(); await p.mouse.click(b.x + b.width / 2, b.y + b.height / 2); await sleep(gap === "cold" ? 80 : gap); } };
      const a = await act("g" + gap, quick, READY, all); if (a.rec.clicks.length !== 4) throw new Error("clicks: " + a.rec.clicks.length);
      keep(k(`g${gap}_ms`), a.t0 + a.until_ms - a.rec.clicks[3]); keep(k(`g${gap}_cpu`), a.server_ms); await toScrap();
    }
    await warm();
  }

  // B. Filters: from an empty view to a filled one, and from an empty one to an empty one.
  await act("to_all", () => row("All media").click(), READY, all);
  await p.getByRole("button", { name: "Filters", exact: true }).click();
  const problems = p.locator(".fm-root .fm-row", { hasText: "Problems" }); if ((await problems.getAttribute("aria-expanded")) !== "true") await problems.click();
  await tick("Impossible combinations"); await tick("No character"); await w.quiet();
  await act("learn", () => tick("Impossible combinations"), OTHER, all); const filtered = await first(); await tick("Impossible combinations"); await w.quiet();
  const slow = (latency, bytes) => w.cdp.send("Network.emulateNetworkConditions", { offline: false, latency, downloadThroughput: bytes, uploadThroughput: bytes });
  for (const mode of n === 100_000 ? ["", "1r_"] : n === 20_000 ? ["", "slow_"] : [""]) {
    if (mode === "1r_") writeFileSync(flag, ""); if (mode === "slow_") await slow(60, 50 * 125000);
    for (const order of orders) for (const v of order) {
      await use(v); one(`${v}_${mode}filter`, await act("filter", () => tick("Impossible combinations"), READY, filtered));
      await act("off", () => tick("Impossible combinations"), EMPTY, NONE); await w.quiet();
      for (let i = 0; i < 2; i++) { await use(v); const a = await act("empty", () => tick("No character"), EMPTY_AGAIN, NONE); await w.quiet(); keep(`${v}_${mode}empty_ms`, a.until_ms); }
    }
    if (existsSync(flag)) unlinkSync(flag); if (mode === "slow_") await slow(0, -1);
  }
  for (const [k, l] of Object.entries(got)) out[k] = l.join("/");
  return { ...out, _check: { all } };
}

main(bench);
