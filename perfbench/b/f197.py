"""Tag scan started through the API: runs as a task instead of inside the request."""
from _a import h
from _a_scan import listed, start
CLAIM = "a scan kept its caller waiting until it was done (0.75 s at 10,000 pictures, 39 s at 80,000 on 4 cores); the request now answers at once"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "large": dict(pictures=40_000, tags=5, faces=0, runs=8),  # the time grows with the square of the size: 100,000 pictures would take a minute for each scan
}
G = dict(role="guard", unit="ms", floor=100)
METRICS = {"request": dict(role="claim", unit="ms", need=5, floor=50), "until_listed": G, "two_until_listed": G, "grid_beside": G, "import_beside": G}


def seed(db, rng, case):
    import _a_scan
    _a_scan.seed(db, rng, case)
    db.executescript("".join(f"INSERT INTO tag(picture_id, tag) SELECT picture_id, 'other {k}' FROM tag WHERE tag='scan me';" for k in (1, 2, 3)))


def run(ctx):
    import time
    from _a_stats import Panel, GRID
    from _a_write import settle, staged, zip_of
    out, answers = {}, {}
    with ctx.serve() as s:
        p = Panel(ctx, s); c, api = p.c, ctx.api
        def wait(tags, t0):
            for tag in tags:
                while not (rows := listed(c, api, tag)): time.sleep(.05)
                answers[tag] = h(rows)
            return (time.perf_counter() - t0) * 1e3
        def begin(tags):
            """Send the scans at the same time, each from its own thread."""
            import threading
            ts = [threading.Thread(target=lambda tag=tag: start(ctx.login(s), api, tag), daemon=True) for tag in tags]
            t0 = time.perf_counter(); [t.start() for t in ts]; return t0, ts
        t0 = time.perf_counter(); start(c, api, "scan me"); out["request"] = (time.perf_counter() - t0) * 1e3; out["until_listed"] = wait(["scan me"], t0)
        settle(s); t0, ts = begin(["other 1", "other 2"]); out["two_until_listed"] = wait(["other 1", "other 2"], t0); [t.join() for t in ts]
        settle(s); data = zip_of(20, 5); t0, ts = begin(["other 3"]); time.sleep(.1); out["import_beside"] = staged(c, api, data)
        reads = []
        while not listed(c, api, "other 3") or not reads: t = time.perf_counter(); p.get(GRID); reads.append((time.perf_counter() - t) * 1e3)
        out["grid_beside"] = max(reads); [t.join() for t in ts]
    out["_check"] = answers
    return out
