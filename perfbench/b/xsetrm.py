"""Taking a selection of pictures out of a set: one request per picture on the develop side, one request for all on the other."""
import json, os, threading, time, uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from _areaD import digest, events, rows
from _b import cohesion, extras, put, server
CLAIM = "taking 10, 100 or 500 pictures out of a set answers much sooner and keeps the library's one writer busy for less time"
# members: how many pictures each measured set holds, or as many as the library has outside stacks and the Scrapheap.
# big: the size of the large selection of part 3. Only the two cases with embeddings have it, as a real library has them: a change that reads
# whole pictures holds their vectors too. deep: that many closed stacks of twenty, for the action where few pictures sent take many out. The first three cases are as they were in the first runs, so that their figures stay comparable.
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, members=2000, runs=12),
    "middle": dict(pictures=20_000, tags=10, embeddings=False, members=5000, runs=10),
    "large": dict(pictures=100_000, tags=10, embeddings=False, members=20_000, runs=10),
    "emb_small": dict(pictures=2000, tags=10, embeddings=True, members=2000, runs=12, big=1500),
    "emb_middle": dict(pictures=20_000, tags=10, embeddings=True, members=5000, runs=10, big=2000, deep=100),
}
WRITES = True
# The grid and the "Add to" menu of develop send one request per picture, all at once, and a browser runs six of them at a time.
# The Studio of develop sends them one after the other. Develop's app sends no undo id, so each request is its own undo step.
# In the first version of the change the grid sent an undo id with every removal. Now it sends one only if requests for open stacks follow, and
# the Studio sends none. The first metrics keep the id, which is the harder way for the change; the *now metrics send what the app sends today.
AT_ONCE = 6
SINGLES = 30
SETS = dict(few=101, all=102, other=103, stacked=104, studio=105, writer=106)
BIG = dict(big=107, bigother=108, bigstudio=109)
DEEP, DEEP_SIZE = dict(deep=110, deepother=111), 20


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


# All ms_* and other_* are requests over HTTP to a server in its own process.
# ms_one: the route for one picture, the same request in both arms. ms_oneapp: one picture as the app sends it.
# stack_ms: up to 50 stacks of four, chosen by all their pictures as the grid does; develop answers "already gone" for three of four.
# other_*: a small save of another client, sent every 20 ms while 100 or 500 pictures leave the set: the longest one.
# studio_other_100: the same while develop sends its requests one after the other. alone_save: that save with nothing beside it.
# held_*: how long the writer thread works for the action, all its tasks together.
# ms_onenow, undo_onenow: one picture and its undo without an undo id in either arm. *_big: the large selection, on a server that has done nothing
# large before, so that memory an earlier action left free does not hide the rise (peak_big).
# ops_500, events_500: the server takes a list out in parts of 100 and each part is one undo record and one message, so 5 for 500 pictures.
# *_deep: the covers of 100 closed stacks of twenty, one after the other on the develop side, so 2,000 pictures leave the set.
# undo_500: one undo of the whole selection. Only for this action the develop side sends one undo id with its requests, so that one undo covers it.
METRICS = {
    "ms_10": C(2, 30), "ms_100": C(5, 300), "ms_500": C(5, 1500), "smart_100": C(5, 300), "stack_ms": C(5, 300), "studio_100": C(5, 300),
    "held_100": C(5, 300), "held_500": C(5, 1500), "ops_500": C(100, 400, "rows"), "events_500": C(100, 400, "events"),
    "ms_one": G(5), "ms_oneapp": G(5), "held_one": G(2), "sql_one": G(.5, "stmts"), "peak_500": G(20, "MiB"), "peak_one": G(20, "MiB"),
    "other_100": G(50), "other_500": G(50), "studio_other_100": G(50), "alone_save": G(5), "undo_500": G(50), "undo_one": G(5),
    "ms_onenow": G(5), "undo_onenow": G(5),
    "ms_big": C(5, 1500), "peak_big": G(5, "MiB"), "other_big": G(50), "studio_other_big": G(50),
    "ms_deep": C(5, 300), "other_deep": G(50),
}


def free(case): return [i for i in range(1, case["pictures"] + 1) if (i - 5) % 40 > 3 and i % 50]


def deep(case): return free(case)[case["members"]:][:case["deep"] * DEEP_SIZE]


