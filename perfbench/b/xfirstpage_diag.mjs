// The first pictures of a view in a real browser: All media, a filtered view, views that are empty, and views clicked quickly one after the other.
import { existsSync, unlinkSync, writeFileSync } from "node:fs";
import { open, main, arg, median, sum, FILLED, sleep } from "./web_lib.mjs";

const SCRAP = "No pictures in the scrap heap", NONE = "No pictures match the current filters";

// For until, as source texts, because they use FILLED and each other.
const FIRST = `document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId`;
/** The view whose first picture is `id` fills the screen. */
const READY = `(id) => ${FIRST} === String(id) && (${FILLED})(null)`;
/** A filled screen that does not start with picture `old`. */
const OTHER = `(old) => ${FIRST} !== undefined && ${FIRST} !== String(old) && (${FILLED})(null)`;
/** The view is empty and says `text`. */
const EMPTY = `(text) => ${FIRST} === undefined && document.querySelector(".empty-state-title")?.textContent.trim() === text`;
/** The same after a click in a view that already said it: the count that was asked for after the click has answered. */
const EMPTY_AGAIN = `(text) => { const t = window.__web.t0; return t !== null && window.__rec.calls.some((c) => c[0] === "count" && c[2] >= t) && (${EMPTY})(text); }`;

