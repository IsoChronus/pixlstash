// Which requests a sort change sends: develop, #5290, the new branch and develop again, the order of the browsers turns from change to change.
import { writeFileSync } from "node:fs";
import { front } from "./xgrid2_front.mjs";
import { open, main, arg } from "./web_lib.mjs";
const STORE = "document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s";
main(async () => {
  const W = {}, got = {};
  for (const [name, arm] of Object.entries({ develop: "develop", pr: "xgrid", new: "xgrid2", again: "develop" })) {
    const w = (W[name] = await open({ base: await front(arm), user: { sort: "DATE", descending: true } })); got[name] = [];
    await w.goto("/");
  }
  const badge = (w, id) => w.page.locator(`.image-card[data-picture-id="${id}"] [data-testid="stack-badge"]`);
  const leads = (await W.develop.page.locator('.image-card:has([data-testid="stack-badge"])').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))).slice(0, 3);
  const sort = (down) => (w) => w.page.evaluate(`{ ${STORE}.get("sort").selectedDescending = ${down}; }`);
  for (let r = 0; r <= arg.rounds; r++) { const id = leads[r % 3], names = Object.keys(W); for (let k = 0; k < r % 4; k++) names.push(names.shift());
    for (const [what, fn] of [["open", (w) => badge(w, id).click()], ["close", (w) => badge(w, id).click()], ["up", sort(false)], ["down", sort(true)]])
      for (const n of names) { const w = W[n]; if (what === "open" || what === "close") { await badge(w, id).hover(); await w.quiet(); }
        const from = w.log.length, t = Date.now(); await w.act(what, () => fn(w)); if (what === "close") { await w.page.locator(".grid-scroll-wrapper").evaluate((e) => { e.scrollTop = 0; }); await w.quiet(); }
        got[n].push({ r, what, first: names[0], log: w.log.slice(from).filter((q) => !q.poll).map((q) => [q.wall - t, q.state, q.name, q.url.replace(/^.*\/api\/v1/, "").slice(0, 260)]) }); }
    writeFileSync(arg.out, JSON.stringify(got));
  }
  return { rounds: arg.rounds, _check: 0 };
});
