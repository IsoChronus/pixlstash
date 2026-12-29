// Diagnosis: takes the page's :has() rules out one group at a time and reads how many elements a tip on a card restyles.
import { open, main } from "./web_lib.mjs";
import { writeFileSync } from "node:fs";
main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, out = []; await w.goto("/");
  const ids = await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)));
  const badge = (id) => p.locator(`.image-card[data-picture-id="${id}"] [data-testid="stack-badge"]`);
  const all = await p.evaluate(() => { const r = []; const walk = (rules, sheet) => { for (const x of rules) { if (x.selectorText?.includes(":has(")) r.push(x.selectorText); if (x.cssRules?.length) walk(x.cssRules); } }; for (const s of document.styleSheets) { try { walk(s.cssRules); } catch (e) { r.push("x " + e); } } return r; });
  const probe = async (name) => {
    await badge(ids[1]).hover(); await w.quiet(); await p.waitForTimeout(700);
    await w.browser.startTracing(p, { categories: ["devtools.timeline", "disabled-by-default-devtools.timeline"] });
    await p.mouse.down(); await p.waitForTimeout(400); await p.mouse.move(900, 990); await p.mouse.up(); await w.quiet();
    const ev = JSON.parse(await w.browser.stopTracing()).traceEvents.filter((e) => e.name === "UpdateLayoutTree" && e.ph === "X");
    out.push([name, ev.filter((e) => e.args.elementCount > 100).map((e) => [e.args.elementCount, Math.round(e.dur / 100) / 10])]);
    await p.mouse.move(5, 995); await p.keyboard.press("Escape"); await w.quiet();
  };
  const drop = (re) => p.evaluate((src) => { const re = new RegExp(src); let n = 0; const walk = (o) => { for (let i = o.cssRules.length - 1; i >= 0; i--) { const x = o.cssRules[i]; if (x.selectorText && re.test(x.selectorText)) { o.deleteRule(i); n++; } else if (x.cssRules?.length) walk(x); } }; for (const s of document.styleSheets) { try { walk(s); } catch (e) {} } return n; }, re);
  await probe("as is"); await probe("as is");
  out.push(["dropped titlebar", await drop(":root:has")]); await probe("no :root:has");
  out.push(["dropped fab", await drop("body:has")]); await probe("no body:has");
  out.push(["dropped rest", await drop(":has\\(")]); await probe("no :has at all");
  writeFileSync((process.env.DIAG_OUT || "/tmp") + "/has.json", JSON.stringify({ all, out })); return { ok: 1, _check: 0 };
});
