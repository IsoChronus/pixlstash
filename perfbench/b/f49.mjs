import { open, main, arg, median, sleep, sum } from "./web_lib.mjs";
const RING = /\/skin-detail\/face-map|\/face-map\b/, PREVIEW = /skin-detail\/preview/;
main(async () => {
  const { latency, mbit, pictures: N } = arg.case, w = await open({ net: latency || mbit ? { latency, mbit } : null }), page = w.page, T = (id) => page.locator(`[data-testid="${id}"]`);
  const at = "/characters/1/skin-detail", set = await w.api("POST", at + "/sets", { name: "Everyday" });
  const layer = await w.api("POST", at + "/layers", { kind: "moles", picture_id: N, moles: [{ x: 250, y: 200, d_px: 8 }, { x: 300, y: 260, d_px: 8 }] });
  await w.api("PATCH", `${at}/sets/${set.id}`, { layers: [{ layer_id: layer.id, strength: 0.6 }] });
  await w.goto("/"); await w.card(0).dblclick(); await page.waitForFunction(() => { const i = document.querySelector(".lightbox-media-inner img"); return i?.complete && i.naturalWidth > 0; }); await w.quiet();
  await page.locator(".inspector-tab", { hasText: "Edit" }).click(); await page.locator('[data-testid="edit-what"] button', { hasText: "Skin" }).click(); await T("skin-detail").waitFor(); await w.quiet();
  await T(`skin-detail-edit-${layer.id}`).click(); const slider = T("skin-layer-mole-size"); await slider.waitFor(); await page.locator(".skin-layer__rings circle").first().waitFor({ state: "attached" }); await w.quiet();
  // When the slider last changed and when the last preview picture was on screen. The rings of moles this small keep their size, so for them the last answer counts.
  await page.evaluate(() => {
    const s = (window.__skin = { input: 0, preview: 0, n: 0 });
    document.addEventListener("input", (e) => { if (e.target.dataset?.testid === "skin-layer-mole-size") { s.input = performance.timeOrigin + performance.now(); s.n++; } }, true);
    document.addEventListener("load", (e) => { if (e.target.classList?.contains("skin-detail-preview")) requestAnimationFrame(() => { s.preview = performance.timeOrigin + performance.now(); }); }, true);
  });
  const state = () => page.evaluate(async () => {
    const i = document.querySelector(".skin-detail-preview"), b = i && (await (await fetch(i.src)).arrayBuffer()), h = b && [...new Uint8Array(await crypto.subtle.digest("SHA-256", b))].slice(0, 6).map((x) => x.toString(16)).join("");
    return { rings: [...document.querySelectorAll(".skin-layer__ring")].map((c) => ["cx", "cy", "r"].map((k) => Number(c.getAttribute(k)).toFixed(2)).join(" ")), size: document.querySelector('[data-testid="skin-layer-mole-size"]').value, picture: h, type: b && b.byteLength, label: document.querySelector('[data-testid="skin-detail-preview-label"]')?.innerText };
  });
  const x = async (v) => { const b = await slider.boundingBox(), [min, max] = await slider.evaluate((e) => [Number(e.min), Number(e.max)]); return [b.x + 8 + ((b.width - 16) * (v - min)) / (max - min), b.y + b.height / 2]; };
  const timed = async (name, fn) => {
    const from = w.log.length; await page.evaluate(() => Object.assign(window.__skin, { input: 0, preview: 0, n: 0 })); const a = await w.act(name, fn), s = await page.evaluate(() => window.__skin), log = w.log.slice(from), done = (re) => log.filter((r) => re.test(r.url) && r.state === "done");
    const last = done(RING).at(-1);
    return { ring: last ? last.wall + last.end - last.t - s.input : null, preview: s.preview - s.input, values: s.n, rings: done(RING).length, previews: done(PREVIEW).length, bytes: sum(log.filter((r) => RING.test(r.url) || PREVIEW.test(r.url)).map((r) => r.bytes)), server: a.server_ms, asked: [RING, PREVIEW].map((re) => log.filter((r) => re.test(r.url)).length), names: a.names };
  };
  const drag = (name, to, steps, every) => timed(name, async () => {
    const [x0, y] = await x(Number(await slider.inputValue())), [x1] = await x(to); await page.mouse.move(x0, y); await page.mouse.down();
    for (let i = 1; i <= steps; i++) { await page.mouse.move(x0 + ((x1 - x0) * i) / steps, y); await sleep(every); }
    await page.mouse.up();
  });
  const checks = [await state()]; delete checks[0].picture; delete checks[0].type; // the saved layer's first drawing differs from run to run, also in two copies of develop
  await w.shot("f49-0");
  const quick = [], slow = [], one = [];
  for (const to of [7, 3, 6]) { quick.push(await drag("quick", to, 40, 25)); checks.push(await state()); }
  for (const to of [3, 6]) { slow.push(await drag("slow", to, 12, 250)); checks.push(await state()); }
  await w.shot("f49-1"); await slider.focus();
  for (let i = 0; i < 4; i++) { one.push(await timed("one", () => page.keyboard.press("ArrowLeft"))); checks.push(await state()); }
  // Leave the panel in the middle of a drag's answers and come back: the last saved size is there.
  await drag("leave", 4, 10, 25); await page.locator(".inspector-tab", { hasText: "Info" }).click(); await w.quiet(); await page.locator(".inspector-tab", { hasText: "Edit" }).click(); await w.quiet(); checks.push(await state());
  const saved = (await w.api("GET", at)).layers.map((l) => l.moles.map((m) => m.d_mm)), all = [...quick, ...slow], m = (l, k) => median(l.map((r) => r[k])), t = (k) => sum(all.map((r) => r[k]));
  return { quick_ring_ms: m(quick, "ring"), quick_preview_ms: m(quick, "preview"), slow_ring_ms: m(slow, "ring"), slow_preview_ms: m(slow, "preview"), rings: t("rings"), previews: t("previews"), bytes: t("bytes"), server_ms: t("server"),
    one_ring_ms: m(one, "ring"), one_preview_ms: m(one, "preview"), _check: [checks, saved], _notes: { quick, slow, one } };
});
