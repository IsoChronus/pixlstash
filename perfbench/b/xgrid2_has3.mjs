// Diagnosis: every style pass of one press on a card, with and without the page-level :has() rules.
import { open, main } from "./web_lib.mjs";
import { writeFileSync } from "node:fs";
main(async () => {
  const out = [], w = await open({ user: { sort: "DATE", descending: true } }), p = w.page; let cut = null;
  const rules = (css) => css.replace(/([^{}]*:has\([^{}]*)\{[^{}]*\}/g, (all, sel) => (cut && cut(sel) ? "" : all));
  await p.route("**/assets/*.css", async (r) => { const a = await r.fetch(); await r.fulfill({ response: a, body: rules(await a.text()) }); });
  for (const [name, f] of [["as is", null], ["fab out", (s) => /shortcuts-fab/.test(s)], ["as is", null], ["fab out", (s) => /shortcuts-fab/.test(s)]]) {
    cut = f; await w.goto("/");
    const ids = await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
    const badge = p.locator(`.image-card[data-picture-id="${ids[1]}"] [data-testid="stack-badge"]`);
    for (let i = 0; i < 3; i++) {
      await badge.hover(); await w.quiet(); await p.waitForTimeout(700);
      await w.browser.startTracing(p, { categories: ["devtools.timeline", "disabled-by-default-devtools.timeline"] });
      await p.mouse.down(); await p.waitForTimeout(400); await p.mouse.move(900, 990); await p.mouse.up(); await w.quiet();
      const ev = JSON.parse(await w.browser.stopTracing()).traceEvents.filter((e) => e.name === "UpdateLayoutTree" && e.ph === "X");
      out.push([name, i, ev.length, Math.round(ev.reduce((a, e) => a + e.dur, 0) / 100) / 10, ev.filter((e) => e.dur > 1500).map((e) => [e.args.elementCount, Math.round(e.dur / 100) / 10])]);
      await p.mouse.move(5, 995); await p.keyboard.press("Escape"); await w.quiet();
    }
    writeFileSync((process.env.DIAG_OUT || "/tmp") + "/has3.json", out.map((r) => JSON.stringify(r)).join("\n") + "\n");
  }
  return { ok: 1, _check: 0 };
});
