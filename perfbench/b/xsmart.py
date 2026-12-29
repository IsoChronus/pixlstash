"""Smart sets: a refresh reads two columns of the members and loads only the rows that leave."""
import contextlib
import json
import subprocess
import sys
import time
from _b import digest, extras, server, where_time_goes
CLAIM = "a refresh that changes nothing in a smart set of 30,000 pictures no longer holds up other saves"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, hashes=True, runs=16),
    "medium": dict(pictures=20_000, tags=10, embeddings=False, hashes=True, runs=12),
    "large": dict(pictures=100_000, tags=10, embeddings=False, hashes=True, where=True, runs=10),
}
WRITES = True


def rss(key): return next(int(l.split()[1]) / 1024 for l in open("/proc/self/status") if l.startswith(key))
def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "idle_wait": C(2, 100), "idle_ms": C(1.2, 100), "few_wait": C(1.5, 100), "few_ms": G(100), "hand_add_ms": C(1.2, 50),
    "fill_ms": G(300), "fill_wait": G(300), "leave_all_ms": G(300), "leave_all_wait": G(300),
    "small_set_ms": G(20), "small_set_wait": G(20), "project_ms": G(20), "project_wait": G(20), "idle_peak": G(20, "MiB"),
    "all_peak": G(20, "MiB"), "idle_top": G(5, "MiB"), "idle_rest": G(5, "MiB"),
}
# Rated pictures are 30 % of the generated library, five-star PNG pictures about 1 %.
BIG, FEW, PROJECT = 100, 101, 102
RULES = {BIG: "min_score=1", FEW: "min_score=5&format=PNG", PROJECT: "min_score=1"}


def seed(db, rng, case):
    """Three empty smart sets. The owner took ten rated pictures out of the big one, and put ten unrated ones in."""
    extras(db, rng, case["pictures"])
    one = lambda where: [r[0] for r in db.execute(f"SELECT id FROM picture WHERE {where} AND stack_id IS NULL AND NOT deleted ORDER BY id LIMIT 10")]
    for i, q in RULES.items():
        db.execute("INSERT INTO pictureset(id, name, locked, smart) VALUES(?, ?, 0, ?)", (i, f"Smart {i}", json.dumps({"filter": q, "removed": one("score IS NOT NULL") if i == BIG else []})))
    db.executemany("INSERT INTO picturesetmember(set_id, picture_id, smart_auto) VALUES(?, ?, 0)", [(BIG, p) for p in one("score IS NULL")])
    db.execute("INSERT INTO picturesetprojectmember(set_id, project_id) VALUES(?, 1)", (PROJECT,))
    db.execute("UPDATE pictureset SET project_id=1 WHERE id=?", (PROJECT,))


def state(session):
    """Every smart member with its mark, the removed lists, the projects and the stored hashes."""
    from sqlalchemy import text
    q = lambda s: [tuple(x) for x in session.execute(text(s)).all()]
    rows = q("SELECT set_id, picture_id, smart_auto FROM picturesetmember WHERE set_id >= 100 ORDER BY 1, 2")
    return {"members": [len(rows), digest(rows)], "sets": digest(q("SELECT id, smart FROM pictureset WHERE id >= 100 ORDER BY 1")),
            "projects": digest(q("SELECT picture_id, project_id FROM pictureprojectmember ORDER BY 1, 2")), "hashes": digest(q("SELECT id, metadata_hash FROM picture ORDER BY 1"))}


