// Experiment for b/xrating.mjs: the time of every request, event and long task of a step, from the moment the rating was sent.
import { renameSync, writeFileSync } from "node:fs";
import { open, main, arg, median, sleep, isApi } from "./web_lib.mjs";

const HEART = '[data-guide="browse-inspect.favourites"]', SMART = '[data-testid="set-smart-icon"]', INBOX = '[data-testid="inbox-count"]';
const ROW = (sel) => { for (let e = document.querySelector(sel); e; e = e.parentElement) { const c = e.matches(".sidebar-list-count") ? e : e.querySelector(".sidebar-list-count"); if (c) return Number(c.textContent.replace(/\D/g, "") || NaN); } return NaN; };
const ROW_IS = `([sel, want]) => (${ROW})(sel) === want`;
const SIDEBAR = (q) => isApi(q) && !q.poll && !/[?&]inbox=|\/import-folders/.test(q.url);
const FACE = /\/characters\/\d+\/thumbnail/;

main(async () => {
  const w = await open({ user: { sort: "DATE", descending: true } }), p = w.page, tl = {}, got = {}, events = [], { pictures } = arg.case;
  w.cdp.on("Network.webSocketFrameReceived", (e) => { try { const m = JSON.parse(e.response.payloadData); if (/changed|imported/.test(m.type)) events.push({ t: e.timestamp * 1000, what: `EVENT ${m.type} ${m.source || ""} ${(m.fields || []).join()}` }); } catch { /* not JSON */ } });
  const row = (sel) => p.evaluate(ROW, sel), pick = async (id) => { await p.locator(`.image-card[data-picture-id="${id}"]`).click(); await w.quiet(); };
  const batch = () => { writeFileSync(arg.lib + "/text.new", JSON.stringify([1, 2, 3, 4])); renameSync(arg.lib + "/text.new", arg.lib + "/text-read"); };
  const step = async (name, sent, fn, x) => {
    const from = w.log.length, ev = events.length, a = await w.act(name, fn, x), log = w.log.slice(from).filter((q) => !q.poll), zero = log.find((q) => sent.test(q.url)); if (!zero) throw new Error("not sent: " + name);
    const at = (t) => Math.round(t - zero.t), faces = log.filter((q) => FACE.test(q.url)), bar = log.filter(SIDEBAR);
    const passes = log.filter((q) => /\/characters\?/.test(q.url)).map((q) => at(q.t));
    (tl[name] ||= []).push({ answer: at(zero.end), passes, until: Math.round(a.until_ms ?? 0), long: Math.round(a.long_ms), blocked: Math.round(a.blocked_ms), task: Math.round(a.task_ms), server: a.server_ms, faces: faces.length ? [faces.length, at(faces[0].t), at(Math.max(...faces.map((q) => q.end)))] : [],
      list: [...log.filter((q) => !FACE.test(q.url)).map((q) => [at(q.t), Math.round(q.end - q.t), q.name.replace("GET ", "") + (q.url.match(/[?&](inbox|favourite|resource_type)=[^&]*/)?.[0] || "")]), ...events.slice(ev).map((e) => [at(e.t), 0, e.what])].sort((x, y) => x[0] - y[0]) });
    const m = { star: at(zero.end), answer: at(zero.end), event: at(events[ev]?.t ?? zero.t), first_ask: passes[0] ?? 0, portraits: faces.length ? at(Math.max(...faces.map((q) => q.end))) : 0, settled: at(Math.max(...bar.map((q) => q.end))), until: a.until_ms };
    return m;
  };
  await w.goto("/"); await w.quiet({ ms: 1800 });
  const order = await p.locator(".image-card[data-picture-id]").evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId))), singles = order.filter((id) => (id - 1) % 18 > 3 && id > pictures - 60);
  const RATED = /\/apply-scores/, S = { quiet: { ms: 1800 } };
  await pick(order[0]); await w.act("first_star", () => p.keyboard.press("1"), { quiet: { ms: 4000 } });
  const all = []; for (const key of ["2", "3", "4", "2", "3", "4"]) { all.push(await step("star", RATED, () => p.keyboard.press(key), S)); await w.quiet({ ms: 3000 }); }
  for (const k of ["star", "answer", "event", "first_ask", "portraits", "settled"]) got[k] = median(all.map((m) => m[k]));
  const hearts = []; for (const id of singles.slice(0, 2)) { await pick(id); const n = await row(HEART); hearts.push((await step("heart", /\/favourite$|\/pictures\/favourite/, () => p.keyboard.press("h"), { until: ROW_IS, arg: [HEART, n + 1], ...S })).until); }
  got.heart = median(hearts);
  await pick(singles[2]); let n = await row(SMART); got.smart = (await step("smart", RATED, () => p.keyboard.press("5"), { until: ROW_IS, arg: [SMART, n + 1], ...S })).until;
  await w.quiet({ ms: 3000 });
  const file = async (name, id, beside) => { const n = await row(INBOX); return (await step(name, /\/members\//, async () => { await p.evaluate((id) => fetch(`/api/v1/picture_sets/1/members/${id}`, { method: "POST" }).then((r) => { if (!r.ok) throw new Error("filed: " + r.status); }), id); await beside?.(); }, { until: ROW_IS, arg: [INBOX, n - 1], ...S })).until; };
  got.filed = median([await file("filed", singles[13]), await file("filed", singles[14]), await file("filed", singles[15])]);
  got.filed_busy = median([await file("busy", singles[16], async () => { for (let i = 0; i < 8; i++) { batch(); await sleep(500); } }), await file("busy", singles[12], async () => { for (let i = 0; i < 8; i++) { batch(); await sleep(500); } })]);
  return { ...got, _check: "experiment", _notes: { tl } };
});
