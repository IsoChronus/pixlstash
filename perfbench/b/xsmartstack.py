"""Smart sets: many pictures join or leave, alone or with their stacks, and the smallest change that has a stack.

Reached by: the owner rates 100 or some thousand pictures at once, or takes the rating away again; many of them are the
covers of stacks. The rule sees the cover, the refresh brings in or takes out the whole stack. Or one picture is put into,
or taken out of, the stack of a member. The set is empty before each join: that is where the writer has the least else to do.
"""
import json
import time
from statistics import median
from _b import digest, extras, server
from xsmart import C, G, outside, rss
CLAIM = "a change of thousands of pictures in a smart set, with or without stacks, holds up other saves for less time"
B = dict(tags=10, embeddings=False, hashes=True)
CASES = {
    "small": dict(pictures=2000, many=1400, runs=16, **B),
    "medium": dict(pictures=20_000, many=4000, runs=12, **B),
    "large": dict(pictures=100_000, many=4000, runs=10, **B),
}
WRITES = True
LITTLE = ("join100", "leave99", "leave100", "stack_join100", "stack_leave99", "stack_leave100", "mate_join", "mate_leave", "heap20_join", "heap100_join")
MANY = [f"many{k}_{way}" for k in (1, 4, 10) for way in ("join", "leave")]
METRICS = {
    **{f"{n}_{part}": G(.1) for n in LITTLE for part in ("ms", "hold", "wait")},
    **{f"{n}_{part}": G(5) if part == "ms" else C(1.5, 5) for n in MANY for part in ("ms", "hold", "wait")},
    "peak_mib": G(5, "MiB"),
}
SET, OURS = 100, 1_000_000  # state() looks at sets from 100 on; the stacks of this bench have ids from OURS on


def seed(db, rng, case):
    extras(db, rng, case["pictures"])
    db.execute("UPDATE picture SET score=4 WHERE score=5")  # only what this bench rates matches the rule
    db.execute("INSERT INTO pictureset(id, name, locked, smart) VALUES(?, 'Smart', 0, ?)", (SET, json.dumps({"filter": "min_score=5", "removed": []})))


