// A poll whose answer takes long: how many reads are out at the same time, and what the rest of the page waits for them.
import { FILLED, sleep } from "./web_lib.mjs";
/** Reads whose address matches re, seen from the network layer while the page was left alone for s seconds. */
export async function watch(w, re, s) {
  const from = w.log.length, t0 = Date.now(); let most = 0; const out = () => w.log.filter((r) => re.test(r.url) && r.state === "open").length;
  while (Date.now() - t0 < s * 1000) { most = Math.max(most, out()); await sleep(100); }
  const l = w.log.slice(from).filter((r) => re.test(r.url)), took = w.log.filter((r) => re.test(r.url) && r.end > r.t).map((r) => Math.round(r.end - r.t));
  return { reads: l.length, most, out: out(), at: l.map((r) => r.wall - t0), took };
}
/** FILLED for until, but at most 60 s: a page whose connections are all taken may never get there. */
export const FILLED60 = `(top) => (window.__web.t0 !== null && performance.now() - window.__web.t0 > 60000) || (${FILLED})(top)`;
