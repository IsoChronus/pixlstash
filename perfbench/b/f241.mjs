import { writeFileSync } from "node:fs";
import { open, main, arg, median, serverCpu, sleep, wheel, FILLED } from "./web_lib.mjs";
main(async () => {
  const w = await open(), P = /\/workers\/progress/, pill = ".ttp-pill"; await w.goto("/");
  await w.page.locator(pill + "--busy").waitFor();
  const cost = []; for (let i = 0; i < 5; i++) { const t = performance.now(); await w.api("GET", "/workers/progress"); cost.push(performance.now() - t); }
  const span = async (s) => { const from = w.log.length, c = serverCpu(), t = Date.now(); await sleep(s * 1000); const l = w.log.slice(from).filter((r) => P.test(r.url)); return { polls: l.length, server_ms: serverCpu() - c, at: l.map((r) => r.wall - t), took: l.map((r) => Math.round(r.end - r.t)) }; };
  const closed = await span(40), beside = [];
  for (let k = 0; k < 3; k++) beside.push(await w.act("beside", () => wheel(w, 6), { until: FILLED, arg: 4200 * k + 3900 }));
  await w.shot("f241-closed");
  const list = await w.act("list", () => w.page.locator(pill).click(), { until: () => !!document.querySelector('.ttp-panel [data-testid="tm-pixlstash"]'), quiet: false });
  await w.page.locator('[data-testid="tm-pixl-caret"]').click(); await w.page.locator('[data-testid="tm-pixl-child"]', { hasText: /tag/i }).first().waitFor();
  await sleep(1000); const seen = await w.text(".ttp-panel"); await w.shot("f241-list");
  const opened = await span(20);
  await w.page.locator(pill).click(); await w.page.locator(".ttp-panel").waitFor({ state: "hidden" }); await sleep(6000); // the closed list's rate again
  writeFileSync(arg.lib + "/work-done", ""); const done = Date.now();
  await w.page.locator(pill + "--busy").waitFor({ state: "detached", timeout: 60000 }); const gone_ms = Date.now() - done;
  return { closed_polls: closed.polls, server_ms: closed.server_ms, beside_ms: median(beside.map((a) => a.until_ms)), open_polls: opened.polls, gone_ms, start_ms: list.until_ms, poll_ms: median(cost),
    _check: [seen.replace(/[\d.,]+/g, "#").slice(0, 200)], _notes: { closed, opened, cost, seen, beside: beside.map((a) => [a.until_ms, a.server_ms, a.long_ms]) } };
});
