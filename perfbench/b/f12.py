"""Tag scan: how much memory the comparison of all pictures takes."""
from _a import h
from _a_scan import listed, seed, start
CLAIM = "a scan of 100,000 pictures kept two copies of 200 MB, and four for a short time; now one, and two for a short time; none for a tag nobody has used"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=6),  # one scan compares every picture with every other one and takes a minute; memory hardly varies
}
M = dict(unit="MiB", floor=20)
METRICS = {
    "during": dict(role="claim", need=1.3, **M), "peak": dict(role="claim", need=1.3, **M), "unused_tag_peak": dict(role="claim", need=1.3, **M),
    "left_after": dict(role="guard", **M), "scan": dict(role="guard", unit="ms", floor=100), "unused_tag_scan": dict(role="guard", unit="ms", floor=100), "grid_beside": dict(role="guard", unit="ms", floor=50),
}


def run(ctx):
    import statistics, threading, time
    from _a_stats import Panel
    out, answers = {}, {}
    for tag, name in (("scan me", ""), ("never used", "unused_tag_")):  # a new server each time: memory that Python gave back is not always seen as free
        with ctx.serve() as s:
            p = Panel(ctx, s); start(p.c, ctx.api, "nobody has this"); base = s.mem(); s.reset_peak(); seen, reads, stop = [], [], threading.Event()
            def watch():
                while not stop.wait(.05): seen.append(s.mem())
            q = Panel(ctx, s)
            def look():
                while True:  # one read at least: a small library is scanned before a second one can start
                    t = time.perf_counter(); q.get("/pictures?sort=DATE&descending=true&offset=0&limit=200&fields=grid"); reads.append((time.perf_counter() - t) * 1e3)
                    if stop.wait(.05): return
            def scan():
                r = start(p.c, ctx.api, tag); answers[tag + " counts"] = {k: r[k] for k in ("count", "added", "removed", "scanned")}
            t = threading.Thread(target=watch, daemon=True); t.start(); out[name + "scan"] = ctx.once(scan)[0]; stop.set(); t.join()
            out[name + "peak"] = s.mem("VmHWM") - base
            if not name:
                out["during"], out["left_after"] = statistics.median(seen) - base, s.mem() - base
                stop.clear(); t = threading.Thread(target=look, daemon=True); t.start(); scan(); time.sleep(.2); stop.set(); t.join(); out["grid_beside"] = max(reads)
            answers[tag] = h(rows := listed(p.c, ctx.api, tag)); assert rows, "the scan found nothing"
    out["_check"] = answers
    return out
