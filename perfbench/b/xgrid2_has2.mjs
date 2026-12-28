// Diagnosis: loads the page with one group of :has() rules left out of the stylesheet and reads how many elements a press on a card restyles.
import { open, main } from "./web_lib.mjs";
import { writeFileSync } from "node:fs";
main(async () => {
  const out = [], w = await open({ user: { sort: "DATE", descending: true } }), p = w.page; let cut = null;
  const rules = (css) => css.replace(/([^{}]*:has\([^{}]*)\{[^{}]*\}/g, (all, sel) => (cut && cut(sel) ? "" : all));
  await p.route("**/assets/*.css", async (r) => { const a = await r.fetch(); await r.fulfill({ response: a, body: rules(await a.text()) }); });
  const page = (s) => /body:has|:root:has/.test(s), star = (s) => /\)\s*[> ]\s*\*|\) \.thumbnail-top-right-badges>\*/.test(s.trim()) || /\*(\[data-v-\w+\])?$/.test(s.trim());
  const groups = { "as is": null, "page rules out": page, "star rules out": star, "both out": (s) => page(s) || star(s), "titlebar out": (s) => /:root:has/.test(s), "fab out": (s) => /body:has/.test(s), "touch star out": (s) => /selection-overlay/.test(s) && star(s), "tasks star out": (s) => /tm-figure/.test(s) && star(s), "train star out": (s) => /tld-prompts/.test(s), "focus-visible out": (s) => /focus-visible/.test(s) };
  for (const [name, f] of Object.entries(groups)) {
    cut = f; await w.goto("/");
    const ids = await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
    const badge = p.locator(`.image-card[data-picture-id="${ids[1]}"] [data-testid="stack-badge"]`);
    const res = [];
    for (let i = 0; i < 2; i++) {
      await badge.hover(); await w.quiet(); await p.waitForTimeout(700);
      await w.browser.startTracing(p, { categories: ["devtools.timeline", "disabled-by-default-devtools.timeline"] });
      await p.mouse.down(); await p.waitForTimeout(400); await p.mouse.move(900, 990); await p.mouse.up(); await w.quiet();
      const ev = JSON.parse(await w.browser.stopTracing()).traceEvents.filter((e) => e.name === "UpdateLayoutTree" && e.ph === "X");
      res.push([ev.filter((e) => e.args.elementCount > 1000).length, Math.round(ev.reduce((a, e) => a + e.dur, 0) / 100) / 10]);
      await p.mouse.move(5, 995); await p.keyboard.press("Escape"); await w.quiet();
    }
    out.push([name, ...res]); writeFileSync((process.env.DIAG_OUT || "/tmp") + "/has2.json", JSON.stringify(out));
  }
  return { ok: 1, _check: 0 };
});
