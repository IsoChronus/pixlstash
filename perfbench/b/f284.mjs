import { writeFileSync } from "node:fs";
import { open, main, arg, proxy, sleep } from "./web_lib.mjs";
import { watch, FILLED60 } from "./e1_slow.mjs";
main(async () => {
  const c = arg.case, F = /\/api\/v1\/model-folders$/;
  const p = await proxy({ delay: (u, m) => (m === "GET" && F.test(u) ? c.slow * 1000 : 0) }), w = await open({ base: p.base });
  const at = Date.now(), added = await w.api("POST", "/model-folders", { path: arg.models, kind: "user" });
  const load = await w.goto("/models", { ready: ".shelf", quiet: { ignore: F } });
  if (c.slow) for (let i = 0; i < 700 && !w.log.some((r) => F.test(r.url) && r.state === "done"); i++) await sleep(100); // the poll starts when the first list says "running"
  const poll = await watch(w, F, 21);
  await w.shot("f284-models");
  const beside = await w.act("beside", () => w.page.locator('[data-workspace="media"]').click(), { until: FILLED60, arg: null, quiet: false });
  await w.page.locator(".bar-btn:has(.mdi-cog-outline)").click(); await w.page.locator("#settings-nav-models").click();
  const line = w.page.locator("#settings-pane-models .mf-foot [role=status]"); await line.waitFor({ state: "attached" });
  for (let i = 0; i < 700 && !c.real && !/Scanning/.test(await line.textContent()); i++) await sleep(100);
  await w.shot("f284-settings");
  let done = at; if (!c.real) { writeFileSync(arg.lib + "/scan-done", ""); done = Date.now(); }
  for (;;) { if (!/Scanning/.test(await line.textContent())) break; if (Date.now() - done > 280000) throw new Error("still scanning"); await sleep(100); }
  const end_ms = Date.now() - done, state = (await w.api("GET", "/model-folders")).folders.filter((f) => f.id === added.id).map((f) => [f.scan_status, f.file_count]);
  await sleep(4000); const pane = await w.text("#settings-pane-models"); await w.shot("f284-done");
  return { reads: poll.reads, most: poll.most, beside_ms: beside.until_ms, end_ms, page_ms: load.ready_ms, _check: [state, /Scanning/.test(pane)], _notes: { poll, all: w.log.filter((r) => F.test(r.url)).map((r) => [Math.round(r.wall - at), Math.round((r.end || NaN) - r.t), r.state]), beside, pane: pane.slice(0, 300) } };
});
