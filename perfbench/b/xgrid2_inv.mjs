// Diagnosis, not a measurement: which rule makes the browser work out the styles of the whole page on a press, an opened stack and an arrow key.
import { open, main } from "./web_lib.mjs";
import { writeFileSync } from "node:fs";
main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, res = {}; await w.goto("/");
  const ids = await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
  const badge = (id) => p.locator(`.image-card[data-picture-id="${id}"] [data-testid="stack-badge"]`);
  const rec = async (name, fn) => {
    await w.browser.startTracing(p, { categories: ["devtools.timeline", "disabled-by-default-devtools.timeline", "disabled-by-default-devtools.timeline.invalidationTracking", "disabled-by-default-devtools.timeline.stack", "blink.debug", "disabled-by-default-blink.debug"] });
    await fn(); await w.quiet(); const ev = JSON.parse(await w.browser.stopTracing()).traceEvents.sort((a, b) => a.ts - b.ts), t0 = ev.find((e) => e.name === "EventDispatch")?.ts ?? ev[0].ts;
    const inv = {}, big = [];
    for (const e of ev) {
      if (/InvalidationTracking$/.test(e.name)) { const d = e.args.data; const k = [e.name.replace("InvalidationTracking", ""), d.reason, d.extraData, d.subtree, d.selectorPart, d.changedClass, d.changedAttribute, d.changedPseudo, d.changedId, (d.nodeName || "").slice(0, 60), JSON.stringify(d.invalidationSet || d.invalidatedSelectorId || d.invalidationList || "").slice(0, 160)].filter((x) => x !== undefined && x !== "" && x !== '""').join(" | "); const r = (inv[k] ||= [0, Math.round((e.ts - t0) / 1000)]); r[0]++; }
      if (e.name === "UpdateLayoutTree" && e.ph === "X" && (e.args.elementCount > 300 || e.dur > 3000)) big.push([Math.round((e.ts - t0) / 1000), Math.round(e.dur / 100) / 10, e.args.elementCount, JSON.stringify((e.args.beginData?.stackTrace || []).slice(0, 4).map((s) => s.functionName + ":" + s.lineNumber))]);
    }
    res[name] = { big, inv: Object.entries(inv).sort((a, b) => a[1][1] - b[1][1]).map(([k, v]) => [...v, k]) };
  };
  await badge(ids[0]).hover(); await w.quiet(); await badge(ids[0]).click(); await w.quiet();
  const b = await badge(ids[1]).boundingBox();
  await rec("hover", () => badge(ids[1]).hover());
  await rec("press", () => p.mouse.down());
  await rec("release", () => p.mouse.up());
  await p.locator(`.image-card[data-picture-id="${ids[1]}"]`).click(); await w.quiet();
  await rec("step", () => p.keyboard.press("ArrowRight"));
  writeFileSync((process.env.DIAG_OUT || "/tmp") + "/inv.json", JSON.stringify(res)); return { ok: 1, _check: 0 };
});
