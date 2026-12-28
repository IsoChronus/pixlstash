"""The planner asks this several times a second while any background task runs, and every 10 s when idle."""
from _c import cold, read, settled, tasks_tab

CLAIM = "The likeness check stops at the first entry it finds in the queue, the ready pictures and the pairs, instead of counting three whole lists. The decision is the same. (No figures.)"
C, G = dict(role="claim", unit="ms", need=1.2, floor=2), dict(role="guard", unit="ms", floor=2)
METRICS = {"check": C, "whole_turn": C, "whole_turn_cold": {**C, "floor": 20}, "tasks_tab": {**G, "floor": 20}}
CASES = {
    "small": dict(pictures=2000, tags=0, pairs=10, runs=6),
    "large": dict(pictures=100000, tags=0, pairs=10, runs=10),
    # Import still busy: only the two last pictures have an embedding, so the new check walks to the end of the table.
    "last": dict(pictures=100000, tags=0, faces=0, only_last=1, runs=6),
}


def seed(db, rng, c):
    settled(db)
    if c.get("only_last"):
        n = c["pictures"]
        db.execute("UPDATE picture SET image_embedding=NULL WHERE id <= ?", (n - 2,))
        db.execute("INSERT INTO picturelikeness(picture_id_a, picture_id_b, likeness, metric) VALUES(?,?,.9,'clip')", (n - 1, n))


def run(ctx):
    from pixlstash.tasks.missing_likeness_finder import MissingLikenessFinder as F
    from pixlstash.tasks.likeness_task import LikenessTask
    from sqlalchemy import text
    out = {}
    with ctx.server() as (srv, _):
        f = F(srv.vault.db)
        state = [bool(x) for x in read(srv, F._likeness_state)]
        found = []
        def turn(): found.append(f.find_task())
        out["check"] = ctx.time(lambda: read(srv, F._likeness_state), n=9)
        out["whole_turn"] = ctx.time(turn, n=9)
        out["whole_turn_cold"] = cold(ctx, srv, turn)
        out["tasks_tab"] = ctx.time(lambda: tasks_tab(srv), n=3)
        assert not any(found)
        # The decision when a picture is queued, and when there are no pairs at all: a task each time, then none.
        if ctx.case["pictures"] <= 2000:
            import sqlite3
            def sql(s):
                d = sqlite3.connect(ctx.vault_file(), timeout=30); d.execute(s); d.commit(); d.close()
            seq = []
            try:
                sql("INSERT INTO picturelikenessqueue(picture_id, queued_at) VALUES(5, 0)"); seq.append(bool(f.find_task()))
                sql("DELETE FROM picturelikenessqueue"); seq.append(bool(f.find_task()))
            finally: sql("DELETE FROM picturelikenessqueue")
            state += seq
        out["_check"] = [state, read(srv, LikenessTask.count_queue), read(srv, LikenessTask.count_total_candidates), tasks_tab(srv)]
    return out