def run(ctx):
    from sqlalchemy import text
    from pixlstash.database import DBPriority
    from pixlstash.utils.service import smart_set_refresher as refresher
    apply, out, check = refresher.apply_members_in_session, {}, {}
    took, holds, waits, peaks = {}, [], [], []
    with server(ctx) as (srv, _):
        srv.smart_set_refresher.close()  # nothing here sends an event; the refreshes below are the only ones
        db = srv.vault.db
        probe = [False]

        def timed(session, *args):
            """One write of members. With a probe, another save is sent as it starts: the worst moment for that save."""
            start = time.perf_counter()
            if probe[0]: db.submit_task(lambda _s: None, priority=DBPriority.IMMEDIATE).add_done_callback(lambda _f: waits.append((time.perf_counter() - start) * 1e3))
            try: return apply(session, *args)
            finally: holds.append((time.perf_counter() - start) * 1e3)

        refresher.apply_members_in_session = timed

        def sql(*stmts):
            """Not measured: the owner's change, and the checkpoint after it, so that no refresh pays for the pages of a setup."""
            def write(s):
                for q, given in stmts: s.connection().exec_driver_sql(q, given)
                s.commit()
                busy, log, done = s.execute(text("PRAGMA wal_checkpoint")).one(); s.commit()
                assert not busy and log == done, (busy, log, done)
            db.run_task(write, priority=DBPriority.IMMEDIATE)

        def rate(ids, score): sql(("UPDATE picture SET score=? WHERE id IN (SELECT value FROM json_each(?))", (score, json.dumps(ids))))

        def refresh(name, n):
            """One refresh in which *n* pictures join or leave. Two of three are timed; in the third another save waits."""
            times = took.setdefault(name, dict(ms=[], hold=[], wait=[], writes=[]))
            probe[0] = len(times["wait"]) * 2 < len(times["ms"]); holds.clear(); waits.clear()
            open("/proc/self/clear_refs", "w").write("5")
            ms, ids = ctx.once(lambda: refresher.refresh_smart_sets(srv, [SET]))
            peaks.append(rss("VmHWM") - start)
            assert len(ids) == n, (name, len(ids), n)
            if probe[0]:
                db.run_task(lambda _s: None, priority=DBPriority.IMMEDIATE)  # the last save is through
                times["wait"].append(max(waits)); probe[0] = False
            else: times["ms"].append(ms); times["hold"].append(max(holds)); times["writes"].append(len(holds))
            if name not in check: check[name] = [digest(sorted(ids)), outside(ctx)]

        def stack(groups, live=None):
            """Each of *groups* becomes a stack; only the first *live* of its pictures stay out of the Scrapheap."""
            day = "2024-01-01 08:00:00.000000"
            sql(("INSERT INTO picturestack(id, created_at, updated_at) VALUES(?, ?, ?)", [(OURS + i, day, day) for i in range(len(groups))]),
                ("UPDATE picture SET stack_id=?, stack_position=?, deleted=?, deleted_at=? WHERE id=?",
                 [(OURS + i, k, gone, day if gone else None, p) for i, g in enumerate(groups) for k, p in enumerate(g) for gone in [live is not None and k >= live]]))

        def unstack():
            sql(("UPDATE picture SET stack_id=NULL, stack_position=NULL, deleted=0, deleted_at=NULL WHERE stack_id>=?", (OURS,)), ("DELETE FROM picturestack WHERE id>=?", (OURS,)))

        def cycle(join, leave, leave_all, groups, times):
            """The first picture of every group is rated: the group joins. All but the last group leave, then all of them."""
            tops, size = [g[0] for g in groups], len(groups[0])
            for _ in range(times):
                rate(tops, 5); refresh(join, len(tops) * size)
                rate(tops[:-1], None); refresh(leave, (len(tops) - 1) * size)
                if leave_all: rate(tops[:-1], 5); refresher.refresh_smart_sets(srv, [SET])
                rate(tops, None)
                if leave_all: refresh(leave_all, len(tops) * size)
                else: refresher.refresh_smart_sets(srv, [SET])

        free = db.run_immediate_read_task(lambda s: [r[0] for r in s.execute(text("SELECT id FROM picture WHERE stack_id IS NULL AND NOT deleted ORDER BY id"))])
        spread = lambda n: [free[i * len(free) // n] for i in range(n)]
        beside = lambda n, size: [free[i * len(free) // n:][:size] for i in range(n)]  # n groups of neighbours, all over the library
        apart = lambda n, size: [spread(n * size)[i::n] for i in range(n)]  # the pictures of a group lie far from each other
        many, start = ctx.case["many"], rss("VmRSS")

        cycle("join100", "leave99", "leave100", [[p] for p in spread(100)], 31)
        fours = beside(25, 4); stack(fours)
        cycle("stack_join100", "stack_leave99", "stack_leave100", fours, 31)
        # The smallest change: a picture that is in no stack goes into the stack of a member, and out again.
        rate([g[0] for g in fours], 5); refresher.refresh_smart_sets(srv, [SET])
        mate = fours[12][3] + 1; mate = next(p for p in free if p >= mate)
        for _ in range(31):
            sql(("UPDATE picture SET stack_id=?, stack_position=4 WHERE id=?", (OURS + 12, mate))); refresh("mate_join", 1)
            sql(("UPDATE picture SET stack_id=NULL, stack_position=NULL WHERE id=?", (mate,))); refresh("mate_leave", 1)
        rate([g[0] for g in fours], None); refresher.refresh_smart_sets(srv, [SET]); unstack()
        # Stacks of which only the cover is left. 20 stacks of 100 are more than the small library has: there they are of 88.
        for name, size in (("heap20_join", 20), ("heap100_join", min(100, len(free) // 20))):
            groups = beside(20, size); stack(groups, live=1); tops = [g[0] for g in groups]
            for _ in range(31): rate(tops, 5); refresh(name, 20); rate(tops, None); refresher.refresh_smart_sets(srv, [SET])
            unstack()
        for size, groups in ((1, [[p] for p in spread(many)]), (4, beside(many // 4, 4)), (10, apart(many // 10, 10))):
            if size > 1: stack(groups)
            cycle(f"many{size}_join", f"many{size}_leave", None, groups, 9)
            if size > 1: unstack()
    for name, times in took.items(): out.update({f"{name}_{part}": median(times[part]) for part in ("ms", "hold", "wait")})
    out["peak_mib"] = max(peaks)
    ctx.notes.update(times={n: {k: [round(x, 3) for x in v] for k, v in t.items()} for n, t in took.items()}, peaks=[round(x, 1) for x in peaks])
    return {**out, "_check": check}