def seed(db, rng, case):
    extras(db, rng, case["pictures"])
    ids = free(case)[:case["members"]]
    assert not db.execute(f"SELECT count(*) FROM picture WHERE id IN ({','.join(map(str, ids[:900]))}) AND (deleted OR stack_id IS NOT NULL)").fetchone()[0]
    put(db, "pictureset", ("id", "name", "locked"), [(i, name, 0) for name, i in SETS.items()])
    stacked = [r[0] for r in db.execute("SELECT id FROM picture WHERE stack_id <= 50 ORDER BY id")]
    if case.get("big"):
        put(db, "pictureset", ("id", "name", "locked"), [(i, name, 0) for name, i in BIG.items()]); assert len(ids) >= case["big"], len(ids)
        for i in BIG.values(): put(db, "picturesetmember", ("set_id", "picture_id"), [(i, p) for p in ids])
    if case.get("deep"):
        day, those = "2024-01-01 08:00:00.000000", deep(case); assert len(those) == case["deep"] * DEEP_SIZE
        put(db, "picturestack", ("id", "created_at", "updated_at"), [(100_001 + i, day, day) for i in range(case["deep"])])
        db.executemany("UPDATE picture SET stack_id=?, stack_position=? WHERE id=?", [(100_001 + k // DEEP_SIZE, k % DEEP_SIZE, p) for k, p in enumerate(those)]); cohesion(db)
        put(db, "pictureset", ("id", "name", "locked"), [(i, name, 0) for name, i in DEEP.items()])
        for i in DEEP.values(): put(db, "picturesetmember", ("set_id", "picture_id"), [(i, p) for p in those])
    for name, i in SETS.items(): put(db, "picturesetmember", ("set_id", "picture_id"), [(i, p) for p in (stacked if name == "stacked" else ids)])


class Remove:
    """The two ways to take pictures out of a set, chosen by the routes the arm has."""

    def __init__(self, ctx, bulk): self.api, self.bulk, self.answers = ctx.api, bulk, Counter()

    def single(self, c, set_id, p, batch=None):
        r = c.request("DELETE", f"{self.api}/picture_sets/{set_id}/members/{p}", headers={"X-Operation-Batch-Id": batch} if batch else {})
        assert r.status_code in (200, 404), (r.status_code, r.text[:300]); return r.status_code

    def app(self, c, set_id, ids, at_once=AT_ONCE, pool=None, one_undo=False):
        """What the app sends for the selection *ids*."""
        batch = f"cli-{uuid.uuid4()}" if one_undo or self.bulk and at_once > 1 else None
        if self.bulk:
            r = c.request("DELETE", f"{self.api}/picture_sets/{set_id}/members", json={"picture_ids": ids}, headers={"X-Operation-Batch-Id": batch} if batch else {})
            assert r.status_code == 200, r.text[:300]
        elif at_once == 1 or len(ids) == 1:
            for p in ids: self.single(c, set_id, p, batch)
        else: list(pool.map(lambda p: self.single(c, set_id, p, batch), ids))


def has_bulk(ctx, app):
    """Whether this arm has the route for a list. It has to be so on every side but develop's, or the bench would compare develop's way with itself."""
    from pixlstash.route_inventory import api_endpoint_set
    found = any(m == "DELETE" and p.endswith("/picture_sets/{id}/members") for m, p in api_endpoint_set(app)); arm = os.path.basename(os.path.normpath(ctx.code))
    assert found == (arm != "develop"), f"arm {arm}: route for a list of pictures found: {found}"; return found


def middle(x): x = sorted(x); return x[len(x) // 2]


def run(ctx):
    out, check, ids = {}, {}, free(ctx.case)[:ctx.case["members"]]; SETS.update(BIG, **DEEP)
    state = lambda *names: digest(rows(ctx, f"SELECT * FROM picturesetmember WHERE set_id IN ({','.join(str(SETS[n]) for n in names)}) ORDER BY set_id, picture_id"))
    # Part 1, inside this process: what the writer does, and what is written down.
    with server(ctx) as (srv, owner):
        rm, take, me, busy = Remove(ctx, has_bulk(ctx, srv.api)), iter(ids), SETS["writer"], [0.0]
        log, seen = srv.vault.db._log_if_slow, events(srv)
        def timed(task, started): busy[0] += (time.monotonic() - started) * 1e3; log(task, started)
        srv.vault.db._log_if_slow = timed
        some = lambda n: [next(take) for _ in range(n)]
        n_ops = lambda: rows(ctx, "SELECT count(*) FROM operation")[0][0]

        def held(fn):
            srv.vault.db.run_task(lambda _s: None); before = busy[0]; fn(); srv.vault.db.run_task(lambda _s: None); return busy[0] - before
        for p in some(5): rm.single(owner, me, p)
        rm.app(owner, me, some(10), at_once=1)
        out["held_one"] = middle([held(lambda: rm.single(owner, me, p)) for p in some(SINGLES)])
        with ctx.sql() as q: rm.single(owner, me, some(1)[0])
        out["sql_one"] = q.n
        out["held_100"] = held(lambda: rm.app(owner, me, some(100), at_once=1))
        before, at, group = n_ops(), len(seen), some(500)
        out["held_500"] = held(lambda: rm.app(owner, me, group, at_once=1)); time.sleep(.2)
        out["ops_500"], out["events_500"] = n_ops() - before, sum(k == "CHANGED_PICTURES" for _, k, _ in seen[at:])
        ctx.notes["events_500"] = Counter(k for _, k, _ in seen[at:])
        check["writer"] = state("writer")
    # Part 2: the same over HTTP, on a server in its own process.
    with ctx.serve("--settled") as s, ThreadPoolExecutor(AT_ONCE) as pool:
        c, other = ctx.login(s), ctx.login(s)
        def ok(r): assert r.status_code == 200, (r.request.url, r.status_code, r.text[:400]); return r.json()

        def calm():
            """Wait until the server has ended the work it queued after the last saves."""
            last, still, end = s.cpu(), 0, time.monotonic() + 300
            while still < 3:
                assert time.monotonic() < end, "the server did not come to rest"
                time.sleep(.2); t = s.cpu(); still = still + 1 if t - last < .02 else 0; last = t

        def act(name, chosen, **how):
            calm(); return ctx.once(lambda: rm.app(c, SETS[name], chosen, pool=pool, **how))[0]

        def small_save(n=[0]):
            n[0] += 1; t = time.perf_counter(); ok(other.patch(f"{ctx.api}/pictures/5", json={"score": 1 + n[0] % 5})); return (time.perf_counter() - t) * 1e3

        def beside(name, chosen, **how):
            """The longest small save of the other client while the pictures leave the set. The note: set, pictures, ms of the action, then of the saves the count, the middle one, the longest and the sum."""
            waits, stop = [], threading.Event()
            def loop():
                while not stop.is_set(): waits.append(small_save()); time.sleep(.02)
            calm()
            with ctx.quiet():
                t = threading.Thread(target=loop, daemon=True); t.start(); time.sleep(.15); waits.clear()
                began = time.perf_counter()
                try: rm.app(c, SETS[name], chosen, pool=pool, **how); took = round((time.perf_counter() - began) * 1e3)
                finally: stop.set(); t.join()
            ctx.notes.setdefault("beside", []).append([name, len(chosen), took, len(waits), round(middle(waits), 1), round(max(waits), 1), round(sum(waits))]); return max(waits)

        few, every = iter(ids), iter(ids); some = lambda n, it=few: [next(it) for _ in range(n)]
        for _ in range(3): small_save()
        for p in some(5): rm.single(c, SETS["few"], p)
        for p in some(5): rm.app(c, SETS["few"], [p])
        rm.app(c, SETS["few"], some(10), pool=pool); calm()
        one, app = [], []
        for _ in range(SINGLES):
            a, b = some(2)
            one.append(ctx.once(lambda: rm.single(c, SETS["few"], a))[0]); app.append(ctx.once(lambda: rm.app(c, SETS["few"], [b]))[0])
        out["ms_one"], out["ms_oneapp"] = middle(one), middle(app)
        out["alone_save"] = middle([small_save() for _ in range(9)])
        out["undo_one"] = middle([(rm.app(c, SETS["few"], some(1)), ctx.once(lambda: ok(c.post(f"{ctx.api}/operations/undo", json={}))))[1][0] for _ in range(5)])
        out["ms_onenow"] = middle([ctx.once(lambda: rm.app(c, SETS["few"], [p], at_once=1))[0] for p in some(SINGLES)])
        out["undo_onenow"] = middle([(rm.app(c, SETS["few"], some(1), at_once=1), ctx.once(lambda: ok(c.post(f"{ctx.api}/operations/undo", json={}))))[1][0] for _ in range(9)])
        calm(); rest = s.mem(); s.reset_peak()
        for p in some(5): rm.app(c, SETS["few"], [p])
        out["peak_one"] = max(0.0, s.mem("VmHWM") - rest)
        out["ms_10"] = middle([act("few", some(10)) for _ in range(3)])
        out["ms_100"] = act("few", some(100))
        calm(); rest = s.mem(); s.reset_peak()
        out["ms_500"] = act("all", some(500, every)); out["peak_500"] = max(0.0, s.mem("VmHWM") - rest)
        out["other_100"] = beside("other", some(100, every))
        out["studio_100"] = act("studio", ids[:100], at_once=1)
        out["studio_other_100"] = beside("studio", ids[100:200], at_once=1)
        chosen = [p for p, in rows(ctx, f"SELECT picture_id FROM picturesetmember WHERE set_id={SETS['stacked']} ORDER BY picture_id")]
        out["stack_ms"] = act("stacked", chosen); check["stacked_left"] = rows(ctx, f"SELECT count(*) FROM picturesetmember WHERE set_id={SETS['stacked']}")
        smart = ok(c.post(f"{ctx.api}/picture_sets", json={"name": "Smart", "smart_filter": "min_score=1"})); smart = smart.get("picture_set", smart)["id"]
        SETS["smart"], mine = smart, set(ids)
        chosen = [p for p, in rows(ctx, f"SELECT picture_id FROM picturesetmember WHERE set_id={smart} ORDER BY picture_id") if p in mine][:100]; assert len(chosen) == 100, len(chosen)
        out["smart_100"] = act("smart", chosen)
        taken = json.loads(rows(ctx, f"SELECT smart FROM pictureset WHERE id={smart}")[0][0]); check["smart_taken_out"] = digest(sorted(taken["removed"])); assert len(taken["removed"]) == 100
        # Last, so that one undo is about it. The other client's saves are in the log too, so the selection is taken out once more alone.
        whole = ids[-500:]
        out["other_500"] = beside("studio", whole)
        before = state("other")
        rm.app(c, SETS["other"], whole, pool=pool, one_undo=True); calm(); check["other"] = state("other"); assert check["other"] != before
        out["undo_500"] = ctx.once(lambda: ok(c.post(f"{ctx.api}/operations/undo", json={})))[0]
        assert state("other") == before, "one undo did not put the selection back"
        check["sets"] = state("few", "all", "other", "stacked", "studio", "smart"); check["pictures"] = digest(rows(ctx, "SELECT id, deleted, stack_id, stack_position FROM picture ORDER BY id"))
        if rm.bulk:
            # Everything the set still holds in one request. The develop side would send thousands of requests here, so this is a note and no metric.
            calm(); rest = s.mem(); s.reset_peak(); beside("all", ids[500:]); ctx.notes["whole_set_peak_mib"] = round(s.mem("VmHWM") - rest, 1)
        for x in (c, other): x.close()
    # Part 3: a large selection, on a new server. The helpers above use the names s, pool, c and other, so they work with the new ones here.
    if big := ctx.case.get("big"):
        with ctx.serve("--settled") as s, ThreadPoolExecutor(AT_ONCE) as pool:
            c, other = ctx.login(s), ctx.login(s)
            for _ in range(3): small_save()
            for p in ids[big:big + 5]: rm.app(c, SETS["big"], [p])
            calm(); rest = s.mem(); s.reset_peak()
            out["ms_big"] = act("big", ids[:big]); out["peak_big"] = max(0.0, s.mem("VmHWM") - rest)
            out["other_big"] = beside("bigother", ids[:big])
            out["studio_other_big"] = beside("bigstudio", ids[:big], at_once=1)
            if ctx.case.get("deep"):
                covers = deep(ctx.case)[::DEEP_SIZE]
                out["ms_deep"], out["other_deep"] = act("deep", covers, at_once=1), beside("deepother", covers, at_once=1)
                check["deep"] = state(*DEEP); assert not rows(ctx, f"SELECT count(*) FROM picturesetmember WHERE set_id IN ({SETS['deep']}, {SETS['deepother']})")[0][0]
            check["big"] = state(*BIG); assert rows(ctx, f"SELECT count(*) FROM picturesetmember WHERE set_id={SETS['bigother']}")[0][0] == len(ids) - big
            for x in (c, other): x.close()
    ctx.notes.update(one=[round(x, 1) for x in one], app=[round(x, 1) for x in app], bulk=rm.bulk)
    return {**out, "_check": check}
