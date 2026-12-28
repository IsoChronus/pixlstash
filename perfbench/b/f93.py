"""Smart score: after each batch of 64 the server looked how many pictures still wait; now it asks if one does."""
from _a_score import clear, look, scores, until, waiting
CLAIM = "with 100,000 waiting pictures the check after each batch went from 181 ms to 0.4 ms; a full rescore does it about 1,560 times"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, batches=32, runs=6),  # the whole library, so the last batch and its message to the grid too
    "large": dict(pictures=100_000, tags=5, faces=0, batches=100, runs=10),  # the first 6,400 of 100,000 waiting pictures
    # The worst shape for the change: 90,000 pictures still wait for their embedding (a large import), so the one it looks for is behind them.
    "no_embedding": dict(pictures=100_000, tags=5, faces=0, batches=20, bare=90_000, runs=6),
}
G = dict(role="guard", unit="ms")
METRICS = {
    "check": dict(role="claim", unit="ms", need=50, floor=20),  # one check, the mean of the stretch
    "stretch": dict(role="claim", unit="ms", need=1.2, floor=500),  # what the owner waits for: the time of so many batches
    "check_small": dict(floor=5, **G), "stretch_small": dict(floor=200, **G), "check_unready": dict(floor=20, **G), "stretch_unready": dict(floor=500, **G),
}


def seed(db, rng, case):
    if case.get("bare"): db.execute("UPDATE picture SET image_embedding=NULL WHERE id<=?", (case["bare"],))


def run(ctx):
    import time
    from pixlstash.tasks.smart_score_task import SmartScoreTask as T
    n, bare = ctx.case["pictures"], ctx.case.get("bare", 0); last = bare + ctx.case["batches"] * 64; whole = last >= n; last = min(last, n)
    with ctx.server(keep=("SMART_SCORE",)) as (srv, c):
        q, took, told, real = look(ctx), [], [], srv.vault.db.run_immediate_read_task
        def timed(fn, *a, **k):
            mine = getattr(fn, "__name__", "") in ("count_remaining", "find_pictures_missing_smart_score")
            t = time.perf_counter()
            try: return real(fn, *a, **k)
            finally: mine and took.append((time.perf_counter() - t) * 1e3)
        srv.vault.db.run_immediate_read_task = timed
        note = srv.vault.notify
        def notify(event, data=None): told.append((str(getattr(event, "name", event)), len((data or {}).get("picture_ids") or ()) if isinstance(data, dict) else 0)); return note(event, data)
        srv.vault.notify = notify
        t0 = clear(srv); tail = f"id>{max(bare, last - 256)} AND id<={last}"
        stretch = until(lambda: not q(f"SELECT 1 FROM picture WHERE {tail} AND smart_score IS NULL LIMIT 1"), t0)
        checks = took[:ctx.case["batches"]]; assert len(checks) >= ctx.case["batches"] * .8, (len(checks), "checks seen")
        until(lambda: not q(f"SELECT 1 FROM picture WHERE id>{bare} AND id<={last} AND smart_score IS NULL LIMIT 1"), t0)
        if whole: until(lambda: any(t[0] == "CHANGED_PICTURES" for t in told), t0, 30)
        name = "_unready" if bare else "_small" if whole else ""
        got = scores(q, f"id>{bare} AND id<={last}")
        return {"check" + name: sum(checks) / len(checks), "stretch" + name: stretch,
                "_check": dict(scored=len(got), mean=round(sum(got) / len(got), 3), left=waiting(q) if whole else None, told=[t[0] for t in told if t[0] == "CHANGED_PICTURES"][:1] if whole else None)}
