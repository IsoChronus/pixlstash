import { open, main, arg, median, proxy, sleep } from "./web_lib.mjs";
main(async () => {
  const day = 864e5, seen = {}, { days, latency, mbit } = arg.case;
  const p = await proxy({ headers: (h, url) => { if (!url.startsWith("/assets/")) return; seen.cc = h["cache-control"] || "none"; h.date = new Date(Date.now() - day).toUTCString(); if (h["last-modified"]) h["last-modified"] = new Date(Date.now() - day * (1 + days)).toUTCString(); } });
  const visit = async () => {
    const w = await open({ base: p.base, persistent: arg.tmp + "/browser", net: latency || mbit ? { latency, mbit } : null });
    const g = await w.goto("/"), files = w.log.filter((r) => /\/assets\//.test(r.url)), page = w.log.find((r) => new URL(r.url).pathname === "/");
    const paint = await w.page.evaluate(() => performance.getEntriesByName("first-contentful-paint")[0]?.startTime);
    await w.close(); await sleep(500);
    return { ready: g.ready_ms, paint, quiet: g.quiet_ms, asked: files.filter((r) => r.sent).length, n: files.length, not_modified: files.filter((r) => r.status === 304).length, bytes: g.bytes, server_ms: g.server_ms, page: [page?.sent, page?.status], names: [...new Set(files.map((r) => r.url.split("/").pop()))].sort() };
  };
  const cold = await visit(), again = [await visit(), await visit()], m = (k) => median(again.map((v) => v[k])); p.close();
  return { asked: m("asked"), reopen_ms: m("ready"), server_ms: m("server_ms"), cold_ms: cold.ready, cold_asked: cold.asked,
    _check: [cold.names, again.map((v) => [v.names, v.page])], _notes: { header: seen.cc, cold: { ...cold, names: 0 }, again: again.map((v) => ({ ...v, names: 0 })) } };
});
