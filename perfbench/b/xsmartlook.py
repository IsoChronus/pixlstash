"""Smart sets in a project that holds most of the library, and in a library with many deleted pictures of its stacks.

Reached by: a smart set the owner put in a project (its rule then covers that project), after pictures are rated or
tagged; and a library after duplicates were cleaned up: every picture is the cover of a stack whose others are deleted.
"""
import json
from _b import cohesion, digest, extras, server
from xsmart import C, G, rss, state
CLAIM = "pictures join a smart set in a large project without a read of the whole project"
B = dict(tags=10, embeddings=False, hashes=True)
CASES = {
    "project small": dict(pictures=2000, part="project", runs=16, **B), "project medium": dict(pictures=20_000, part="project", runs=12, **B),
    "project large": dict(pictures=100_000, part="project", runs=10, **B),
    # One picture in five is live, so 2,000 and 20,000 live ones.
    "deleted small": dict(pictures=10_000, part="deleted", runs=16, **B), "deleted medium": dict(pictures=100_000, part="deleted", runs=10, **B),
}
WRITES = True
METRICS = {
    "fill_ms": G(20), "fill_wait": G(20), "join40_ms": G(20), "join40_wait": C(1.2, 1), "join1_ms": G(20), "join1_wait": G(20),
    "idle_ms": G(20), "idle_wait": G(20), "leave40_ms": G(20), "leave40_wait": G(20), "wide_fill_ms": G(100), "wide_fill_wait": G(100), "wide_idle_ms": G(20),
    "add5_ms": G(20), "add200_ms": G(20), "peak_mib": G(5, "MiB"),
}
SMALL, WIDE, PLAIN = 100, 101, 102  # state() looks at sets from 100 on
RULES = {SMALL: "min_score=5&format=PNG", WIDE: "min_score=1"}


def seed(db, rng, case):
    n, project = case["pictures"], case["part"] == "project"
    extras(db, rng, n, stack_every=40 if project else n)
    for i, q in RULES.items(): db.execute("INSERT INTO pictureset(id, name, locked, smart) VALUES(?, ?, 0, ?)", (i, f"Smart {i}", json.dumps({"filter": q, "removed": []})))
    db.execute("INSERT INTO pictureset(id, name, locked) VALUES(?, 'By hand', 0)", (PLAIN,))
    if project:
        db.executemany("INSERT INTO picturesetprojectmember(set_id, project_id) VALUES(?, 1)", [(SMALL,), (WIDE,)])
        db.execute("UPDATE pictureset SET project_id=1 WHERE id IN (?, ?)", (SMALL, WIDE))
        db.execute("INSERT OR IGNORE INTO pictureprojectmember(picture_id, project_id) SELECT id, 1 FROM picture WHERE id % 10 <> 0 OR id % 20 = 0")
        return
    day = "2024-01-01 08:00:00.000000"
    db.execute("DELETE FROM stackcohesion")
    db.execute("INSERT INTO picturestack(id, created_at, updated_at) SELECT 1000000 + id, ?, ? FROM picture WHERE id % 5 = 0", (day, day))
    db.execute("UPDATE picture SET stack_id=1000000 + id - id % 5, stack_position=id % 5, deleted=(id % 5 <> 0), deleted_at=CASE WHEN id % 5 <> 0 THEN ? END WHERE id >= 5", (day,))
    cohesion(db)


def look():
    """Page cache of every open connection, the heap of glibc, in MiB."""
    import ctypes, gc, sqlite3
    lib = ctypes.CDLL("libsqlite3.so.0"); got = []
    for c in gc.get_objects():
        if isinstance(c, sqlite3.Connection):
            db = ctypes.c_void_p.from_address(id(c) + 16).value
            if not db: continue
            a, b = ctypes.c_int(), ctypes.c_int(); lib.sqlite3_db_status(ctypes.c_void_p(db), 1, ctypes.byref(a), ctypes.byref(b), 0); got.append(round(a.value / 2**20, 1))
    class M(ctypes.Structure): _fields_ = [(k, ctypes.c_size_t) for k in "arena ordblks smblks hblks hblkhd usmblks fsmblks uordblks fordblks keepcost".split()]
    f = ctypes.CDLL(None).mallinfo2; f.restype = M; m = f()
    return {"caches": got, "arena": round(m.arena / 2**20, 1), "mmapped": round(m.hblkhd / 2**20, 1), "used": round(m.uordblks / 2**20, 1), "free": round(m.fordblks / 2**20, 1)}


