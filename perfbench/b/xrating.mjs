// Ratings by key in the grid of the whole library, a tag while the panel shows a picture, and batches of text recognition: what the sidebar reads.
import { renameSync, writeFileSync } from "node:fs";
import { open, main, arg, median, sleep, isApi } from "./web_lib.mjs";

const HEART = '[data-guide="browse-inspect.favourites"]', SMART = '[data-testid="set-smart-icon"]', INBOX = '[data-testid="inbox-count"]', PANEL = ".tb-stats-btn";
// In the page: the number on the sidebar row that holds `sel`, and the number on the n-th statistics tile (NaN while there is none).
const ROW = (sel) => { for (let e = document.querySelector(sel); e; e = e.parentElement) { const c = e.matches(".sidebar-list-count") ? e : e.querySelector(".sidebar-list-count"); if (c) return Number(c.textContent.replace(/\D/g, "") || NaN); } return NaN; };
const TILE = (n) => Number(document.querySelectorAll(".stats-tile-value")[n]?.textContent.replace(/\D/g, "") || NaN);
const ROW_IS = `([sel, want]) => (${ROW})(sel) === want`, TILE_IS = `([n, want]) => (${TILE})(n) === want`, TILE_THERE = `(n) => (${TILE})(n) >= 0`;
const DETAILS = async (id) => { const t = performance.now(), r = await fetch(`/api/v1/pictures/${id}/metadata`, { cache: "no-store" }); await r.json(); if (!r.ok) throw new Error("details: " + r.status); return performance.now() - t; };
/** In the page, from now on: when each rating was stored, each new image on the rows with these names (64 of its points and its address), and each new number on the row of `sel`. */
const RECORD = `([names, sel]) => {
  const R = (window.__rows = { stored: [], numbers: [], images: names.map(() => []) }), ROW = ${ROW}, c = Object.assign(document.createElement("canvas"), { width: 8, height: 8 }).getContext("2d", { willReadFrequently: true });
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (e.name.endsWith("/pictures/apply-scores")) { R.stored.push(e.responseEnd); (R.sent ||= []).push([e.startTime, e.responseEnd]); } }).observe({ type: "resource" });
  const image = (name) => [...document.querySelectorAll(".sidebar-list-label-text")].find((e) => e.textContent.trim() === name)?.closest(".sidebar-list-item")?.querySelector("img"), last = names.map(() => null);
  const look = (t) => {
    names.forEach((name, i) => {
      const img = image(name); if (!img?.complete || !img.naturalWidth || img.src === last[i]) return;
      last[i] = img.src; c.clearRect(0, 0, 8, 8); c.drawImage(img, 0, 0, 8, 8); const points = c.getImageData(0, 0, 8, 8).data.join();
      if (points !== R.images[i].at(-1)?.points) R.images[i].push({ t, points, src: img.src });
    });
    const n = ROW(sel); if (n !== R.numbers.at(-1)?.n) R.numbers.push({ t, n });
    requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
}`;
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
  if (parts.includes("star")) {
  const from = w.log.length, one = await act("star", () => p.keyboard.press("2"), { quiet: { ms: 1800 } }), log = w.log.slice(from);
  const rated = log.find((q) => q.url.endsWith("/pictures/apply-scores")); if (!rated) throw new Error("no star was sent");
  out.star_api = one.api; out.star_cpu_ms = one.server_ms; out.settled_ms = Math.max(...log.filter(SIDEBAR).map((q) => q.end)) - rated.t; await step("star");
  }

  if (parts.includes("ten")) {
    // 2. Ten stars in a row, slowly and quickly.
    const fromTen = w.log.length, slow = await stars("ten", order.slice(0, 10), "3", 1000, true); await step("ten");
    out.ten_api = slow.api; out.ten_cpu_ms = slow.server_ms; out.ten_page_ms = slow.task_ms; out.other_ms = median(slow.soon); out.later_ms = median(slow.late);
    notes.probes = { soon: slow.soon.map(Math.round), late: slow.late.map(Math.round) };
    // Diagnosis: for each star, when the probe was asked and answered, counted from the end of the stored star, and what was open then.
    const tl = w.log.slice(fromTen), st = tl.filter((q) => q.url.endsWith("/pictures/apply-scores"));
    notes.diag = st.map((s, i) => { const q = tl.find((r) => r.url.endsWith(`/pictures/${101 + i}/metadata`)); if (!q) return null;
      const n = {}; for (const r of tl) if (r !== q && r.t < q.end && (r.end ?? Infinity) > q.t) { const k = r.name.replace("GET ", "") + (r.t < q.t ? "" : "+"); n[k] = (n[k] || 0) + 1; }
      return [Math.round(q.t - s.end), Math.round(q.first - s.end), Math.round(q.end - s.end), n]; });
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

  if (parts.includes("follow")) {
    // 6. Two pictures of one set and one person get stars one after the other, then ten pictures that the smart set does not hold yet.
    const free = [...singles].sort((a, b) => b - a), pair = free.slice(2, 4), many = free.slice(4, 14);
    const row_of = async (name, ids, key) => { await pick(ids[0]); await act(name, async () => { const t0 = Date.now(); for (const [i, id] of ids.entries()) { await sleep(Math.max(0, t0 + i * 1000 - Date.now())); if (i) await card(id).click(); await p.keyboard.press(key(i)); } }, { quiet: { ms: 4000 } }); return p.evaluate(() => window.__rows); };
    await p.evaluate(`(${RECORD})(${JSON.stringify([["Two pictures", `Person ${arg.case.who ?? 1}`], SMART])})`);
    const two = await row_of("follow", pair, (i) => "35"[i]), shown = two.images.map((l) => l.at(-1));
    if (two.stored.length !== 2 || two.images.some((l) => l.length < 2)) throw new Error(`follow: ${two.stored.length} ratings, ${two.images.map((l) => l.length)} images`);
    out.follow_ms = Math.max(...shown.map((s) => s.t)) - two.stored[1]; check.follow = [new URL(shown[0].src).search, ...shown.map((s) => s.points)]; await step("follow");
    const n = two.numbers.at(-1).n, ten = await row_of("smart_row", many, () => "5"), stored = ten.stored.slice(2);
    const waits = stored.map((t, i) => ten.numbers.find((x) => x.t > t && x.n > n + i)?.t - t); if (stored.length !== 10 || waits.some(Number.isNaN)) throw new Error(`smart_row: ${stored.length} ratings, ${JSON.stringify(ten.numbers)}`);
    out.smart_row_ms = waits.reduce((a, b) => a + b, 0) / 10; await step("smart row");
    notes.follow = { set: Math.round(shown[0].t - two.stored[1]), face: Math.round(shown[1].t - two.stored[1]), images: two.images.map((l) => l.length), waits: waits.map(Math.round) };
    // Diagnosis: rows of ten stars for one picture. Each star changes the face of Person 1 and the image of the set, back and forth.
    await pick(pair[1]); const homes = [0, 1].map((k) => ten.images[k].at(-1).points);
    for (const gap of [1000, 500, 1300, 700, 2000, 1500]) {
      const had = await p.evaluate(() => ({ s: window.__rows.stored.length, i: window.__rows.images.map((l) => l.length) }));
      const a = await act(`row${gap}`, async () => { const t0 = Date.now(); for (let i = 0; i < 10; i++) { await sleep(Math.max(0, t0 + i * gap - Date.now())); await p.keyboard.press("15"[i % 2]); } }, { quiet: { ms: 4000 } });
      const r = await p.evaluate(() => window.__rows), st = r.stored.slice(had.s); if (st.length !== 10) throw new Error(`row${gap}: ${st.length} ratings`);
      for (const [k, what] of [[0, "set"], [1, "face"]]) {
        const l = r.images[k], home = homes[k], first = l[had.i[k] - 1].points === home, news = l.slice(had.i[k]).map((x) => [x.t, x.points === home]), cuts = [...st.map((t, n) => [t, null, n % 2 === 1]), ...news.map(([t, h]) => [t, h, null])].sort((x, y) => x[0] - y[0]);
        let shown = first, want = true, from = cuts[0][0], old = 0, end = 0;
        for (const [t, h, w2] of cuts) { if (shown !== want) { old += t - from; if (t > st[9]) end = t; } from = t; if (h !== null) shown = h; if (w2 !== null) want = w2; }
        if (shown !== want) (notes.wrong ||= []).push([gap, what, (await w.api("GET", `/pictures/${pair[1]}/metadata`)).score]);
        out[`r${gap}_${what}_ms`] = old; out[`r${gap}_${what}_last_ms`] = Math.max(0, end - st[9]);
        (notes.rows ||= {})[`${gap} ${what}`] = [st.map((t) => Math.round(t - st[0])), news.map(([t, h]) => [Math.round(t - st[0]), h ? 5 : 1])];
      }
      out[`r${gap}_api`] = a.api; out[`r${gap}_cpu_ms`] = a.server_ms; await step(`row${gap}`);
    }
  }

  if (parts.includes("people")) {
    // Diagnosis: ten stars in a row, each for another picture that shows another person, so that each star changes one person's face once.
    const many = [...singles].sort((a, b) => b - a).slice(0, 10), names = arg.case.persons.map((i) => `Person ${i}`);
    await p.evaluate(`(${RECORD})(${JSON.stringify([names, SMART])})`); await sleep(500);
    for (const [k, gap] of [1000, 500, 1300, 700, 2000, 1500].entries()) {
      const key = "51"[k % 2]; await pick(many[0]);
      const had = await p.evaluate(() => ({ s: window.__rows.stored.length, i: window.__rows.images.map((l) => l.length) }));
      const a = await act(`people${gap}`, async () => { const t0 = Date.now(); for (const [i, id] of many.entries()) { await sleep(Math.max(0, t0 + i * gap - Date.now())); if (i) await card(id).click(); await p.keyboard.press(key); } }, { quiet: { ms: 4000 } });
      const r = await p.evaluate(() => window.__rows), st = (r.sent || []).slice(had.s).sort((x, y) => x[0] - y[0]).map((x) => x[1]); if (st.length !== 10) throw new Error(`people${gap}: ${st.length} ratings`);
      const news = r.images.map((l, i) => l.slice(had.i[i])), bad = news.map((l) => l.length).filter((n) => n !== 1); if (bad.length) (notes.wrong ||= []).push([gap, news.map((l) => l.length)]);
      const late = news.map((l, i) => (l.length ? l.at(-1).t : st[9] + 4000) - st[i]);
      out[`p${gap}_mean_ms`] = late.reduce((x, y) => x + y, 0) / 10; out[`p${gap}_max_ms`] = Math.max(...late); out[`p${gap}_last_ms`] = late[9]; out[`p${gap}_api`] = a.api; out[`p${gap}_cpu_ms`] = a.server_ms;
      (notes.people ||= {})[gap] = [st.map((t) => Math.round(t - st[0])), late.map(Math.round)]; await step(`people${gap}`);
    }
  }

  check.held = []; // what the server holds for every picture that was touched
  for (const id of new Set([...order.slice(0, 20), ...singles.slice(0, 3)])) { const m = await w.api("GET", `/pictures/${id}/metadata`); check.held.push([id, m.score, m.favourite]); }
  await w.shot("xrating-end"); out.heap_mib = await w.heap();
  if (arg.case.snap) {
    // Diagnosis: what the page's memory consists of, and what is left after more collections.
    const shot = async () => {
      const list = [], on = (e) => list.push(e.chunk); w.cdp.on("HeapProfiler.addHeapSnapshotChunk", on); await w.cdp.send("HeapProfiler.takeHeapSnapshot", { reportProgress: false }); w.cdp.off("HeapProfiler.addHeapSnapshotChunk", on);
      const j = JSON.parse(list.join("")), f = j.snapshot.meta.node_fields, n = f.length, T = f.indexOf("type"), N = f.indexOf("name"), Z = f.indexOf("self_size"), types = j.snapshot.meta.node_types[0], kind = {}, name = {};
      for (let i = 0; i < j.nodes.length; i += n) { const t = types[j.nodes[i + T]], z = j.nodes[i + Z], k = `${t} | ${t.includes("string") ? j.strings[j.nodes[i + N]].slice(0, 24) : j.strings[j.nodes[i + N]].slice(0, 80)}`;
        (kind[t] ||= [0, 0])[0] += z; kind[t][1]++; (name[k] ||= [0, 0])[0] += z; name[k][1]++; }
      // The large tables, with the way to them (edge name and parent, up to seven steps) and what they point to.
      const ef = j.snapshot.meta.edge_fields.length, et = j.snapshot.meta.edge_types[0], EC = f.indexOf("edge_count"), label = (i) => `${types[j.nodes[i + T]]}:${j.strings[j.nodes[i + N]].slice(0, 40)}`;
      const big = []; for (let i = 0; i < j.nodes.length; i += n) if (j.nodes[i + Z] >= 30000 && types[j.nodes[i + T]] !== "native") big.push({ i, at: i, size: j.nodes[i + Z], what: label(i), way: [], to: {} });
      for (let depth = 0; depth < 7; depth++) {
        const want = new Map(); for (const b of big) if (b.at >= 0) (want.get(b.at) ?? want.set(b.at, []).get(b.at)).push(b);
        const next = new Map(); let e = 0;
        for (let i = 0; i < j.nodes.length; i += n) for (let c = j.nodes[i + EC]; c > 0; c--, e += ef) {
          const t = et[j.edges[e]], to = j.edges[e + 2]; if (depth === 0) for (const b of big) if (b.i === i) { const k = label(to).slice(0, 24); b.to[k] = (b.to[k] || 0) + 1; }
          if (want.has(to) && !next.has(to) && t !== "weak" && t !== "shortcut" && i) next.set(to, [i, t, t === "element" || t === "hidden" ? j.edges[e + 1] : j.strings[j.edges[e + 1]]]);
        }
        for (const [to, l] of want) for (const b of l) { const q = next.get(to); if (!q) { b.at = -1; continue; } b.way.push(`${q[1]} ${String(q[2]).slice(0, 60)} < ${label(q[0])}`); b.at = q[0]; }
      }
      const tables = big.sort((x, y) => y.size - x.size).slice(0, 60).map((b) => [b.size, b.what, b.way, Object.entries(b.to).sort((x, y) => y[1] - x[1]).slice(0, 4)]);
      return { tables, kind, name: Object.fromEntries(Object.entries(name).sort((x, y) => y[1][0] - x[1][0]).slice(0, 700)) };
    };
    notes.snap = await shot(); out.heap_snap_mib = await w.heap(); for (let i = 0; i < 12; i++) { await w.heap(); await sleep(200); } out.heap_later_mib = await w.heap(); notes.later = await shot();
    // V8 keeps a table of numbers already turned into text. It starts small and grows once, for good, when two numbers meet in it. Make it grow in both builds, then read again.
    await p.evaluate(() => { let n = 0; for (let i = 0; i < 5000; i++) n += String(i + 0.5).length; return n; }); out.heap_even_mib = await w.heap();
  }
  return { ...out, _check: check, _notes: { each: notes, server_errors: w.log.filter((r) => r.status >= 400).map((r) => [r.name, r.status]).slice(0, 5) } };
});
