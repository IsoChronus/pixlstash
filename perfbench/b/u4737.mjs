import { open, main, slim, jump, FILLED, sleep } from "./E2_lib.mjs";
main(async () => {
  const notes = {}, checks = {}; let w;
  // Click the project's row and wait: ms until the last request of the change is answered.
  const timed = async (name, re, go, more) => {
    const from = w.log.length; let s; const a = await w.act(name, async () => { s = Date.now(); await go(); return more?.(); }, { quiet: { ms: 1200, max: 900000 } });
    const log = w.log.slice(from), done = log.filter((q) => re.test(q.name)), stacks = log.filter((q) => /^GET \/stacks\/#(\/pictures)?$/.test(q.name));
    if (!done.length) throw new Error(name + " did not happen: " + JSON.stringify(a.names));
    a.done = Math.max(...done.map((q) => q.wall + q.end - q.t)) - s; a.failed = stacks.filter((q) => q.state === "failed" || q.status >= 400).length;
    notes[name] = { ...slim(a), done: a.done, stacks: stacks.length, failed: a.failed, errors: w.errors.splice(0).slice(0, 3) }; return a;
  };
  const p = () => w.page;
  const menu = async (project) => {
    await p().locator(".selection-ctx-bar .selection-menu-trigger").first().click(); await p().locator('.selection-menu-panel .ate-btn[aria-label="Set project"]').click();
    const row = p().locator(".ate-menu.open .ate-item", { hasText: project }).first(); await row.waitFor(); await w.quiet({ max: 600000 }); return row;
  };
  const PATCH = /^PATCH \/pictures\/project$/, DEL = /^(DELETE \/pictures|POST \/pictures\/.*delete.*)$/;
  const project = async (name, more) => { const row = await menu("Project 1"); if (name === "project") await w.shot("u4737-menu"); return timed(name, PATCH, () => row.click(), more); };
  const count = async (q) => (await w.api("GET", "/pictures/count?" + q)).count, left = async (name) => { checks[name] = [await count("project_id=1"), await count("")]; };

  w = await open(); const set = await w.goto("/set/1"); checks.selected = await w.select("all");
  const pr = await project("project"); await left("project");
  await w.goto("/set/2"); await w.select("all"); const del = await timed("delete", DEL, () => p().keyboard.press("Delete")); await w.shot("u4737-deleted"); await left("delete");
  // The neighbour without stacks: three loose pictures.
  await w.goto("/"); await w.card(1).click(); const loose = await project("loose"); await p().keyboard.press("Escape"); await left("loose"); await w.close();

  w = await open({ net: { latency: 50 } }); await w.goto("/set/3"); await w.select("all"); const prSlow = await project("project_slow"); await left("project_slow");
  await w.goto("/set/4"); await w.select("all"); const delSlow = await timed("delete_slow", DEL, () => p().keyboard.press("Delete")); await left("delete_slow"); await w.close();

  // Everything, and a scroll while it runs.
  w = await open(); await w.goto("/"); checks.all = await w.select("all"); let beside;
  const all = await project("all", async () => { await sleep(300); const t = Date.now(), top = await jump(w, 4); await p().waitForFunction(FILLED, top, { timeout: 900000, polling: "raf" }); beside = Date.now() - t; });
  await w.shot("u4737-all"); notes.all_counts = [await count("project_id=1"), await count("")];
  return { project_ms: pr.done, delete_ms: del.done, project_slow_ms: prSlow.done, delete_slow_ms: delSlow.done, all_project_ms: all.done, beside_ms: beside, all_failed: all.failed, all_missing: notes.all_counts[1] - notes.all_counts[0], all_script_ms: all.script_ms, all_server_ms: all.server_ms,
    open_set_ms: set.ready_ms, loose_ms: loose.done, _check: checks, _notes: notes };
});
