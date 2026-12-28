// An open window without a browser: the arm's own socket and history code, fed with messages the arm's server made.
// argv: a JSON file {messages, answers, gap}. Prints {requests, others, bytes, after}.
import { createRequire } from "node:module"; import { pathToFileURL } from "node:url"; import { mock } from "node:test"; import fs from "node:fs"; import os from "node:os"; import path from "node:path";
const FE = path.join(process.env.ARM, "frontend"), need = createRequire(path.join(FE, "package.json")), load = (n) => import(pathToFileURL(need.resolve(n)).href);
const { messages, person, answers, gap } = JSON.parse(fs.readFileSync(process.argv[2], "utf8")), log = console.log;
const { JSDOM } = need("jsdom"), dom = new JSDOM("<!doctype html><div id=app></div>", { url: "http://localhost/", pretendToBeVisual: false }), W = dom.window;
for (const k of ["document", "location", "localStorage", "sessionStorage", "HTMLElement", "Element", "Node", "SVGElement", "Event", "CustomEvent", "KeyboardEvent", "MouseEvent", "MutationObserver", "getComputedStyle", "XMLHttpRequest", "FormData"]) Object.defineProperty(globalThis, k, { value: W[k], configurable: true, writable: true });
globalThis.window = globalThis; globalThis.addEventListener = W.addEventListener.bind(W); globalThis.removeEventListener = W.removeEventListener.bind(W); globalThis.dispatchEvent = W.dispatchEvent.bind(W);
globalThis.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
globalThis.requestAnimationFrame = (f) => setTimeout(f, 16); globalThis.cancelAnimationFrame = clearTimeout;
globalThis.ResizeObserver = globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
let socket = null; globalThis.WebSocket = class { static OPEN = 1; constructor() { this.readyState = 1; socket = this; } send() {} close() {} };
console.log = console.warn = console.info = console.debug = () => {};
const { createServer } = await import(pathToFileURL(path.join(path.dirname(need.resolve("vite/package.json")), "dist/node/index.js")).href);
const vite = await createServer({ root: FE, logLevel: "silent", server: { middlewareMode: true, hmr: false, ws: false, watch: null }, appType: "custom", optimizeDeps: { noDiscovery: true, include: [] }, cacheDir: fs.mkdtempSync(path.join(os.tmpdir(), "vite-")) });
const src = (p) => vite.ssrLoadModule("/src/" + p), { apiClient } = await src("utils/apiClient.js"), { useUpdatesSocket } = await src("composables/useUpdatesSocket.js"), { useOperationStore } = await src("stores/useOperationStore.js");
const { createApp, ref, h } = await load("vue"), { createPinia, setActivePinia } = await import(pathToFileURL(fs.realpathSync(path.join(FE, "node_modules/pinia/dist/pinia.mjs"))).href);
const asked = []; let bytes = 0;
apiClient.defaults.adapter = async (config) => {
  const q = new URLSearchParams(config.params || {}).toString(), url = String(config.url).replace(/^\/api\/v1/, "") + (q ? "?" + q : ""), text = answers[url]; asked.push(url); if (text) bytes += Buffer.byteLength(text);
  return { data: text ? JSON.parse(text) : [], status: 200, statusText: "OK", headers: {}, config };
};
const pinia = createPinia(); setActivePinia(pinia);
const flush = async () => { for (let i = 0; i < 12; i++) await new Promise((r) => setImmediate(r)); };
const history = () => asked.filter((u) => u.startsWith("/operations")).length, none = () => {};
mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: Date.now() });
const app = createApp({ setup() { useUpdatesSocket({ gridContainer: ref(null), refreshSidebar: none, refreshSidebarDebounced: none, refreshSidebarPicturesDebounced: none, onCharactersChanged: none }).connectUpdatesSocket(); return () => h("i"); } });
app.use(pinia); app.mount(document.getElementById("app")); await flush();
const store = useOperationStore(); await store.refresh({ narrate: false }); await flush();
const first = history(), bytes0 = bytes, all0 = asked.length, run = async (m, wait) => { socket.onmessage({ data: JSON.stringify(m) }); for (let t = 0; t < wait; t += 300) { mock.timers.tick(Math.min(300, wait - t)); await flush(); } };
for (const m of messages) await run(m, gap);
const requests = history() - first, sent = bytes - bytes0, others = asked.length - all0 - requests;
await run(person, gap); const after = history() - first - requests;
log(JSON.stringify({ first, requests, others, bytes: sent, after, shown: store.operations.length })); process.exit(0);
