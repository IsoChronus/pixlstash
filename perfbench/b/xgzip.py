"""Opening PixlStash for the first time from another device: how much arrives and how long it takes.

Reached by: a phone, laptop or share link that opens a Docker or pip server for the first time, or the first time after an update.
first_load_* = only the files that index.html names, fetched by a plain client with six connections, like a browser on plain HTTP.
The 20 Mbit/s link is a loopback proxy: one budget for all connections, no added delay. *_ms from the browser (open_ms, paint_ms,
again_ms) come from a real headless Chromium with an empty cache on the case's own connection.
A request that stands for another device names the server "pixlstash.test"; one that stands for a browser on the server's own computer
names it 127.0.0.1. "another device, no limit": the browser gets the packed files over loopback itself, faster than any real network (what unpacking costs at most).
files_ms, again_files_ms: until the later of the two largest files has arrived in the browser, first and second visit. away_ms: the other device on a connection without any limit, which no real network is (the most that unpacking can cost).
Guards: a browser on the same computer, a client that takes no gzip, a second visit
(304 for every file) and many requests for one small file.
"""
import concurrent.futures as cf, gzip, hashlib, os, re, shutil, socket, threading, time

import _web

CLAIM = "The first visit from another device receives about a quarter of the data for the app's own files, so it opens sooner on a slow connection"
FRONTEND = True
S = dict(pictures=2000, tags=6, sets=2, embeddings=False)
CASES = {"this machine": dict(latency=0, mbit=0, runs=16, **S), "another device, no limit": dict(latency=0, mbit=0, away=True, runs=40, **S), "wired network, 1 Gbit/s": dict(latency=1, mbit=1000, runs=12, **S), "fast network, 10 Gbit/s": dict(latency=0, mbit=10_000, runs=16, **S), "home network, 100 Mbit/s": dict(latency=5, mbit=100, runs=10, **S),
         "weak Wi-Fi or mobile, 20 Mbit/s": dict(latency=20, mbit=20, runs=10, **S)}
METRICS = {"first_load_bytes": dict(role="claim", unit="B", need=2.0, floor=1_000_000), "first_load_20mbit_s": dict(role="claim", unit="s", need=1.43, floor=.3),
           "open_ms": dict(role="claim", unit="ms", need=1.1, floor=100), "paint_ms": dict(role="claim", unit="ms", need=1.1, floor=100),
           "local_ms": dict(unit="ms", floor=20), "away_ms": dict(unit="ms", floor=20), "away_cpu_ms": dict(unit="ms", floor=20), "plain_ms": dict(unit="ms", floor=20), "repeat_ms": dict(unit="ms", floor=20), "small_ms": dict(unit="ms", floor=.2),
           "again_ms": dict(unit="ms", floor=100), "files_ms": dict(unit="ms", floor=20), "again_files_ms": dict(unit="ms", floor=20), "again_paint_ms": dict(unit="ms", floor=100), "server_cpu_ms": dict(unit="ms", floor=20),
           "peak_mib": dict(unit="MiB", floor=2)}
NEW = {"accept-encoding": "gzip, deflate"}  # what browsers send on plain HTTP
AWAY = {**NEW, "host": "pixlstash.test"}  # the same from another device


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx)


class Link:
    """A loopback proxy in front of the server that passes on answers at *mbit* in all, like one slow connection."""

    def __init__(self, port, mbit):
        self.to, self.rate, self.free, self.lock = port, mbit * 125_000, 0.0, threading.Lock()
        self.s = socket.create_server(("127.0.0.1", 0)); self.port = self.s.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try: a, _ = self.s.accept()
            except OSError: return
            b = socket.create_connection(("127.0.0.1", self.to))
            for x, y, slow in ((a, b, False), (b, a, True)): threading.Thread(target=self.pump, args=(x, y, slow), daemon=True).start()

    def pump(self, x, y, slow):
        try:
            while data := x.recv(16384):
                if slow:
                    with self.lock: self.free = max(self.free, time.perf_counter()) + len(data) / self.rate; due = self.free
                    time.sleep(max(0, due - time.perf_counter()))
                y.sendall(data)
        except OSError: pass
        finally:
            for s in (x, y):
                try: s.shutdown(socket.SHUT_RDWR)
                except OSError: pass

    def close(self): self.s.close()


