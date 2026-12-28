"""Search by text: each picture is compared with the search text once instead of twice."""
import sqlite3
from _b import Reads, extras, server, stand_in
CLAIM = "a text search works out the similarity of each picture once instead of twice (no time given)"
CASES = {
    "small": dict(pictures=2000, tags=10, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=10, faces=0, runs=8),
}
C, G = dict(role="claim", unit="ms", need=1.1, floor=100), dict(role="guard", unit="ms", floor=100)
METRICS = {"search": C, "nonsense": C, "many_hits": G, "in_set": G, "with_filter": G, "visitor": G}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], faces=False)
    db.execute("UPDATE picture SET description=description || ' zebra' WHERE id % 200 = 11"); db.execute("UPDATE picture SET description=description || ' meadow' WHERE id % 20 = 11")


def run(ctx):
    with server(ctx) as (srv, c):
        db = sqlite3.connect(ctx.vault_file()); stand_in(srv, db, [11, 401, 777, 1203], list(range(21, 1221, 100))); db.close()
        r = Reads(ctx, c); q = lambda words, more="": f"/pictures/search?query={words}&top_n=10000&fields=grid{more}"  # searchPictures in api/pictures.js
        r.add("search", q("zebra"), n=3); r.add("nonsense", q("qqxzv"), n=3); r.add("many_hits", q("meadow"), n=2); r.add("in_set", q("zebra", "&set_id=12"), n=3); r.add("with_filter", q("zebra", "&min_score=3"), n=3)
        r.add("visitor", q("zebra"), client=ctx.visitor(srv, c, "picture_set", 12), n=3)
        with ctx.sql() as s: r.get(q("zebra"))
        ctx.notes["ksteps"] = s.steps
        return r.done()
