// Shared by the browser benches of area E2.
import { median, sum, FILLED, sleep } from "./web_lib.mjs";
export * from "./web_lib.mjs";
/** Put the grid at `p` screens, without waiting. */
export const jump = (w, p) => w.page.locator(".grid-scroll-wrapper").evaluate((e, p) => { e.scrollTop = Math.round(p * e.clientHeight); }, p);
/** The numbers of an action worth keeping in the raw results. */
export const slim = (a) => Object.fromEntries(["last_ms", "until_ms", "api", "bytes", "cancelled", "script_ms", "layout_ms", "task_ms", "long_ms", "blocked_ms", "server_ms", "frame_max_ms", "frames_over50", "ready_ms", "quiet_ms"].filter((k) => a[k] !== undefined).map((k) => [k, Math.round(a[k] * 10) / 10]));
/** The API requests of an action per address, without pictures and thumbnails. */
export const calls = (a) => Object.fromEntries(Object.entries(a.names).filter(([k]) => !/thumbnails|assets|\.png|\.svg|jpe?g|webp|\.js|\.css|woff|manifest|^GET \/$/.test(k)));
/** Call a method of one of the page's own stores, or read a value of it (method = null). */
export const store = (w, name, method, ...args) => w.page.evaluate(([n, m, a]) => { const s = document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get(n); return m ? (s[m](...a), null) : JSON.parse(JSON.stringify(s[a[0]])); }, [name, method, args]);
/** The lightbox shows its picture. */
export const SHOWN = () => { const i = document.querySelector(".lightbox-media-inner img"); return !!i?.complete && i.naturalWidth > 0; };
export const GONE = (sel) => { const e = document.querySelector(sel); return !e || e.getClientRects().length === 0; };
/** Medians of one number over some actions. */
export const med = (l, k = "last_ms") => median(l.map((a) => a[k]));
export const tot = (l, k) => sum(l.map((a) => a[k]));
/** Go to `p` screens and wait until the grid is filled there. */
export const topOf = (w, p) => w.page.locator(".grid-scroll-wrapper").evaluate((e, p) => Math.min(Math.round(p * e.clientHeight), e.scrollHeight - e.clientHeight), p);
export const step = async (w, p, x = {}) => w.act("step", () => jump(w, p), { until: FILLED, arg: await topOf(w, p), ...x });
/** What the grid shows: ids on screen, and the line of text above it. */
export const seen = async (w) => ({ ids: (await w.ids()).slice(0, 60), url: new URL(w.page.url()).pathname + new URL(w.page.url()).search });
/** How many screens the grid is long. */
export const screens = (w) => w.page.locator(".grid-scroll-wrapper").evaluate((e) => e.scrollHeight / e.clientHeight);
/** Twelve turns of the mouse wheel, 60 ms apart, from `p` screens on; with the frames. */
export const wheel = async (w, p, turns = 12, dy = 240) => { await step(w, p); await w.page.mouse.move(800, 500); return w.act("wheel", async () => { for (let i = 0; i < turns; i++) { await w.page.mouse.wheel(0, dy); await sleep(60); } }, { frames: true }); };
/** Set a value of one of the page's own stores. */
export const put = (w, name, key, value) => w.page.evaluate(([n, k, v]) => { document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get(n)[k] = v; }, [name, key, value]);
/** Search the grid's text. */
export const search = async (w, text) => { const f = w.page.locator("input.stf-input"); if (!(await f.count()) || !(await f.first().isVisible())) await w.page.locator('button[aria-label="Search"]').first().click(); await f.first().fill(text); await f.first().press("Enter"); };
