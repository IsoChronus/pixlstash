// What stands in the grid after each action, in every layout: order, place, HTML, focus, cursor, selection, scroll place.
import { open, main } from "./web_lib.mjs";
import { appendFileSync, writeFileSync } from "node:fs";
const GRID = ".grid-scroll-wrapper", STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
const LAYOUTS = {
  square: { view: { width: 1600, height: 1000 }, set: 'g.thumbnailMode = "square"; g.compactMode = false' },
  justified: { view: { width: 1600, height: 1000 }, set: 'g.thumbnailMode = "justified"; g.compactMode = false; g.showFaceBboxes = true' },
  compact: { view: { width: 1300, height: 900 }, set: 'g.thumbnailMode = "justified"; g.compactMode = true; g.showFaceBboxes = true' },
  tiny: { view: { width: 2560, height: 1440 }, set: 'g.thumbnailMode = "square"; g.sizeLevel = 0; g.showFaceBboxes = true' },
};
const look = () => {
  const g = document.querySelector(".grid-scroll-wrapper"), top = g.getBoundingClientRect().top - g.scrollTop, r = (x) => Math.round(x * 2) / 2;
  const clean = (h) => h.replace(/ data-v-\w+=""/g, "").replace(/\b(v|tooltip|input|menu)-[\w-]*\d+\b/g, "$1-N").replace(/ (aria-describedby|aria-owns|id|for)="[^"]*"/g, "").replace(/<!--.*?-->/g, "").replace(/\s+/g, " ").replace(/\?[^"]*"/g, '"');
  const cards = [...document.querySelectorAll(".image-card")], a = document.activeElement;
  return {
    order: cards.map((c) => c.dataset.pictureId), scroll: g.scrollTop, height: g.scrollHeight, cursor: document.querySelector(".image-card-cursor")?.dataset.pictureId ?? null,
    active: a === document.body ? "body" : (a.closest(".image-card")?.dataset.pictureId || "") + " " + a.tagName + "." + (a.getAttribute("aria-label") || a.className).slice(0, 40),
    selected: cards.filter((c) => c.querySelector(".selection-overlay")).map((c) => c.dataset.pictureId),
    tips: [...document.querySelectorAll(".v-overlay--active .v-overlay__content")].map((t) => { const b = t.getBoundingClientRect(); return [t.innerText.slice(0, 40), r(b.left), r(b.top)]; }),
    rects: cards.map((c) => { const b = c.getBoundingClientRect(); return [c.dataset.pictureId, r(b.left), r(b.top - top), r(b.width), r(b.height)].join(","); }),
    html: cards.map((c) => c.dataset.pictureId + " " + clean(c.outerHTML)),
  };
};
main(async () => {
  const out = {};
  for (const [name, l] of Object.entries(LAYOUTS)) {
    if (process.env.KEEP_ONLY && process.env.KEEP_ONLY !== name) continue;
    const w = await open({ user: { sort: "DATE", descending: true }, viewport: l.view }), p = w.page, log = []; p.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") log.push(m.text().slice(0, 200)); });
    const at = (out[name] = {}), see = async (k) => { await w.quiet(); await p.waitForTimeout(500); at[k] = await p.evaluate(look); appendFileSync((process.env.DIAG_OUT || "/tmp") + "/progress.txt", new Date().toISOString() + " " + name + " " + k + "\n"); };
    const card = (id) => p.locator(`.image-card[data-picture-id="${id}"]`), badge = (id) => card(id).locator('[data-testid="stack-badge"]');
    await w.goto("/"); await p.evaluate(`{ const g = ${STORE}.get("grid"); ${l.set}; }`); await see("start");
    const leads = await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((x) => x.map((c) => Number(c.dataset.pictureId)));
    const ids = at.start.order.map(Number), behind = ids[ids.indexOf(leads[1]) + 5], more = ids[ids.indexOf(leads[1]) + 7];
    // two cards behind the stack are selected, the grid is scrolled a little, the pointer opens the stack
    await card(behind).locator(".thumbnail-card").click({ modifiers: ["ControlOrMeta"] }); await card(more).locator(".thumbnail-card").click({ modifiers: ["ControlOrMeta"] });
    await p.locator(GRID).evaluate((e) => { e.scrollTop = 60; }); await see("selected");
    await badge(leads[1]).click(); await see("open");
    await p.mouse.move(5, 5); await see("open, pointer away");
    await p.keyboard.press("ArrowRight"); await p.keyboard.press("ArrowRight"); await see("arrow keys");
    if (process.env.KEEP_SETTLE) { await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await see("scrolled first"); } // the scroll timer has run before the click
    await badge(leads[0]).click(); await see("a stack above opens"); // every card behind it moves on
    await badge(leads[0]).click(); await see("a stack above closes");
    await badge(leads[1]).click(); await p.mouse.move(5, 5); await see("closed");
    await p.keyboard.press("Escape"); await see("nothing selected");
    // far down, a stack opens there, and the way back
    await p.locator(GRID).evaluate((e) => { e.scrollTop = e.scrollHeight / 2; }); await see("half way");
    const mid = await p.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((x) => { const g = document.querySelector(".grid-scroll-wrapper").getBoundingClientRect(); return Number(x.find((c) => { const b = c.getBoundingClientRect(); return b.top > g.top + 20 && b.bottom < g.bottom - 20; }).dataset.pictureId); });
    await badge(mid).click(); await see("opened half way"); await badge(mid).click(); await p.mouse.move(5, 5); await see("closed half way");
    await p.locator(GRID).evaluate((e) => { e.scrollTop = 0; }); await see("back at the top");
    await p.evaluate(`${STORE}.get("sort").selectedDescending = false`); await see("the other order");
    await p.evaluate(`${STORE}.get("sort").selectedDescending = true`); await see("the first order again");
    at.log = [...log, ...w.errors]; await w.browser.close();
  }
  writeFileSync((process.env.DIAG_OUT || "/tmp") + "/keep.json", JSON.stringify(out)); return { ok: 1, _check: 0 };
});
