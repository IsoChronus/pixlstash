"""Smart sets: what a refresh that changes nothing needs in a process that has not filled the set itself."""
from _b import digest, server
from xsmart import BIG, FEW, RULES, seed, state  # noqa: F401  (the same library and the same three sets)
CLAIM = "a refresh with nothing to change is faster and needs no more memory, right after the app starts and later"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, hashes=True, runs=20),
    "medium": dict(pictures=20_000, tags=10, embeddings=False, hashes=True, runs=16),
    "large": dict(pictures=100_000, tags=10, embeddings=False, hashes=True, runs=10),
}
WRITES = True
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "first_ms": G(20), "first_peak": G(5, "MiB"), "again_peak": G(5, "MiB"), "again_ms": G(20), "settled_mib": G(5, "MiB"),
    "few_peak": G(5, "MiB"), "small_first_peak": G(5, "MiB"), "total_peak": G(5, "MiB"),
    # The highest level of a step above the level before the first refresh. A peak starts from what the step before left behind.
    "first_top": G(5, "MiB"), "again_top": G(5, "MiB"), "few_top": G(5, "MiB"),
}


def rss(key): return next(int(l.split()[1]) / 1024 for l in open("/proc/self/status") if l.startswith(key))


def prepare(ctx):
    """Each arm fills the sets once, in a process of its own."""
    from pixlstash.utils.service.smart_set_refresher import refresh_smart_sets
    with server(ctx) as (srv, c):
        for set_id in RULES: refresh_smart_sets(srv, [set_id])
        srv.smart_set_refresher.close()


def run(ctx):
    from sqlalchemy import text
    from pixlstash.database import DBPriority
    from pixlstash.utils.service.smart_set_refresher import refresh_smart_sets
    out = {}
    with server(ctx) as (srv, c):
        db = srv.vault.db
        srv.smart_set_refresher.close()  # no refresh of its own beside the measured ones
        before = db.run_immediate_read_task(state)
        start = rss("VmRSS")
        tops = []

        def step(name, set_id):
            with ctx.peak() as p: ms, ids = ctx.once(lambda: refresh_smart_sets(srv, [set_id]))
            tops.append(rss("VmHWM") - start)
            out[name + "_peak"] = p.mib
            return ms, list(ids)

        out["first_ms"], a = step("first", BIG)
        times = [step("again", BIG)[0]]; peak = out["again_peak"]
        for _ in range(4): times.append(step("again", BIG)[0]); peak = max(peak, out["again_peak"])
        out["again_ms"], out["again_peak"] = sorted(times)[2], peak
        out["settled_mib"] = rss("VmRSS") - start
        idle = db.run_immediate_read_task(state)
        step("small_first", FEW)
        ids = ("SELECT id FROM picture WHERE score IS NOT NULL AND stack_id IS NULL AND NOT deleted ORDER BY id DESC LIMIT 40")
        db.run_task(lambda s: (s.execute(text(f"UPDATE picture SET score = NULL WHERE id IN ({ids})")), s.commit())[1], priority=DBPriority.IMMEDIATE)
        _, b = step("few", BIG)
        out["total_peak"] = max(tops)
        out["first_top"], out["again_top"], out["few_top"] = tops[0], max(tops[1:6]), tops[-1]
        after = db.run_immediate_read_task(state)
    return {**out, "_check": {"idle_changes": a, "same": before == idle, "few": [len(b), digest(b)], "after": after}}
