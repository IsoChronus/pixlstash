"""Likeness groups in the grid: only the two picture numbers of a pair are read, and the stored smart score is used."""
from _b import cohesion, digest, extras, put, server
CLAIM = "reading 500,000 pairs took about 11 s and 750 MB, now under 1 s"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=8),                 # one picture in ten is in a group of four: 15,000 pairs
    "claimed": dict(pictures=100_000, tags=5, faces=0, runs=5, dense=True),   # every picture is in a group of eleven: 500,000 pairs
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=100), dict(role="guard", unit="ms", floor=50)
METRICS = {"groups": C, "groups_peak": dict(role="claim", unit="mib", need=1.2, floor=30), "groups_500k": dict(role="claim", unit="ms", need=5, floor=1000), "groups_500k_peak": dict(role="claim", unit="mib", need=2, floor=100),
           "groups_in_set": G, "groups_scrapheap": G, "groups_visitor": G}


def seed(db, rng, case):
    n = case["pictures"]; extras(db, rng, n, faces=False)
    size, starts = (11, range(1, n - 11, 11)) if case.get("dense") else (4, range(1, n - 4, 40))
    # one group in ten is wholly in set 1, and one in ten wholly in the Scrapheap
    put(db, "picturesetmember", ("set_id", "picture_id"), [(1, p) for s in starts[1::10] for p in range(s, s + size) if p % 60])
    db.executemany("UPDATE picture SET deleted=1, deleted_at='2024-01-01 08:00:00.000000' WHERE id=?", [(p,) for s in starts[2::10] for p in range(s, s + size)]); cohesion(db)
    db.executemany("INSERT INTO picturelikeness(picture_id_a, picture_id_b, likeness, metric) VALUES(?, ?, ?, 'clip')",
                   ((s + a, s + b, round(.9 + .1 * ((s + a * 7 + b) % 97) / 97, 4)) for s in starts for a in range(size) for b in range(a + 1, size)))


def run(ctx):
    with server(ctx) as (srv, c):
        big = "_500k" if ctx.case.get("dense") else ""; out, check, size = {}, {}, {}
        def get(path, client=None):
            r = (client or c).get(ctx.api + path); assert r.status_code == 200, r.text[:300]; return r.json()
        def shape(rows):  # who is with whom; the order and the score differ by design (stored score instead of a new one)
            g = {}
            for x in rows: g.setdefault(x["stack_index"], []).append(x["id"])
            return sorted(sorted(v) for v in g.values())
        def one(name, path, client=None, n=3):
            v = get(path, client); check[name] = digest(shape(v)); size[name] = [len(v), len({x["stack_index"] for x in v})]; out[name] = ctx.time(lambda: get(path, client), n=n, warm=0); return v
        base = "/pictures/likeness-groups?threshold=0.85"
        get("/pictures/likeness-groups?threshold=0.9999")
        with ctx.peak() as p: get(base)  # the peak comes from the first big read: memory that an earlier one left free would hide a later one
        out[f"groups{big}_peak"] = p.mib; v = one("groups" + big, base, n=2)
        ctx.notes["empty_smart_score"] = sum(x.get("smartScore") is None for x in v); ctx.notes["leaders"] = digest([x["id"] for k, x in enumerate(v) if not k or v[k - 1]["stack_index"] != x["stack_index"]])
        one("groups_in_set", base + "&set_id=1"); one("groups_scrapheap", base + "&only_deleted=true"); one("groups_visitor", base, ctx.visitor(srv, c))
        ctx.notes["sizes"] = size
        return {**out, "_check": check}
