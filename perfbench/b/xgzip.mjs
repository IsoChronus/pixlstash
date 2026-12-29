// A real browser with an empty cache (under another name than 127.0.0.1 when it stands for another device) opens the app on the case's connection, closes it, and opens it again with the cache it has.
import { open, main, arg, sleep } from "./web_lib.mjs";
main(async () => {
  const { latency, mbit, away } = arg.case;
  const visit = async () => {
    const w = await open({ persistent: arg.tmp + "/browser", net: latency || mbit ? { latency, mbit } : null, host: away || latency || mbit ? "pixlstash.test" : undefined });
    const g = await w.goto("/"), files = w.log.filter((r) => /\/assets\//.test(r.url));
    const paint = await w.page.evaluate(() => performance.getEntriesByName("first-contentful-paint")[0]?.startTime);
    const ends = await w.page.evaluate(() => performance.getEntriesByType("resource").filter((e) => /\/assets\//.test(e.name)).sort((a, b) => b.decodedBodySize - a.decodedBodySize).slice(0, 2).map((e) => e.responseEnd));
    await w.close(); await sleep(300);
    return { ends, ready: g.ready_ms, quiet: g.quiet_ms, paint, bytes: files.reduce((n, r) => n + r.bytes, 0), sent: files.filter((r) => r.sent).length, failed: files.filter((r) => r.state === "failed" || r.status >= 400).length, names: [...new Set(files.map((r) => r.url.split("/").pop()))].sort() };
  };
  const cold = await visit(), again = await visit();
  return { open_ms: cold.ready, paint_ms: cold.paint, again_ms: again.ready, files_ms: Math.max(...cold.ends), again_files_ms: Math.max(...again.ends), again_paint_ms: again.paint, _check: [cold.names, cold.failed, again.failed], _notes: { cold: { ...cold, names: cold.names.length }, again: { ...again, names: again.names.length } } };
});