def heap():
    """The heap of glibc in MiB: in use, free, all."""
    import ctypes
    class M(ctypes.Structure): _fields_ = [(k, ctypes.c_size_t) for k in "arena ordblks smblks hblks hblkhd usmblks fsmblks uordblks fordblks keepcost".split()]
    f = ctypes.CDLL(None).mallinfo2; f.restype = M; m = f()
    return [round(x / 2**20, 1) for x in (m.uordblks, m.fordblks, m.arena + m.hblkhd)]


def run(ctx):
    from sqlalchemy import text
    from pixlstash.database import DBPriority
    from pixlstash.utils.service.smart_set_refresher import refresh_smart_sets
    out, check = {}, {}
    with server(ctx) as (srv, c):
        db = srv.vault.db
        read = lambda q: db.run_immediate_read_task(lambda s: [r[0] for r in s.execute(text(q))])

        def sql(q): db.run_task(lambda s: (s.execute(text(q)), s.commit())[1], priority=DBPriority.IMMEDIATE)

        def refresh(name, set_id, before=(None,)):
            took, waits, n = [], [], []
            for q in before:
                if q: sql(q)
                a = heap()
                with ctx.writer_probe(srv) as w: ms, ids = ctx.once(lambda: refresh_smart_sets(srv, [set_id]))
                inner.append((name, round(rss("VmHWM") - start[0], 1), round(rss("VmRSS") - start[0], 1), a, heap()))
                took.append(ms); waits.append(w.longest); n.append(len(ids))
            out[name + "_ms"], out[name + "_wait"] = sorted(took)[len(took) // 2], sorted(waits)[len(waits) // 2]
            check[name] = [n, db.run_immediate_read_task(state)]
            inner.append((name + " state", round(rss("VmHWM") - start[0], 1), round(rss("VmRSS") - start[0], 1), heap()))
            steps.append((name, round(rss("VmHWM") - start[0], 1), round(rss("VmRSS") - start[0], 1))); looks.append((*steps[-1], heap()))
            open("/proc/self/clear_refs", "w").write("5")

        def py():
            """Python's own highest memory in one idle refresh of the wide set, and what holds it."""
            import tracemalloc
            tracemalloc.start(); refresh_smart_sets(srv, [WIDE]); b = tracemalloc.get_traced_memory()[0]; tracemalloc.reset_peak(); refresh_smart_sets(srv, [WIDE]); got = tracemalloc.get_traced_memory(); tracemalloc.stop()
            return [round((got[1] - b) / 2**20, 2), round((got[0] - b) / 2**20, 2)]

        inner = []; looks = []; steps, start = [], [rss("VmRSS")]
        with ctx.peak() as p:
            refresh("fill", SMALL)
            # PNG pictures without a rating; the project's own when there is one. Some are in stacks.
            free = read("SELECT id FROM picture p WHERE format='PNG' AND score IS NULL AND NOT deleted AND EXISTS(SELECT 1 FROM pictureprojectmember m WHERE m.picture_id=p.id AND m.project_id=1) ORDER BY id"
                        if ctx.case["part"] == "project" else "SELECT id FROM picture WHERE format='PNG' AND score IS NULL AND NOT deleted ORDER BY id")
            rate = lambda ids, score: f"UPDATE picture SET score={score} WHERE id IN ({','.join(map(str, ids))})"
            one = [[p] for p in free[-3:]]; step = (len(free) - 3) // 40; forty = [free[k::step][:40] for k in range(3)]
            assert len({x for g in forty + one for x in g}) == 123, len(free)
            refresh("join40", SMALL, [rate(g, 5) for g in forty])
            refresh("join1", SMALL, [rate(g, 5) for g in one])
            refresh("idle", SMALL, (None,) * 3)
            refresh("leave40", SMALL, [rate(g, "NULL") for g in forty])
            refresh("wide_fill", WIDE); refresh("wide_idle", WIDE, (None,) * 3); out.pop("wide_idle_wait")
        out["peak_mib"] = max(x[1] for x in steps); print("STEPS", start[0], steps, flush=True); ctx.notes["steps"] = steps; ctx.notes["look"] = looks; ctx.notes["inner"] = inner; ctx.notes["py"] = py()
        srv.smart_set_refresher.close()  # a hand add's own refresh would run beside the next one
        live = read("SELECT id FROM picture WHERE NOT deleted ORDER BY id")

        def add(ids): r = c.post(f"{ctx.api}/picture_sets/{PLAIN}/members", json={"picture_ids": ids}); assert r.status_code == 200, r.text
        five = iter([live[k::97][:5] for k in range(6)]); many = iter([live[k::(len(live) - 9) // 200][:200] for k in range(6, 10)])
        out["add5_ms"] = ctx.time(lambda: add(next(five)), n=5); out["add200_ms"] = ctx.time(lambda: add(next(many)), n=3)
        check["add"] = db.run_immediate_read_task(state)
    return {**out, "_check": check}
