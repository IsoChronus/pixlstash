"""Giving pictures to a person before their faces were read."""
from _c import MS, WAIT, after, bulk, counted, people, settled, stacks

BASE = "f245"
CLAIM = "The marks of one selection are saved together: for five pictures one hash update instead of five. A large selection no longer holds up other changes."
WRITES = True
G = dict(role="guard", unit="ms", floor=30)
METRICS = {"unread": MS, "unread_wait": WAIT, "unread_50_saves": dict(role="claim", unit="saves", need=4, floor=3),
           "read": G, "read_wait": G, "unread_mib": dict(role="guard", unit="MiB", floor=20)}
CASES = {
    "small": dict(pictures=2000, tags=5, pick=50, runs=6),
    "large": dict(pictures=100000, tags=5, pick=5000, runs=8),
}


def seed(db, rng, c):
    settled(db); people(db, 3)
    n = c["pick"]
    db.execute("DELETE FROM face WHERE picture_id <= ?", (n + 200,))
    stacks(db, 1, 5)  # stacks inside the selection, and one across its edge
    db.execute("INSERT INTO face(picture_id, frame_index, face_index) VALUES(?, 0, -1)", (n + 150,))  # read, no face found


def run(ctx):
    n = ctx.case["pick"]; out = {}
    with ctx.server() as (srv, c):
        ids = list(range(3, n + 3))
        out["unread"], out["unread_wait"], out["unread_mib"], a = bulk(ctx, srv, c, "POST", "/characters/1/faces", {"picture_ids": ids})
        read = list(range(n + 201, 2 * n + 201))
        out["read"], out["read_wait"], _, b = bulk(ctx, srv, c, "POST", "/characters/2/faces", {"picture_ids": read})
        _, out["unread_50_saves"], d = counted(ctx, c, "POST", "/characters/3/faces", {"picture_ids": list(range(n + 101, n + 151))})
        out["_check"] = [a, b, d, after(ctx)]
    return out
