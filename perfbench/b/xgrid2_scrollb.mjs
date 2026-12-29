// How many thumbnail batches does one fast scroll ask for, and what does one batch cost? No tracing and no counters here: they slow the page, and the number of batches depends on time.
// One scroll = ten turns of the wheel, 60 ms apart, over a range that was not loaded yet, as in b/xgrid2.mjs. develop, the new branch, and develop again.
// At the end one single turn in develop and in the new branch, first with the calls counted per function, then with a processor profile.
import { writeFileSync } from "node:fs";
import { front } from "./xgrid2_front.mjs";
import { open, main, arg, wheel, FILLED } from "./web_lib.mjs";

const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";

main(async () => {
  const W = {}, got = {}, top = {};
  for (const [name, arm] of Object.entries({ develop: "develop", new: "xgrid2", again: "develop" })) {
    const w = (W[name] = await open({ base: await front(arm), user: { sort: "DATE", descending: true } })); got[name] = [];
    await w.goto("/"); await wheel(w, 2); await w.quiet(); await up(w);
  }
  async function up(w) { await w.page.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); }
  async function resort(w) { for (const down of [false, true]) { await w.page.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`); await w.quiet(); } }
  const save = () => writeFileSync(arg.out, JSON.stringify({ got, top }));
  const batches = (a) => Object.entries(a.names).filter(([k]) => /^POST .*thumbnails/.test(k)).reduce((t, [, v]) => t + v, 0);
  for (let r = 0; r < arg.rounds; r++) {
    const names = Object.keys(W); for (let k = r % names.length; k > 0; k--) names.push(names.shift());
    for (const n of names) {
      const w = W[n]; await resort(w);
      const a = await w.act("fast", () => wheel(w, 10), { until: FILLED, arg: 6700, frames: true });
      got[n].push({ round: r, batches: batches(a), task_ms: Math.round(a.task_ms), script_ms: Math.round(a.script_ms), until_ms: Math.round(a.until_ms), frame: Math.round(a.frame_max_ms) }); await up(w);
    }
    save();
  }
  for (const n of ["develop", "new"]) {
    const w = W[n], c = w.cdp; await resort(w); await c.send("Profiler.enable");
    await c.send("Profiler.startPreciseCoverage", { callCount: true, detailed: false }); await c.send("Profiler.takePreciseCoverage");
    const a = await w.act("one", () => wheel(w, 1)); const { result } = await c.send("Profiler.takePreciseCoverage"); await c.send("Profiler.stopPreciseCoverage");
    const l = result.filter((f) => f.url.includes("/assets/")).flatMap((f) => f.functions.map((q) => ({ url: f.url.split("/").pop(), name: q.functionName, at: q.ranges[0].startOffset, to: q.ranges[0].endOffset, calls: q.ranges[0].count })));
    await up(w); await resort(w); await c.send("Profiler.setSamplingInterval", { interval: 200 }); await c.send("Profiler.start");
    const b = await w.act("one", () => wheel(w, 1)); const { profile } = await c.send("Profiler.stop"); await c.send("Profiler.disable");
    top[n] = { batches: [batches(a), batches(b)], task_ms: [a.task_ms, b.task_ms], calls: l.sort((x, y) => y.calls - x.calls).slice(0, 40), profile }; save();
  }
  return { rounds: arg.rounds, _check: 0 };
});
