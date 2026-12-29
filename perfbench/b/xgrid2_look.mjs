// Look check: every computed style of the three places whose rule was reworded, with the new and with the old wording, light and dark.
import { open, main } from "./web_lib.mjs";
import { writeFileSync } from "node:fs";
const OLD = [
  [/(\.tm-figure(\[data-v-\w+\]):has\(>\.tm-acts\)>):is\(\.tm-fig-text,\.tm-acts,\.tm-caret\)/, "$1*"],
  [/(\.tld-table tr(\[data-v-\w+\]):has\(\+\.tld-prompts-row\)>):is\(th,td\)/, "$1*"],
  [/(\.touch-select-mode \.image-card:has\(\.selection-overlay\) \.thumbnail-top-right-badges)>\.star-overlay(\[data-v-\w+\])/, "$1$2>*"],
];
main(async () => {
  const res = {}, hits = { new: 0, old: 0 };
  for (const theme of ["dark", "light"]) {
    const got = {};
    for (const how of ["new", "old"]) {
      const w = await open({ user: { sort: "DATE", descending: true, theme_mode: theme } }), p = w.page;
      let tm, tld;
      await p.route("**/assets/*.css", async (r) => {
        const a = await r.fetch(); let css = await a.text();
        tm ??= css.match(/\.tm-figure(\[data-v-\w+\]):has/)?.[1]; tld ??= css.match(/\.tld-table tr(\[data-v-\w+\]):has/)?.[1];
        if (how === "old") for (const [re, to] of OLD) if (re.test(css)) { css = css.replace(re, to); hits.old++; }
        if (how === "new") for (const [re] of OLD) if (re.test(css)) hits.new++;
        await r.fulfill({ response: a, body: css });
      });
      await w.goto("/");
      const id = await p.locator(".image-card").nth(3).getAttribute("data-picture-id");
      await p.locator(".image-card").nth(3).click(); await p.mouse.move(5, 995); await w.quiet(); await p.waitForTimeout(400);
      got[how] = await p.evaluate(([tm, tld, id]) => {
        const all = (root) => [root, ...root.querySelectorAll("*")].map((e) => { const s = getComputedStyle(e), o = {}; for (const k of s) if (!k.startsWith("--")) o[k] = s.getPropertyValue(k); return [e.tagName + "." + (e.className?.baseVal ?? e.className), JSON.stringify(o)]; });
        const put = (html, at) => { const d = document.createElement("div"); d.style.cssText = "position:fixed;left:100px;top:100px;width:600px;z-index:9999"; d.innerHTML = html.replace(/<(\w+)/g, `<$1 ${at.slice(1, -1)}`); (document.querySelector(".v-application") || document.body).append(d); return d; };
        const fig = (row, kids) => `<div class="tm-row ${row}"><span class="tm-figure">${kids}</span></div>`, T = '<span class="tm-fig-text">1.2 GB</span>', A = '<span class="tm-acts"><button class="tm-act">x</button></span>', C = '<button class="tm-caret">v</button>';
        const a = put(["", "tm-row--done", "tm-row--fold", "tm-row--child", "tm-row--done tm-row--open"].map((r) => fig(r, T + A) + fig(r, T + A + C) + fig(r, T + C) + fig(r, T)).join(""), tm);
        const b = put('<table class="tld-table"><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><th>x</th><td>y</td></tr><tr class="tld-prompts-row"><td colspan="2">p</td></tr><tr class="tld-row--pinned"><th>x</th><td>y</td></tr><tr class="tld-prompts-row"><td colspan="2">p</td></tr><tr><th>x</th><td>y</td></tr></tbody></table>', tld);
        const out = { tasks: all(a), table: all(b) }; a.remove(); b.remove();
        const grid = document.querySelector(".image-card").closest(".image-grid"), on = grid.classList.contains("touch-select-mode");
        const card = document.querySelector(`.image-card[data-picture-id="${id}"]`), other = document.querySelectorAll(".image-card")[5];
        out.selected = !!card.querySelector(".selection-overlay"); for (const c of [card, other]) c.querySelector(".star-overlay").classList.add("star-overlay--fav-on");
        out.plain = [...all(card), ...all(other)];
        // touch mode only adds this class
        const host = document.querySelector(".image-grid")?.matches(".image-grid") ? grid : card.parentElement; host.classList.add("touch-select-mode");
        for (const x of document.getAnimations()) x.finish?.();
        out.touch = [...all(card), ...all(other)]; out.stars = [card, other].map((c) => { const s = c.querySelector(".thumbnail-top-right-badges > *"); return s && [getComputedStyle(s).opacity, getComputedStyle(s).pointerEvents, c.querySelector(".thumbnail-top-right-badges").children.length]; });
        out.on = on; return out;
      }, [tm, tld, id]);
      await w.browser.close();
    }
    const n = got.new, o = got.old, diff = {};
    for (const k of ["tasks", "table", "plain", "touch"]) diff[k] = [n[k].length, o[k].length, n[k].filter((e, i) => e[0] !== o[k][i]?.[0] || e[1] !== o[k][i]?.[1]).map((e) => e[0]).slice(0, 5)];
    const cell = (l) => l.filter((e) => /tm-(fig-text|acts|caret)|^T[HD]/.test(e[0])).map((e) => { const s = JSON.parse(e[1]); return e[0] + " " + s["grid-row-start"] + "/" + s["border-bottom-width"]; }).slice(0, 7);
    res[theme] = { selected: n.selected, stars_new: n.stars, stars_old: o.stars, diff, tasks: cell(n.tasks), table: cell(n.table) };
  }
  writeFileSync((process.env.DIAG_OUT || "/tmp") + "/look.json", JSON.stringify({ hits, ...res }, null, 1));
  return { ok: 1, _check: 0 };
});