/** Runs in the page before its own code: what the grid showed and when, layout shifts, clicks, and the requests of the grid. */
function recorder() {
  const R = (window.__rec = { seen: [], shifts: [], calls: [], clicks: [] }), last = {}, text = (s) => document.querySelector(s)?.textContent.replace(/\s+/g, " ").trim() ?? "";
  const look = { height: () => document.querySelector(".grid-scroll-wrapper")?.scrollHeight ?? 0, card: () => document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId ?? "", title: () => text(".empty-state-title"), strip: () => text(".filter-strip-count") };
  const frame = () => { const t = performance.now(); for (const k in look) { const v = look[k](); if (v !== last[k]) { last[k] = v; R.seen.push([t, k, v]); } } requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
  addEventListener("pointerdown", (e) => R.clicks.push(e.timeStamp), true);
  const watch = (type, fn) => new PerformanceObserver((l) => l.getEntries().forEach(fn)).observe({ type, buffered: true });
  watch("layout-shift", (e) => R.shifts.push([e.startTime, e.value]));
  watch("resource", (e) => { const m = e.name.match(/\/pictures\/(stream|count)\?(.*)/); if (m) R.calls.push([m[1], m[2], e.startTime, e.responseEnd]); });
}

// What the record of one action says. t0 is the click on the page's clock; the record ends when the view has settled.
const of = (rec, key, t0) => rec.seen.filter((s) => s[1] === key && s[0] >= t0);
/** Milliseconds from t0 until the scroll height is within 1 % of its last value and stays there. */
export const heightTime = (rec, t0) => { const l = rec.seen.filter((s) => s[1] === "height"), end = l.at(-1)[2]; let i = l.length - 1; while (i > 0 && Math.abs(l[i - 1][2] - end) <= end / 100) i--; return Math.max(0, l[i][0] - t0); };
/** Layout shift, in thousandths, from the first card of the new view on. */
export const shiftTime = (rec, t0) => { const card = of(rec, "card", t0).find((s) => s[2] !== ""); return card ? 1000 * sum(rec.shifts.filter((s) => s[0] >= card[0]).map((s) => s[1])) : 0; };
/** The texts that were not true: not "Loading…", not an unknown number and not what the view says in the end. */
export const wrongTexts = (rec, t0) => ["title", "strip"].flatMap((k) => { const l = of(rec, k, t0), end = l.at(-1)?.[2]; return l.map((s) => s[2]).filter((v) => v !== "" && v !== end && v !== "Loading…" && !v.includes("unknown")); });
const call = (rec, t0, kind, re) => { const c = rec.calls.find((c) => c[0] === kind && c[2] >= t0 && re.test(c[1])); if (!c) throw new Error(`no ${kind} request after ${t0}: ${JSON.stringify(rec.calls.slice(-4))}`); return c; };
/** How long the request of the first page took. */
export const pageTime = (rec, t0) => { const c = call(rec, t0, "stream", /(^|&)offset=0(&|$)/); return c[3] - c[2]; };
/** When the count had answered, after the click. */
export const countTime = (rec, t0) => call(rec, t0, "count", /stack_leaders_only=true/)[3] - t0;

const GIVE_UP = `(id) => (${READY})(id) || (window.__web.t0 !== null && performance.now() - window.__web.t0 > 8000)`;
export async function bench() {
  const n = arg.case.pictures, small = n === 2000, large = n === 100_000, flag = arg.lib + "/one-reader";
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, out = {}, check = { wrong_view: [] }, notes = {}, shifts = [], wrong = [], all = {};
  await w.ctx.addInitScript(recorder);
  const keep = (name, value) => (all[name] ||= []).push(value);
  const row = (name) => p.locator("button.sidebar-list-item", { hasText: name }).first(), set = (name) => p.locator(".sidebar-set-item", { hasText: name }).first();
  const tick = (name) => p.locator(".fm-sub-slot .fm-check", { hasText: name }).click();
  const shown = () => p.evaluate(() => { const t = (s) => [...document.querySelectorAll(s)].map((e) => e.textContent.replace(/\s+/g, " ").trim()).join(" + ") || "none"; return `first card ${document.querySelector(".image-card[data-picture-id]")?.dataset.pictureId ?? "none"}, empty text ${t(".empty-state-title")}, filters ${t(".filter-chip")}, view ${t(".sidebar-list-item[aria-current]")}`; });
  const order = () => p.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));

  /** One action, timed. A large view goes on loading for many seconds after its first pictures, so only the small library is waited for. */
  const act = async (name, click, until, a) => {
    await p.evaluate(() => { window.__web.why = null; }); // else a wait that never ends is told with the reason of an earlier one
    const r = await w.act(name, click, { until, arg: a, quiet: small ? undefined : false }).catch(async (e) => { throw new Error(`${name}: ${await shown()}. ${e.message}`); });
    if (!small) await sleep(400);
    const rec = await p.evaluate(() => window.__rec), bad = wrongTexts(rec, r.t0);
    if (bad.length) wrong.push(...bad.map((v) => [name, v]));
    shifts.push(shiftTime(rec, r.t0));
    (notes[name] ||= []).push({ until: Math.round(r.until_ms), count: Math.round(countTime(rec, r.t0)), page: Math.round(rec.calls.find((c) => c[0] === "stream" && c[2] >= r.t0)?.[3] - r.t0), height: Math.round(heightTime(rec, r.t0)), shift: Math.round(shifts.at(-1)), server: r.server_ms, api: r.api, names: r.names });
    return { ...r, rec };
  };
  /** The answer: the first cards of a view, or the text of an empty one, and the number in the filter strip. The same every time. */
  const same = async (name, value) => { const v = JSON.stringify(value); check[name] ??= v; if (check[name] !== v) check.wrong_view.push([name, v]); };
  const filled = async (name) => same(name, [(await order()).slice(0, 12), await p.evaluate(() => document.querySelector(".filter-strip-count")?.textContent.replace(/\s+/g, " ").trim() ?? "")]);

  /** From an empty view to a filled one, and back. The empty view is idle before each click. */
  const times = (prefix, kind, a) => {
    keep(prefix + kind + "_ms", a.until_ms); keep((prefix === "small_" ? "" : prefix) + kind + "_height_ms", heightTime(a.rec, a.t0));
    if (prefix === "" || prefix === "small_") { keep(kind + "_page_ms", pageTime(a.rec, a.t0)); if (small) keep(kind + "_api", a.api); }
  };
  const plain = large ? "" : "small_";
  const toScrap = async (name) => { const a = await act(name, () => row("Scrapheap").click(), EMPTY, SCRAP); await w.quiet(); return a; };
  const allLoop = async (prefix, loops) => {
    for (let i = 0; i < loops; i++) {
      times(prefix, "all", await act(prefix + "all", () => row("All media").click(), READY, first.all)); await filled("all");
      const e = await toScrap(prefix + "scrapheap"); if (small) { keep("empty_ms", e.until_ms); keep("empty_api", e.api); }
    }
  };
  const filterLoop = async (prefix, loops) => {
    for (let i = 0; i < loops; i++) {
      times(prefix, "filter", await act(prefix + "filter", () => tick("Impossible combinations"), READY, first.filter)); await filled("filter");
      await act(prefix + "filter_off", () => tick("Impossible combinations"), EMPTY, NONE); await w.quiet();
    }
  };
  /** From one empty filtered view to another, both idle: nothing but the count and the page of an empty view. */
  const emptyLoop = async (metric, clicks) => { for (let i = 0; i < clicks; i++) { const a = await act(metric, () => tick("No character"), EMPTY_AGAIN, NONE); await w.quiet(); keep(metric, a.until_ms); } };

  // 1. The start of the app, then the empty Scrapheap: it ends the loading of the large view.
  const first = {};
  await p.goto("/", { waitUntil: "domcontentloaded" }); out.start_ms = await p.evaluate(`window.__web.watch(${FILLED}, null)`);
  first.all = (await order())[0]; await toScrap("first_scrapheap");

  // 2. All media, from the empty Scrapheap.
  await allLoop(plain, 3);

  // 3. The filters. Both together match nothing; without the second one the pictures of nobody are left. The menu stays open.
  await w.act("to_all", () => row("All media").click(), { until: READY, arg: first.all, quiet: false });
  await p.getByRole("button", { name: "Filters", exact: true }).click();
  const problems = p.locator(".fm-root .fm-row", { hasText: "Problems" }); if ((await problems.getAttribute("aria-expanded")) !== "true") await problems.click();
  await tick("Impossible combinations"); await tick("No character"); await w.quiet();
  await w.act("learn", () => tick("Impossible combinations"), { until: OTHER, arg: first.all, quiet: false }); first.filter = (await order())[0];
  await tick("Impossible combinations"); await w.quiet(); await w.shot("xfirstpage-empty");
  await filterLoop(plain, 3); await emptyLoop("empty_filter_ms", 2);
  check.empty = await p.evaluate(() => [".empty-state-title", ".filter-strip-count"].map((s) => document.querySelector(s)?.textContent.replace(/\s+/g, " ").trim()));

  // 4. The same over a slow connection (20,000 pictures) and with one database read at a time (100,000 pictures).
  const mode = small ? null : large ? "one_reader_" : "slow_", loops = large ? 1 : 3;
  const slow = (latency, bytes) => w.cdp.send("Network.emulateNetworkConditions", { offline: false, latency, downloadThroughput: bytes, uploadThroughput: bytes });
  if (mode === "slow_") await slow(60, 50 * 125000);
  if (mode === "one_reader_") writeFileSync(flag, "");
  if (mode) await filterLoop(mode, loops);
  if (mode === "one_reader_") await emptyLoop("one_reader_empty_ms", 2);
  if (mode === "slow_") await slow(0, -1);
  if (existsSync(flag)) unlinkSync(flag);
  await p.keyboard.press("Escape"); await p.locator(".fm-root").waitFor({ state: "hidden" });
  const e = await toScrap("filter_to_scrapheap"); if (!small) keep("empty_ms", e.until_ms); // from an empty view, so that nothing is loading
  // "Impossible combinations" stays on when the view changes, and All media would be empty with it. Off here, where nothing is loaded for it.
  const facts = [], quick4 = async () => { for (const l of [set("Set 1"), set("Set 2"), set("Set 1"), row("All media")]) { const b = await l.boundingBox(); await p.mouse.click(b.x + b.width / 2, b.y + b.height / 2); await sleep(80); } };
  const why = () => p.evaluate(() => { const y = window.__web.why; return Array.isArray(y) ? y.map((v) => String(v).replace(/^.*data-picture-id="(\d+)".*$/s, "card $1")).join(" ") : String(y); });
  const lastCount = () => p.evaluate(() => { const c = window.__rec.calls.filter((c) => c[0] === "count").at(-1)[1]; return (c.match(/impossible_tag_source=[^&]*/g) || ["no problem filter"]).join("+"); });
  const round = async (name) => { const old = await why(); await set("Set 1").scrollIntoViewIfNeeded(); const a = await act(name, quick4, GIVE_UP, first.all), c = a.rec.clicks.filter((t) => t >= a.t0); facts.push(`${name}: why before ${old}; ${Math.round(a.until_ms - (c[3] - a.t0))} ms, ${c.length} clicks, ${await shown()}, asked ${await lastCount()}, why ${await why()}`); await toScrap("diag"); };
  await round("ON");
  await p.locator(".filter-strip-clear", { hasText: "Clear all" }).click(); await p.locator(".filter-strip").waitFor({ state: "hidden" }); await w.quiet();
  if (mode === "slow_") await slow(60, 50 * 125000);
  if (mode === "one_reader_") writeFileSync(flag, "");
  if (mode) await allLoop(mode, loops);
  if (mode === "slow_") await slow(0, -1);
  if (existsSync(flag)) unlinkSync(flag);

  await round("OFF");
  // 5. Four views, one click every 80 ms: the pictures of the last one must come, and as soon as before.
  if (small || large) for (let i = 0; i < 2; i++) {
    const quick = async () => { for (const l of [set("Set 1"), set("Set 2"), set("Set 1"), row("All media")]) { const b = await l.boundingBox(); await p.mouse.click(b.x + b.width / 2, b.y + b.height / 2); await sleep(80); } };
    await set("Set 1").scrollIntoViewIfNeeded();
    const a = await act("switch", quick, READY, first.all), clicks = a.rec.clicks.filter((t) => t >= a.t0);
    if (clicks.length !== 4) throw new Error("the page got " + clicks.length + " clicks, not 4");
    keep("switch_ms", a.until_ms - (clicks[3] - a.t0)); if (small) keep("switch_api", a.api);
    await filled("all"); await toScrap("switch_scrapheap");
  }

  // 6. The end of the small library, where the whole view is loaded: no tile is missing or left over.
  if (small) {
    await row("All media").click(); await w.quiet();
    await p.locator(".grid-scroll-wrapper").evaluate((g) => { g.scrollTop = g.scrollHeight; }); await w.quiet(); await w.shot("xfirstpage-end"); check.end = (await order()).slice(-12);
  }

  for (const [name, values] of Object.entries(all)) out[name] = median(values);
  return { ...out, shift: Math.max(...shifts), flash: wrong.length, _check: { d: facts.join(" | ").replaceAll('"', "'"), r: performance.now() }, _notes: { first, wrong, each: notes, server_errors: w.log.filter((r) => r.status >= 400).map((r) => [r.name, r.status]).slice(0, 5) } };
}

if (arg.base) main(bench); // without a server: the functions above can be tried by themselves
