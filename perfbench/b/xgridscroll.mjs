// The wheel over pictures that are not loaded yet, again and again: the longest frame, the longest task, and what ran in it. See xgridscroll.py.
import { open, main, median, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";

/** Time per function inside the longest busy stretch of a processor profile: [own ms, ms with callees, name, place]. */
function longest({ nodes, samples, timeDeltas, startTime }) {
  const by = new Map(nodes.map((n) => [n.id, n])), up = new Map(); for (const n of nodes) for (const c of n.children || []) up.set(c, n.id);
  const idle = (id) => by.get(id).callFrame.functionName === "(idle)";
  let t = startTime, best = [0, 0, 0, 0], from = null; const at = [];
  samples.forEach((id, i) => { t += timeDeltas[i]; at.push(t); });
  for (let i = 0; i <= samples.length; i++) {
    const end = i === samples.length || idle(samples[i]);
    if (!end && from === null) from = i;
    if (end && from !== null) { const len = at[Math.min(i, samples.length - 1)] - at[from]; if (len > best[0]) best = [len, from, i, (at[from] - startTime) / 1000]; from = null; }
  }
  const own = new Map(), all = new Map(), add = (m, k, v) => m.set(k, (m.get(k) || 0) + v), key = (n) => { const f = n.callFrame; return `${f.functionName || "(anonymous)"}|${f.url.split("/").pop()}:${f.lineNumber}:${f.columnNumber}`; };
  for (let i = best[1]; i < best[2]; i++) {
    const dt = (at[Math.min(i + 1, at.length - 1)] - at[i]) / 1000, seen = new Set(); add(own, key(by.get(samples[i])), dt);
    for (let id = samples[i]; id !== undefined; id = up.get(id)) { const k = key(by.get(id)); if (!seen.has(k)) { seen.add(k); add(all, k, dt); } }
  }
  const r = (x) => Math.round(x * 10) / 10;
  return { ms: r(best[0] / 1000), start: r(best[3]), own: [...own].sort((a, b) => b[1] - a[1]).slice(0, 25).map(([k, v]) => [r(v), k]), all: [...all].sort((a, b) => b[1] - a[1]).slice(0, 45).map(([k, v]) => [r(v), k]) };
}

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, all = {}, notes = { rounds: [], profile: [] };
  const keep = (name, value) => (all[name] ||= []).push(value);
  const top = async () => { await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); };
  // The order turns round and back: no thumbnail counts as loaded any more.
  const fresh = async () => { for (const down of [false, true]) { await p.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`); await w.quiet(); } };
  const roll = () => w.act("scroll", () => wheel(w, 10), { until: FILLED, arg: 6700, frames: true });
  const tasks = () => p.evaluate(() => { const W = window.__web, t0 = W.t0 ?? W.armed; return W.long.map((l) => [Math.round(l[0] - t0), Math.round(l[1])]); });
  await w.goto("/"); await p.waitForFunction(FILLED, null); await wheel(w, 2); await w.quiet(); await top();
  for (let i = 0; i < 8; i++) {
    await fresh();
    for (const kind of ["new", "seen"]) {
      const a = await roll(), long = await tasks();
      keep(`${kind}_frame_ms`, a.frame_max_ms); keep(`${kind}_task_ms`, a.task_ms); keep(`${kind}_script_ms`, a.script_ms); keep(`${kind}_until_ms`, a.until_ms); keep(`${kind}_long_ms`, Math.max(0, ...long.map((l) => l[1])));
      keep(`${kind}_over50`, a.frames_over50);
      notes.rounds.push([kind, Math.round(a.frame_max_ms), a.names, long]); await top();
    }
  }
  await w.cdp.send("Profiler.enable"); await w.cdp.send("Profiler.setSamplingInterval", { interval: 500 });
  for (let i = 0; i < 3; i++) {
    await fresh(); await w.cdp.send("Profiler.start"); await roll(); const { profile } = await w.cdp.send("Profiler.stop"); notes.profile.push(longest(profile)); await top();
  }
  return { ...Object.fromEntries(Object.entries(all).map(([k, v]) => [k, median(v)])), _check: {}, _notes: notes };
});
