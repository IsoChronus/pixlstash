// The most cards that can be drawn (smallest tiles, a 4K screen): what the walk over the drawn cards costs, and an arrow key and a hover beside it.
import { open, main, sleep, median } from "./web_lib.mjs";
import { writeFileSync } from "node:fs";
const STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true }, viewport: { width: 3840, height: 2160 } }), p = w.page; await w.goto("/");
  await p.evaluate(`{ const g = ${STORE}.get("grid"); g.sizeLevel = 0; }`); await w.quiet();
  const cost = await p.evaluate(() => {
    const g = document.querySelector(".image-grid"), n = g.querySelectorAll(":scope > .image-card").length, rows = Array.from({ length: n }, (_, i) => ({ id: i, idx: i }));
    const place = () => rows.findIndex((r) => r.idx === n - 1);
    const how = {
      walk: () => g.querySelectorAll(":scope > .image-card")[place()],
      children: () => [...g.children].filter((el) => el.classList.contains("image-card"))[place()],
    };
    const us = {}, same = how.walk() === how.children();
    for (const [k, f] of Object.entries(how)) { const t = []; for (let r = 0; r < 7; r++) { const a = performance.now(); for (let i = 0; i < 200; i++) f().dataset.x; t.push((performance.now() - a) / 200 * 1000); } us[k] = Math.round(t.sort((x, y) => x - y)[3] * 10) / 10; }
    return { cards: n, elements: g.querySelectorAll("*").length, same, us };
  });
  const keys = [], hov = [];
  await w.card(0).click(); await w.quiet();
  for (let r = 0; r < 4; r++) {
    const a = await w.act("keys", async () => { for (let i = 0; i < 10; i++) { await p.keyboard.press(r % 2 ? "ArrowLeft" : "ArrowRight"); await sleep(120); } }); keys.push(Math.round(a.script_ms) / 10);
    const b = await w.act("hover", async () => { for (let i = 0; i < 10; i++) { await w.card(40 + i * 3).hover(); await sleep(60); } }); hov.push(Math.round(b.script_ms) / 10);
  }
  writeFileSync((process.env.DIAG_OUT || "/tmp") + "/at.json", JSON.stringify({ cost, key_script_ms: median(keys), hover_script_ms: median(hov), keys, hov }) + "\n"); return { ok: 1, _check: 0 };
});
