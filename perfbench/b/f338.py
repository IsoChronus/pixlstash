"""Renaming a person who is in many pictures, and changing the description."""
from _c import MS, WAIT, after, bulk, counted, people, settled

BASE = "f245"
CLAIM = "A rename reads the person's pictures in one step: six single reads before, none now, one query for all. Other changes no longer wait. Matters most for a person in many pictures."
WRITES = True
METRICS = {"rename": MS, "rename_wait": WAIT, "description": MS, "rename_50_statements": dict(role="claim", unit="statements", need=2, floor=20),
           "rename_1": dict(role="guard", unit="ms", floor=5), "rename_mib": dict(role="guard", unit="MiB", floor=20)}
CASES = {
    "small": dict(pictures=2000, tags=5, pick=50, runs=6),
    "large": dict(pictures=100000, tags=5, pick=5000, runs=8),
    "two_faces": dict(pictures=20000, tags=5, faces=2, pick=5000, runs=6),  # each picture has two faces of the person
}


def seed(db, rng, c):
    settled(db); people(db, 4)
    n = c["pick"]
    db.execute("UPDATE face SET character_id=1 WHERE picture_id <= ?", (n,))
    db.execute("UPDATE face SET character_id=2 WHERE picture_id BETWEEN ? AND ?", (n + 1, n + 50))
    db.execute("UPDATE face SET character_id=3 WHERE picture_id = ?", (n + 60,))
    db.execute("UPDATE pictureset SET locked=1 WHERE id=1")  # 1 of 120 pictures is in it: keeps its description


def run(ctx):
    n = ctx.case["pick"]; out = {}
    with ctx.server() as (srv, c):
        out["rename"], out["rename_wait"], out["rename_mib"], a = bulk(ctx, srv, c, "PATCH", "/characters/1", {"name": "New name"})
        first = after(ctx, "SELECT id, name, description FROM character ORDER BY id")
        out["description"], _, _, b = bulk(ctx, srv, c, "PATCH", "/characters/1", {"description": "a person"})
        out["rename_50_statements"], _, d = counted(ctx, c, "PATCH", "/characters/2", {"name": "Another"})
        k = [0]
        def one(): k[0] += 1; assert c.patch(ctx.api + "/characters/3", json={"name": f"Name {k[0]}"}).status_code == 200
        out["rename_1"] = ctx.time(one, n=9)
        out["_check"] = [a, first, b, d, after(ctx, "SELECT id, name, description FROM character ORDER BY id")]
    return out
