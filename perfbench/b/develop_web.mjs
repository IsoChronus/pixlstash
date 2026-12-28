import { open, main } from "./web_lib.mjs";
// The names of the API requests: thumbnails and pages of the build are left out.
const names = (a) => Object.fromEntries(Object.entries(a.names).filter(([k]) => !/thumbnails|assets|\.png|jpeg/.test(k)));
main(async () => {
  const w = await open();
  const load = await w.goto("/");
  await w.shot("grid"); const ids = await w.ids();
  const scroll = await w.act("scroll", () => w.scroll([1, 2, 3, 6, 12, 5]));
  await w.act("top", () => w.scroll([0]));
  const open1 = await w.act("open", () => w.card(3).dblclick(), { root: ".lightbox", until: () => { const i = document.querySelector(".lightbox-media-inner img"); return i?.complete && i.naturalWidth > 0; } });
  await w.shot("lightbox"); const text = await w.text(".lightbox-sidebar").catch(() => "no side panel");
  await w.act("close", () => w.page.keyboard.press("Escape"));
  const select = await w.act("select", () => w.select(5));
  await w.shot("selected");
  return { load_api: load.api, load_ms: load.ready_ms, scroll_api: scroll.api, scroll_bytes: scroll.bytes, scroll_server_ms: scroll.server_ms, open_api: open1.api, open_bytes: open1.bytes, open_ms: open1.until_ms,
    select_api: select.api, select_ms: select.last_ms, _check: [ids.slice(0, 40), text, names(load), names(open1), names(select), select.extra], _notes: { load, scroll, open: open1, select } };
});
