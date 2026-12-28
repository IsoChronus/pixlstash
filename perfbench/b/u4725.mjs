import { open, main, slim, calls, med, tot, median, sleep } from "./E2_lib.mjs";
main(async () => {
  const w = await open(), p = w.page, notes = {}, checks = {};
  await w.goto("/"); const ROOT = () => (document.querySelector(".fm-root")?.getClientRects().length ?? 0) > 0;
  const button = p.getByRole("button", { name: "Filters", exact: true }).first();
  const openMenu = (x = {}) => w.act("open", () => button.click(), { until: ROOT, quiet: { ms: 800 }, ...x });
  const close = async () => { for (let i = 0; i < 3 && (await p.evaluate(ROOT)); i++) { await p.keyboard.press("Escape"); await sleep(150); } if (await p.evaluate(ROOT)) await button.click(); await w.quiet({ ms: 400 }); };
  const row = (kind) => p.locator(`.fm-root .fm-row[data-kind="${kind}"]`), ROWS = (n) => document.querySelectorAll(".fm-sub .tbm-check, .fm-sub [role='option']").length >= n;
  const sub = async (kind, n = 1) => { const a = await w.act(kind, () => row(kind).click(), { until: ROWS, arg: n }); return [a, await p.locator(".fm-sub").innerText()]; };
  const tagged = async (q) => { await row("tags").click(); await p.locator(".ftf-input").fill(q); await sleep(400); return (await p.locator(".fm-sub [role='option']").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim()); };
  // Ten openings in one look around, all within 30 s of the first.
  const first = await openMenu(); await w.shot("u4725-menu"); const [wf, wfText] = await sub("workflow"); await w.shot("u4725-workflow"); const [tg] = await sub("tags"); checks.workflows = wfText.split("\n").filter(Boolean).slice(0, 60); await close();
  const again = []; for (let i = 0; i < 5; i++) { again.push(await openMenu()); if (i === 0) checks.again = (await sub("workflow"))[1] === wfText; await close(); }
  notes.first = { ...slim(first), calls: calls(first) }; notes.again = again.map((a) => ({ ...slim(a), calls: calls(a) }));
  const search = await w.act("search", async () => { await p.keyboard.press("f"); await p.locator("input.stf-input").first().fill("qu"); }); await p.keyboard.press("Escape"); await p.keyboard.press("Escape"); await w.quiet();
  // Changes from another window, and the menu opened right after each.
  const cards = (await w.api("GET", "/workflows?include_hidden=true&include_one_offs=true")).cards, one = cards[0].workflow_id ?? cards[0].id;
  await w.api("PATCH", `/workflows/${one}`, { name: "Renamed elsewhere" }); await sleep(1200);
  await openMenu(); const named = (await sub("workflow"))[1].includes("Renamed elsewhere"); await w.shot("u4725-renamed"); await close();
  await w.api("POST", "/pictures/11/tags", { tag: "zz new tag" }); await sleep(1200); await openMenu(); checks.newTag = await tagged("zz new"); await close();
  await openMenu(); const five = await tagged("zz quay"); await close(); // read again just now, so the count is fresh here
  for (const id of [5, 6]) await w.api("DELETE", `/pictures/${id}`); await sleep(1500); await openMenu(); const three = await tagged("zz quay"); await w.shot("u4725-count"); await close();
  checks.five = five; notes.three = three; notes.named = named;
  return { reopen_api: median(again.map((a) => a.api)), reopen_bytes: med(again, "bytes"), reopen_server_ms: med(again, "server_ms"), first_ms: first.until_ms, first_server_ms: first.server_ms, reopen_ms: med(again, "until_ms"),
    workflow_ms: wf.until_ms, tags_ms: tg.last_ms, search_ms: search.last_ms, stale_name: named ? 0 : 1, stale_count: JSON.stringify(three) === JSON.stringify(five) ? 1 : 0, _check: checks, _notes: notes };
});
