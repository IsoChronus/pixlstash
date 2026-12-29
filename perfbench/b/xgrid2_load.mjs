// See b/xgrid2_load.py. Writes {got: {arm: {load: [{wall, cpu, all, heap}, one per round]}}}: cpu = the page's process, all = the whole browser, in ms.
import { writeFileSync } from "node:fs";
import { front } from "./xgrid2_front.mjs";
import { open, main, arg } from "./web_lib.mjs";
const ARMS = JSON.parse(process.env.LOAD_ARMS || '{"develop":"develop","pr":"xgrid","new":"xgrid2","again":"develop"}');
main(async () => {
  const W = {}, got = {};
  for (const [name, arm] of Object.entries(ARMS)) {
    const w = (W[name] = await open({ base: await front(arm), user: { sort: "DATE", descending: true } })); got[name] = { load: [] };
    w.whole = await w.browser.newBrowserCDPSession(); await w.goto("/"); await w.goto("/");
  }
  const cpu = async (w) => { const l = (await w.whole.send("SystemInfo.getProcessInfo")).processInfo, s = (f) => l.filter(f).reduce((t, p) => t + p.cpuTime, 0) * 1000; return { cpu: s((p) => p.type === "renderer"), all: s(() => true) }; };
  for (let round = 0; round < arg.rounds; round++) {
    const l = Object.keys(W), k = round % 4;
    for (const n of [...l.slice(k), ...l.slice(0, k)]) {
      const w = W[n], a = await cpu(w), r = await w.goto("/"), b = await cpu(w);
      await w.cdp.send("HeapProfiler.collectGarbage"); const { usedSize } = await w.cdp.send("Runtime.getHeapUsage");
      got[n].load.push({ wall: r.ready_ms, cpu: b.cpu - a.cpu, all: b.all - a.all, heap: usedSize / 1048576 });
    }
    writeFileSync(arg.out, JSON.stringify({ round, got, same: [] }));
  }
  return { rounds: arg.rounds, _check: 0 };
});