def fetch(port, names, headers, etags=None):
    """All *names* over six connections: ({name: (status, headers, body as sent)}, seconds)."""
    import httpx
    todo, got = iter(names), {}; lock = threading.Lock()
    def one():
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120) as c:
            c.headers.pop("accept-encoding", None); c.get("/assets/none")  # opens the connection; the server allows 120 other public requests a minute
            ready.wait()
            while True:
                with lock: n = next(todo, None)
                if n is None: return
                h = {**headers, **({"if-none-match": etags[n]} if etags else {})}
                q = c.build_request("GET", n, headers=h)
                if "accept-encoding" not in headers: q.headers.pop("accept-encoding", None)
                r = c.send(q, stream=True); body = b"".join(r.iter_raw()); r.close(); got[n] = (r.status_code, r.headers, body)
    ready = threading.Barrier(7)
    with cf.ThreadPoolExecutor(6) as pool:
        jobs = [pool.submit(one) for _ in range(6)]; ready.wait(); t = time.perf_counter()
        for j in jobs: j.result()
        return got, time.perf_counter() - t


def unpack(got): return {n: gzip.decompress(b) if h.get("content-encoding") == "gzip" else b for n, (_, h, b) in got.items()}


def run(ctx):
    import httpx
    out = {}; med = lambda v: sorted(v)[len(v) // 2]
    shutil.rmtree(f"{ctx.tmp}/browser", ignore_errors=True)  # the folder of the last run holds a full cache
    with _web.serve(ctx) as s:
        ctx.notes["idle_s"] = _web.idle(s)
        page = httpx.get(s.url + "/").text
        names = sorted(set(re.findall(r'(?:src|href)="(/assets/[^"]+)"', page))); assert names, page[:500]  # how many there are depends on the build tool
        s.reset_peak(); base = s.mem()
        fetch(s.port, names, AWAY)  # the first answers of a new process, not timed
        got, _ = fetch(s.port, names, AWAY); assert all(v[0] == 200 for v in got.values())
        out["first_load_bytes"] = sum(len(v[2]) for v in got.values()); files = unpack(got)
        assert sum(map(len, files.values())) > 3_000_000, {n: len(b) for n, b in files.items()}
        for n, b in files.items():
            with open(f"{ctx.code}/pixlstash/frontend/dist{n}", "rb") as f: assert f.read() == b, n
        link = Link(s.port, 20); out["first_load_20mbit_s"] = med([fetch(link.port, names, AWAY)[1] for _ in range(3)]); link.close()
        here, _ = fetch(s.port, names, NEW); assert unpack(here) == files; ctx.notes["here_bytes"] = sum(len(v[2]) for v in here.values())
        for ms, cpu, who in (("local_ms", "server_cpu_ms", NEW), ("away_ms", "away_cpu_ms", AWAY)):
            c0 = s.cpu()
            out[ms] = med([(lambda t: (unpack(fetch(s.port, names, who)[0]), (time.perf_counter() - t) * 1e3)[1])(time.perf_counter()) for _ in range(7)])
            out[cpu] = (s.cpu() - c0) / 7 * 1e3
        plain, _ = fetch(s.port, names, {}); assert all("content-encoding" not in v[1] for v in plain.values()) and unpack(plain) == files
        out["plain_ms"] = med([fetch(s.port, names, {})[1] * 1e3 for _ in range(7)])
        tags = {n: v[1]["etag"] for n, v in got.items()}
        same, _ = fetch(s.port, names, AWAY, tags); assert all(v[0] == 304 and not v[2] for v in same.values())
        out["repeat_ms"] = med([fetch(s.port, names, AWAY, tags)[1] * 1e3 for _ in range(7)])
        folder = f"{ctx.code}/pixlstash/frontend/dist/assets"  # small: a part of the app that a click loads later
        small = min((f for f in os.listdir(folder) if f.endswith((".js", ".css"))), key=lambda f: (os.path.getsize(f"{folder}/{f}"), f))
        with httpx.Client(base_url=s.url) as c:
            r = c.get(f"/assets/{small}"); assert r.status_code == 200 and len(r.content) == os.path.getsize(f"{folder}/{small}"), (small, r.status_code)
            out["small_ms"] = ctx.time(lambda: c.get(f"/assets/{small}"), 200, 20)
        out["peak_mib"] = s.mem("VmHWM") - base  # all loads above, the slow connection and the plain files included
        ctx.notes["build_bytes"] = sum(os.path.getsize(f"{folder}/{f}") for f in os.listdir(folder)); ctx.notes["files"] = len(names)
        web = _web.node(ctx, "xgzip.mjs", s); ctx.notes["web"] = web.pop("_notes"); seen = web.pop("_check"); out.update(web)
    out["_check"] = {"files": hashlib.sha256(b"".join(n.encode() + files[n] for n in names)).hexdigest(), "seen": seen}
    return out
