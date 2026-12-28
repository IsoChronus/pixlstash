import { open, main, slim, jump, sleep } from "./E2_lib.mjs";
main(async () => {
  const w = await open(), notes = {}, p = w.page; await w.goto("/"); const first = (await w.ids()).slice(0, 12);
  // On screen: pictures whose thumbnail has another address than the server gives now, and pictures drawn with the old file.
  const stale = async (name) => {
    const at = await p.locator(".thumbnail-img").evaluateAll((l) => l.map((i) => [i.src.match(/thumbnails\/(\d+)\./)?.[1], new URL(i.src).searchParams.get("v"), i.naturalWidth > i.naturalHeight]).filter((x) => x[0]));
    const now = await w.api("POST", "/pictures/thumbnails", { ids: at.map((x) => Number(x[0])) }), old = at.filter(([id, v]) => now[id]?.thumbnail && new URL(now[id].thumbnail, "http://x").searchParams.get("v") !== v);
    (notes.stale ??= {})[name] = { on: at.length, old: old.slice(0, 6), wide: at.filter((x) => first.includes(Number(x[0]))).map((x) => [x[0], x[2]]) }; return old.length;
  };
  const r = { stale_start: await stale("start") };
  // The person turns three pictures with the menu.
  await w.select(3); await w.card(1).click({ button: "right" }); await p.locator('.image-ctx-menu [data-group="adjust"] > .ctx-item').hover();
  const turn = await w.act("turn", () => p.locator('.image-ctx-menu [data-group="adjust"] .ctx-submenu .ctx-item', { hasText: /Rotate.*right/ }).first().click(), { quiet: { ms: 2000 } }); await w.shot("u4731-turned"); r.turn_ms = turn.last_ms; notes.turn = { ...slim(turn), names: turn.names }; await p.keyboard.press("Escape");
  r.stale_turned = await stale("turned");
  // Another window turns three more.
  const other = await w.act("other", () => w.api("POST", "/pictures/rotate", { picture_ids: first.slice(4, 7), direction: "cw" }), { quiet: { ms: 3000 } }); notes.other = { ...slim(other), names: other.names }; r.stale_other = await stale("other");
  await jump(w, 5); await w.quiet({ ms: 1000 }); await jump(w, 0); await w.quiet({ ms: 1000 }); r.stale_scrolled = await stale("scrolled");
  await p.locator(".sidebar-set-item").first().click(); await w.quiet({ ms: 1500 }); r.stale_set = await stale("set");
  await p.locator(".sidebar-list-item", { hasText: "All media" }).first().click(); await w.quiet({ ms: 1500 }); r.stale_home = await stale("home");
  await w.goto("/"); r.stale_reload = await stale("reload"); await w.shot("u4731-reload");
  return { ...r, _check: [first, (await w.ids()).slice(0, 12), notes.stale.reload.wide], _notes: notes };
});
