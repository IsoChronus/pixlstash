// The built page of one arm in front of the one server of a run: for the probes that show several arms at once.
import http from "node:http";
import net from "node:net";
import { createReadStream, existsSync } from "node:fs";
import { extname } from "node:path";
import { arg } from "./web_lib.mjs";

const TYPE = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".woff": "font/woff", ".ico": "image/x-icon", ".json": "application/json", ".webp": "image/webp" };

/** The arm's built page in front of the one server. */
export async function front(arm) {
  const dist = `${arg.arms}/${arm}/pixlstash/frontend/dist`, to = new URL(arg.base), agent = new http.Agent({ keepAlive: true, maxSockets: 64 });
  const s = http.createServer((q, a) => {
    const path = q.url.split("?")[0], file = path === "/" ? "/index.html" : path;
    if (file === "/index.html" || file.startsWith("/assets/")) {
      if (file.includes("..") || !existsSync(dist + file)) { a.writeHead(404); return a.end(); }
      a.writeHead(200, { "content-type": TYPE[extname(file)] || "application/octet-stream", "cache-control": file === "/index.html" ? "no-cache" : "public, max-age=31536000, immutable" });
      return createReadStream(dist + file).pipe(a);
    }
    const up = http.request({ host: to.hostname, port: to.port, method: q.method, path: q.url, headers: q.headers, agent }, (r) => { a.writeHead(r.statusCode, r.headers); r.pipe(a); });
    a.on("close", () => up.destroy()); up.on("error", () => a.destroy()); q.pipe(up);
  });
  s.on("upgrade", (q, sock, head) => {
    const c = net.connect(to.port, to.hostname, () => { c.write(`${q.method} ${q.url} HTTP/1.1\r\n` + Object.entries(q.headers).map(([k, v]) => `${k}: ${v}\r\n`).join("") + "\r\n"); c.write(head); sock.pipe(c); c.pipe(sock); });
    c.on("error", () => sock.destroy()); sock.on("error", () => c.destroy());
  });
  await new Promise((r) => s.listen(0, "127.0.0.1", r));
  return `http://127.0.0.1:${s.address().port}`;
}
