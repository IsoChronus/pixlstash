// A real browser with an empty cache (under another name than 127.0.0.1 when it stands for another device) opens the app on the case's connection, closes it, and opens it again with the cache it has.
import { open, main, arg, sleep } from "./web_lib.mjs";
main(async () => {
  const { latency, mbit } = arg.case;
  const visit = async () => {
    const w = await open({ persistent: arg.tmp + "/browser", net: latency || mbit ? { latency, mbit } : null, host: latency || mbit ? "pixlstash.test" : undefined });
    const g = await w.goto("/"), files = w.log.filter((r) => /\/assets\//.test(r.url));
    const paint = await w.page.evaluate(() => performance.getEntriesByName("first-contentful-paint")[0]?.startTime);
    await w.close(); await sleep(300);
    return { ready: g.ready_ms, quiet: g.quiet_ms, paint, bytes: files.reduce((n, r) => n + r.bytes, 0), sent: files.filter((r) => r.sent).length, failed: files.filter((r) => r.state === "failed" || r.status >= 400).length, names: [...new Set(files.map((r) => r.url.split("/").pop()))].sort() };
  };
  const cold = await visit(), again = await visit();
  return { open_ms: cold.ready, paint_ms: cold.paint, again_ms: again.ready, _check: [cold.names, cold.failed, again.failed], _notes: { cold: { ...cold, names: cold.names.length }, again: { ...again, names: again.names.length } } };
});
