"""Giving a selection whose faces were read to a person, and taking it away again."""
from _c import MS, WAIT, after, bulk, counted, people, settled, stacks

BASE = "f336"
CLAIM = "The faces of the whole selection are read in one step: giving six pictures made 13 single reads, taking them away six, both none now. The chosen face is the same. Other changes no longer wait."
WRITES = True
G, N = dict(role="guard", unit="ms", floor=30), dict(role="claim", unit="statements", need=2, floor=20)
METRICS = {"give": MS, "give_wait": WAIT, "take": MS, "take_wait": WAIT, "give_more": MS, "give_50_statements": N, "take_50_statements": N,
           "give_mib": dict(role="guard", unit="MiB", floor=20), "take_mib": dict(role="guard", unit="MiB", floor=20), "faces_by_name": {**G, "floor": 10}}
CASES = {
    "small": dict(pictures=2000, tags=5, pick=50, runs=6),
    "large": dict(pictures=100000, tags=5, pick=5000, runs=8),
    # Group photos: every face of the selection is now in memory at the same time.
    "groups": dict(pictures=20000, tags=5, faces=10, pick=5000, runs=6),
}


def seed(db, rng, c):
    settled(db); people(db, 4)
    n = c["pick"]
    stacks(db, 1, 5)
    db.execute("DELETE FROM face WHERE picture_id IN (20, 21, 22)")  # not read yet
    db.execute("UPDATE face SET face_index=-1, features=NULL, bbox=NULL WHERE picture_id=23 AND face_index=0"); db.execute("DELETE FROM face WHERE picture_id=23 AND face_index > 0")
    db.execute("UPDATE face SET features=NULL WHERE picture_id=24")
    db.execute("DELETE FROM face WHERE picture_id BETWEEN 2 AND ? AND picture_id % 7 = 0 AND face_index > 0", (n,))  # pictures with a single face


def run(ctx):
    n = ctx.case["pick"]; out = {}
    with ctx.server() as (srv, c):
        ids = list(range(2, n + 2))
        out["give"], out["give_wait"], out["give_mib"], a = bulk(ctx, srv, c, "POST", "/characters/1/faces", {"picture_ids": ids})  # no reference faces yet
        first = after(ctx)
        out["give_more"], _, _, b = bulk(ctx, srv, c, "POST", "/characters/1/faces", {"picture_ids": list(range(n + 101, n + 101 + n // 5))})  # compared with the faces the person has
        out["take"], out["take_wait"], out["take_mib"], d = bulk(ctx, srv, c, "DELETE", "/characters/1/faces", {"picture_ids": ids})
        far = list(range(2 * n + 200, 2 * n + 250))
        out["give_50_statements"], _, e = counted(ctx, c, "POST", "/characters/2/faces", {"picture_ids": far})
        out["take_50_statements"], _, f = counted(ctx, c, "DELETE", "/characters/2/faces", {"picture_ids": far})
        out["faces_by_name"], _, _, g = bulk(ctx, srv, c, "POST", "/characters/3/faces", {"face_ids": e["face_ids"]})
        out["_check"] = [a, first, b, d, e, f, g, after(ctx)]
    return out
