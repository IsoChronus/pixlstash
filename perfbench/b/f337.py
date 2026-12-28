"""Adding many pictures to a set, and replacing what is in it."""
from _c import MS, WAIT, after, bulk, counted, settled, stacks

BASE = "f245"
CLAIM = "The set checks the whole selection in one step: adding eight pictures made eight single reads, replacing seven made seven, both make none now. Other changes no longer wait for a large selection."
WRITES = True
G, N = dict(role="guard", unit="ms", floor=30), dict(role="claim", unit="statements", need=2, floor=20)
METRICS = {"add": MS, "add_wait": WAIT, "replace": MS, "replace_wait": WAIT, "add_50_statements": N, "replace_50_statements": N,
           "add_again": {**G, "floor": 50}, "add_one": {**G, "floor": 5}, "add_mib": dict(role="guard", unit="MiB", floor=20)}
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, pick=50, runs=6),
    "large": dict(pictures=100000, tags=5, faces=0, pick=5000, runs=8),
}


def seed(db, rng, c):
    settled(db)
    n = c["pick"]
    db.execute("INSERT INTO pictureset(id, name, locked) VALUES(90, 'New', 0), (91, 'Other', 0), (92, 'Third', 0)")
    stacks(db, 1, 5)
    # In the Scrapheap, inside each selection.
    db.execute("UPDATE picture SET deleted=1, deleted_at='2024-02-01 08:00:00.000000' WHERE id IN (30, 31, ?, ?)", (n + 130, n + 131))


def run(ctx):
    n = ctx.case["pick"]; top = ctx.case["pictures"]; out = {}
    with ctx.server() as (srv, c):
        members = "/picture_sets/{}/members"
        # Twice the same picture, one that does not exist, a part of a stack, two from the Scrapheap.
        ids = [40, *range(3, n + 3), 40, top + 999]
        out["add"], out["add_wait"], out["add_mib"], a = bulk(ctx, srv, c, "POST", members.format(90), {"picture_ids": ids})
        out["add_again"], _, _, b = bulk(ctx, srv, c, "POST", members.format(90), {"picture_ids": ids})
        other = [*range(n + 101, 2 * n + 101), top + 998]
        out["replace"], out["replace_wait"], _, d = bulk(ctx, srv, c, "PUT", members.format(90), {"picture_ids": other})
        k = [top - 100]
        def one(): k[0] += 1; assert c.post(ctx.api + members.format(91), json={"picture_ids": [k[0]]}).json()["added"] == 1
        out["add_one"] = ctx.time(one, n=9)
        out["add_50_statements"], _, e = counted(ctx, c, "POST", members.format(92), {"picture_ids": list(range(top - 80, top - 30))})
        out["replace_50_statements"], _, f = counted(ctx, c, "PUT", members.format(92), {"picture_ids": list(range(top - 50, top))})
        out["_check"] = [a, b, d, e, f, after(ctx)]
    return out
