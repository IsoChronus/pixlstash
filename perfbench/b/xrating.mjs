// Ratings by key in the grid of the whole library, a tag while the panel shows a picture, and batches of text recognition: what the sidebar reads.
import { renameSync, writeFileSync } from "node:fs";
import { open, main, arg, median, sleep, isApi } from "./web_lib.mjs";

const HEART = '[data-guide="browse-inspect.favourites"]', SMART = '[data-testid="set-smart-icon"]', INBOX = '[data-testid="inbox-count"]', PANEL = ".tb-stats-btn";
// In the page: the number on the sidebar row that holds `sel`, and the number on the n-th statistics tile (NaN while there is none).
const ROW = (sel) => { for (let e = document.querySelector(sel); e; e = e.parentElement) { const c = e.matches(".sidebar-list-count") ? e : e.querySelector(".sidebar-list-count"); if (c) return Number(c.textContent.replace(/\D/g, "") || NaN); } return NaN; };
const TILE = (n) => Number(document.querySelectorAll(".stats-tile-value")[n]?.textContent.replace(/\D/g, "") || NaN);
const ROW_IS = `([sel, want]) => (${ROW})(sel) === want`, TILE_IS = `([n, want]) => (${TILE})(n) === want`, TILE_THERE = `(n) => (${TILE})(n) >= 0`;
const DETAILS = async (id) => { const t = performance.now(), r = await fetch(`/api/v1/pictures/${id}/metadata`, { cache: "no-store" }); await r.json(); if (!r.ok) throw new Error("details: " + r.status); return performance.now() - t; };
// The answers that a sidebar refresh asks for. The Inbox count and the import folders have a timer of their own.
const SIDEBAR = (q) => isApi(q) && !q.poll && !/[?&]inbox=|\/import-folders/.test(q.url);

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, out = {}, check = { steps: [] }, notes = {}, { parts, pictures } = arg.case;
  const keep = (a) => { (notes[a.name] ||= []).push({ until: Math.round(a.until_ms ?? 0), script: Math.round(a.script_ms), long: Math.round(a.long_ms), server: a.server_ms, api: a.api, names: a.names }); return a; };
  const act = async (name, fn, x) => keep(await w.act(name, fn, x));
  const card = (id) => p.locator(`.image-card[data-picture-id="${id}"]`), row = (sel) => p.evaluate(ROW, sel);
  /** Every number of the sidebar and the statistics after a step: equal in both arms once the page is quiet. */
  const step = async (name) => { check.steps.push([name, await p.locator(".sidebar-list-count").allTextContents(), await p.locator(".stats-tile-value").allTextContents()]); };
  const pick = async (id) => { await card(id).click(); await w.quiet(); };
  /** A batch of text recognition ends: the server sends the event that it sends then. */
  const batch = () => { writeFileSync(arg.lib + "/text.new", JSON.stringify([1, 2, 3, 4])); renameSync(arg.lib + "/text.new", arg.lib + "/text-read"); };
  /** One star for each of `ids` with the same key, one every `every` ms; with `probe`, other pictures' details are asked for beside them. */
  const stars = async (name, ids, key, every, probe) => {
    await pick(ids[0]); const soon = [], late = [], asked = [];
    const a = await act(name, async () => {
      const t0 = Date.now();
      for (const [i, id] of ids.entries()) {
        if (i) await p.keyboard.press("ArrowRight");
        const stored = probe && p.waitForResponse((r) => r.url().endsWith("/pictures/apply-scores"));
        await p.keyboard.press(key);
        if (probe) for (const [wait, list, other] of [[50, soon, 101 + i], [880, late, 201 + i]]) asked.push(stored.then(() => sleep(wait)).then(() => p.evaluate(DETAILS, other)).then((ms) => list.push(ms)));
        await sleep(Math.max(0, t0 + (i + 1) * every - Date.now()));
      }
      await Promise.all(asked);
    }, { quiet: { ms: 1800 } });
    return { ...a, api: a.api - asked.length, soon, late };
  };

  await w.goto("/"); await w.quiet({ ms: 1800 });
  const order = await p.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
  const singles = order.filter((id) => (id - 1) % 18 > 3 && id > pictures - 60); check.order = order.slice(0, 20); // the others lead a stack
  if (order.length < 20 || singles.length < 18) throw new Error(`only ${order.length} cards are drawn, ${singles.length} of them alone`);
  await step("open");

  // 1. A star. The first of the visit is not counted: the rule of the smart set is applied after it for the first time.
  await pick(order[0]); await act("first_star", () => p.keyboard.press("1"), { quiet: { ms: 4000 } });
  const from = w.log.length, one = await act("star", () => p.keyboard.press("2"), { quiet: { ms: 1800 } }), log = w.log.slice(from);
  const rated = log.find((q) => q.url.endsWith("/pictures/apply-scores")); if (!rated) throw new Error("no star was sent");
  out.star_api = one.api; out.star_cpu_ms = one.server_ms; out.settled_ms = Math.max(...log.filter(SIDEBAR).map((q) => q.end)) - rated.t; await step("star");

  if (parts.includes("ten")) {
    // 2. Ten stars in a row, slowly and quickly.
    const slow = await stars("ten", order.slice(0, 10), "3", 1000, true); await step("ten");
    out.ten_api = slow.api; out.ten_cpu_ms = slow.server_ms; out.ten_page_ms = slow.task_ms; out.other_ms = median(slow.soon); out.later_ms = median(slow.late);
    notes.probes = { soon: slow.soon.map(Math.round), late: slow.late.map(Math.round) };
    out.fast_cpu_ms = (await stars("fast", order.slice(10, 20), "2", 333)).server_ms; await step("fast");
    // 3. Two hearts, then five stars for a picture that the smart set does not hold yet.
    const hearts = [];
    for (const id of singles.slice(0, 2)) { await pick(id); const n = await row(HEART); hearts.push((await act("heart", () => p.keyboard.press("h"), { until: ROW_IS, arg: [HEART, n + 1], quiet: { ms: 1800 } })).until_ms); }
    out.heart_ms = median(hearts); await step("hearts");
    await pick(singles[2]); const n = await row(SMART);
    out.smart_ms = (await act("smart", () => p.keyboard.press("5"), { until: ROW_IS, arg: [SMART, n + 1], quiet: { ms: 1800 } })).until_ms; await step("smart");
  }

  if (parts.includes("stats")) {
    // 4. The panel opens on the statistics, then shows a picture while another one gets a tag, then shows the statistics again.
    await p.keyboard.press("Escape"); await w.quiet();
    out.first_ms = (await act("first_stats", () => p.locator(PANEL).first().click(), { until: TILE_THERE, arg: 0 })).until_ms; await step("statistics");
    const tags = await p.evaluate(TILE, 1); await pick(order[0]);
    const tag = await act("tag", () => w.api("POST", `/pictures/${singles[17]}/tags`, { tag: "bench tag" }), { quiet: { ms: 2600 } });
    out.tag_stats = Object.entries(tag.names).reduce((s, [k, v]) => s + (k.endsWith("/pictures/stats") ? v : 0), 0); out.tag_cpu_ms = tag.server_ms;
    out.back_ms = (await act("back", () => p.keyboard.press("Escape"), { until: TILE_IS, arg: [1, tags + 1] })).until_ms; await step("back");
    await w.shot("xrating-statistics"); await p.locator(PANEL).first().click(); await w.quiet();
  }

  if (parts.includes("text")) {
    // 5. Text is read in pictures in the background, then a picture leaves the Inbox: once alone, once while more text is read.
    const text = await act("text", async () => { for (let i = 0; i < 5; i++) { batch(); await sleep(1700); } }, { quiet: { ms: 1800 } });
    out.text_api = text.api; out.text_cpu_ms = text.server_ms; await step("text");
    const file = async (name, id, beside) => { const n = await row(INBOX); return (await act(name, async () => { await w.api("POST", `/picture_sets/1/members/${id}`); await beside?.(); }, { until: ROW_IS, arg: [INBOX, n - 1], quiet: { ms: 1800 } })).until_ms; };
    out.filed_ms = await file("filed", singles[15]); await step("filed");
    out.filed_busy_ms = await file("filed_busy", singles[16], async () => { for (let i = 0; i < 8; i++) { batch(); await sleep(500); } }); await step("filed while text is read");
  }

  check.held = []; // what the server holds for every picture that was touched
  for (const id of new Set([...order.slice(0, 20), ...singles.slice(0, 3)])) { const m = await w.api("GET", `/pictures/${id}/metadata`); check.held.push([id, m.score, m.favourite]); }
  await w.shot("xrating-end"); out.heap_mib = await w.heap();
  return { ...out, _check: check, _notes: { each: notes, server_errors: w.log.filter((r) => r.status >= 400).map((r) => [r.name, r.status]).slice(0, 5) } };
});
