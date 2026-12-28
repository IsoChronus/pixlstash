"""While every face is of the face model in use, the check for older faces does not read the whole face table on each pass."""
from types import SimpleNamespace as NS
from _b import digest, server
CLAIM = "a pass that finds no older face stands for 5 minutes, and older faces are found as before"
# Every picture has one face with an embedding of the model in use: the state in which each pass reads everything for nothing.
CASES = {
    "small": dict(pictures=2000, tags=10, faces=1, runs=6),
    "large": dict(pictures=100_000, tags=10, faces=1, runs=10),
}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    # One pass after a pass that found nothing.
    "idle_ms": C(10, 1), "idle_steps": C(10, 5, "ksteps"), "idle_read": C(10, 1, "MiB"),
    # The 30 passes of 5 minutes at the planner's longest interval, 10 s, by a finder that has not looked before.
    "minutes_ms": C(10, 10), "minutes_steps": C(10, 50, "ksteps"), "minutes_read": C(10, 1, "MiB"),
    # The first pass after a start, and a pass while older faces wait for a refresh.
    "first_ms": G(20), "first_steps": G(20, "ksteps"), "waiting_ms": G(20), "waiting_steps": G(20, "ksteps"),
}
PACK, OLD = "buffalo_l", "an-older-pack"


def read_mib():
    """MiB this process has read from files, the page cache of the system included."""
    return next(int(l.split()[1]) for l in open("/proc/self/io") if l.startswith("rchar")) / 2**20


def run(ctx):
    from pixlstash.tasks import missing_face_model_refresh_finder as mod
    clock = NS(t=1000.0); mod.time = NS(monotonic=lambda: clock.t)
    engine = NS(insightface_model_pack=PACK)
    out = {}
    with server(ctx) as (srv, _):
        db = srv.vault.db
        new = lambda: mod.MissingFaceModelRefreshFinder(db, lambda: engine)

        def nothing(f): assert f.find_task() is None

        def count(name, fn):
            before = read_mib()
            with ctx.sql() as q: fn()
            out[name + "_steps"] = q.steps; ctx.notes[name + "_statements"] = q.n; return read_mib() - before

        def minutes():
            f = new()
            for _ in range(30): nothing(f); clock.t += 10

        def write(sql, rows): db.run_task(lambda s: (s.connection().exec_driver_sql(sql, rows), s.commit())[1])

        out["first_ms"] = ctx.time(lambda: nothing(new()), n=9, warm=2)
        count("first", lambda: nothing(new()))
        f = new(); nothing(f)
        out["idle_ms"] = ctx.time(lambda: nothing(f), n=9, warm=2)
        out["idle_read"] = count("idle", lambda: nothing(f))
        out["minutes_ms"] = ctx.time(minutes, n=3, warm=0)
        out["minutes_read"] = count("minutes", minutes)

        # 200 pictures spread over the library get an older face. The end of the run makes them current again, so every run starts equal.
        n = ctx.case["pictures"]; old = list(range(7, n + 1, n // 200))[:200]
        nothing(f); write("UPDATE face SET model_pack=? WHERE picture_id=?", [(OLD, i) for i in old])
        clock.t += 301

        def waiting():
            t = f.find_task(); assert t is not None; f.on_task_complete(t, None)
        out["waiting_ms"] = ctx.time(waiting, n=9, warm=2)
        count("waiting", waiting)
        batches = []
        while (t := f.find_task()) is not None:
            batches.append(t.params["picture_ids"])
            write("UPDATE face SET model_pack=? WHERE picture_id=?", [(PACK, i) for i in batches[-1]]); f.on_task_complete(t, None)
        assert sorted(i for b in batches for i in b) == old, len(batches)
        # Another model in the settings: the same finder sees it on its next pass, without a wait.
        nothing(f); engine.insightface_model_pack = "another-pack"
        t = f.find_task(); assert t is not None
        ctx.notes["batches"] = [len(b) for b in batches]
        return {**out, "_check": {"batches": digest(batches), "other_model": t.params["picture_ids"]}}