def outside(ctx):
    """state(), read by another process. It loads every member and every picture's hash, far more than a refresh does. In the
    measured process that read was the highest point of most steps, and what it left behind was part of the next one."""
    r = subprocess.run([sys.executable, __file__, ctx.vault_file()], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def run(ctx):
    from sqlalchemy import event, text
    from pixlstash.database import DBPriority
    from pixlstash.db_models.picture_set import PictureSetMember
    from pixlstash.utils.service import smart_set_refresher as refresher
    refresh_smart_sets, apply = refresher.refresh_smart_sets, refresher.apply_members_in_session
    out, check, loads = {}, {}, ctx.notes.setdefault("loads", {})
    # CPU ms of each write of members, on the writer: it says how long the writer is held when the machine is quiet.
    cpu, held = ctx.notes.setdefault("writer_cpu_ms", {}), []

    def timed(session, *args):
        start = time.thread_time()
        try: return apply(session, *args)
        finally: held.append(round((time.thread_time() - start) * 1e3))

    refresher.apply_members_in_session = timed

    @contextlib.contextmanager
    def counted(name):
        """How many members are loaded as objects. Never around a timed call: the listener costs time for each row."""
        n = [0]; hear = lambda *_: n.__setitem__(0, n[0] + 1)
        event.listen(PictureSetMember, "load", hear)
        try: yield
        finally: event.remove(PictureSetMember, "load", hear); loads[name] = n[0]

    with server(ctx) as (srv, c):
        db = srv.vault.db

        def sql(*stmts): db.run_task(lambda s: ([s.execute(text(x)) for x in stmts], s.commit())[1], priority=DBPriority.IMMEDIATE)

        def refresh(name, set_id, times=1):
            """The call the refresher makes after an event, while another save asks for the writer every 20 ms."""
            took, waits = [], []
            held.clear()
            for _ in range(times):
                with ctx.writer_probe(srv) as w: ms, ids = ctx.once(lambda: refresh_smart_sets(srv, [set_id]))
                took.append(ms); waits.append(w.longest)
            cpu[name] = list(held); out[name + "_ms"], out[name + "_wait"] = sorted(took)[times // 2], sorted(waits)[times // 2]
            check[name] = [len(ids), digest(ids), outside(ctx)]

        # all_peak: the most memory from before the fill to the end of the idle refreshes. idle_peak alone sees only what
        # one refresh adds, and that depends on which of the pooled connections has read the library before.
        with ctx.peak() as whole: before = rss("VmRSS"); refresh("fill", BIG)
        # idle_top: the highest level of that same refresh, above the level before the fill. The growth of a step starts from
        # what the step before it left behind, so a version that leaves less can grow more and still stay lower.
        rest = ctx.notes["mib_after_fill"] = rss("VmRSS") - before
        with ctx.peak() as p: refresh_smart_sets(srv, [BIG])
        out["idle_peak"], out["idle_top"] = p.mib, rss("VmHWM") - before
        ctx.notes["mib_after_idle"] = [rest]
        for _ in range(4): refresh_smart_sets(srv, [BIG]); ctx.notes["mib_after_idle"].append(rss("VmRSS") - before)
        out["idle_rest"] = ctx.notes["mib_after_idle"][-1]
        refresh("idle", BIG, 3)
        out["all_peak"] = max(whole.mib, rss("VmHWM") - before)
        with counted("idle"): refresh_smart_sets(srv, [BIG])
        # 40 rated pictures lose their rating, 40 others get one.
        pick = "id IN (SELECT id FROM picture WHERE score IS {} NULL AND stack_id IS NULL AND NOT deleted ORDER BY id DESC LIMIT 40)"
        sql("CREATE TEMP TABLE turn AS SELECT id, score FROM picture WHERE " + pick.format("NOT") + " OR " + pick.format(""),
            "UPDATE picture SET score = (SELECT CASE WHEN turn.score IS NULL THEN 3 END FROM turn WHERE turn.id = picture.id) WHERE id IN (SELECT id FROM turn)", "DROP TABLE turn")
        refresh("few", BIG)
        refresh_smart_sets(srv, [FEW]); refresh("small_set", FEW, 3)
        refresh_smart_sets(srv, [PROJECT]); refresh("project", PROJECT, 3)
        if ctx.case.get("where"): where(ctx, lambda: refresh_smart_sets(srv, [BIG]))
        # A hand add of a picture that the rule already holds: it becomes the owner's.
        mine = db.run_immediate_read_task(lambda s: [r[0] for r in s.execute(text(f"SELECT m.picture_id FROM picturesetmember m JOIN picture p ON p.id=m.picture_id WHERE m.set_id={BIG} AND m.smart_auto AND p.stack_id IS NULL ORDER BY 1 LIMIT 5"))])
        def add(p): r = c.post(f"{ctx.api}/picture_sets/{BIG}/members", json={"picture_ids": [p]}); assert r.status_code == 200, r.text
        with counted("hand_add"): add(mine[0])
        times = [ctx.once(lambda: add(p))[0] for p in mine[1:4]]; add(mine[4])
        out["hand_add_ms"] = sorted(times)[1]; check["hand_add"] = outside(ctx)
        srv.smart_set_refresher.close()  # the hand add's own refresh would run beside the next one
        sql("UPDATE picture SET score = NULL"); refresh("leave_all", BIG)
    return {**out, "_check": check}


def where(ctx, fn):
    with where_time_goes(ctx.notes.setdefault("where", {})): fn()


if __name__ == "__main__":
    import sqlite3
    with contextlib.closing(sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)) as db:
        db.execute("BEGIN")

        class Rows:
            def execute(self, q): self.rows = db.execute(str(q)).fetchall(); return self
            def all(self): return self.rows
        print(json.dumps(state(Rows())))
