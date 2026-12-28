import { open, main, arg, median, sleep, sum } from "./web_lib.mjs";
const SHOWN = (id) => { const i = document.querySelector(".lightbox-media-inner img"); return !!(i && i.src.includes(`/pictures/${id}.`) && i.complete && i.naturalWidth > 0); };
const READS = /\/pictures\/(\d+)\/(faces|detections|metadata|recipe|text)\b/;
main(async () => {
  const { steps, every, latency, mbit, pictures: N } = arg.case, w = await open({ net: latency || mbit ? { latency, mbit } : null }), root = ".lightbox-sidebar";
  await w.goto("/"); await w.page.evaluate(() => addEventListener("keydown", () => { window.__key = performance.now(); }, true));
  const key = (k) => w.page.keyboard.press(k), text = async () => (await w.text(root)).replace(/just now|\b\d+\s?(s|m|h|d|mo|w|y)( ago)?\b/g, "T");
  const first = await w.act("open", () => w.card(0).dblclick(), { root, until: SHOWN, arg: N });
  let at = N; const walks = [], texts = [await text()];
  for (let k = 0; k < 3; k++) {
    at -= steps; const from = w.log.length;
    const a = await w.act("walk " + k, async () => { for (let i = 0; i < steps; i++) { if (i) await sleep(every); await key("ArrowRight"); } }, { root, until: SHOWN, arg: at });
    const pressed = await w.page.evaluate(() => window.__key), reads = w.log.slice(from).filter((r) => READS.test(r.url)), mine = (r) => Number(r.url.match(READS)[1]) === at;
    const own = reads.filter(mine), old = reads.filter((r) => !mine(r)), done = old.filter((r) => r.state === "done");
    walks.push({ info: a.t0 + a.last_ms - pressed, shown: a.t0 + a.until_ms - pressed, reads: Math.max(...own.map((r) => r.end)) - Math.min(...own.map((r) => r.t)), server: a.server_ms, old: done.length, old_bytes: sum(old.map((r) => r.bytes)),
      own: own.length, asked: old.length, sent: old.filter((r) => r.sent).length, cancelled: old.filter((r) => r.state === "cancelled").length, took: a.t0 + a.last_ms, names: a.names });
    texts.push(await text());
  }
  const one = [], shown = []; for (let i = 0; i < 5; i++) { const a = await w.act("one", () => key("ArrowRight"), { root, until: SHOWN, arg: --at }); one.push(a.last_ms); shown.push(a.until_ms); }
  const back = []; for (let i = 0; i < 3; i++) back.push((await w.act("back", () => key("ArrowLeft"), { root, until: SHOWN, arg: ++at })).last_ms);
  texts.push(await text());
  // There and back before the answers are in: the panel must be the first picture's again, in full. Then a tag from another window, and close and open.
  await w.act("there and back", async () => { await key("ArrowRight"); await key("ArrowLeft"); await key("ArrowRight"); await key("ArrowLeft"); }, { until: SHOWN, arg: at }); texts.push(await text());
  await w.api("POST", `/pictures/${at}/tags`, { tag: "example new tag" }); await w.quiet({ ms: 1500 }); texts.push(/example new tag/.test(await text()), await text());
  await key("ArrowRight"); await key("Escape"); await w.quiet(); await w.shot("u4777-closed"); await w.card(0).dblclick(); await w.page.waitForFunction(SHOWN, N); await w.quiet(); texts.push(await text()); await w.shot("u4777");
  const m = (k) => median(walks.map((x) => x[k]));
  return { info_ms: m("info"), reads_ms: m("reads"), old_reads: m("old"), old_bytes: m("old_bytes"), server_ms: m("server"), shown_ms: m("shown"), one_ms: median(one), one_shown_ms: median(shown), back_ms: median(back), open_ms: first.last_ms,
    _check: texts, _notes: { walks, one, back, lost: walks.map((x) => x.own) } };
});
