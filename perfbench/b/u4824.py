"""Picture lists are built without copying values nobody reads."""
from _b import Reads, cohesion, extras, page, server
CLAIM = "5,000 rows: 39.9 -> 5.2 ms with the grid's fields, 106.4 -> 19.2 ms with every metadata field (building the rows only); here the whole request"
CASES = {  # one stack of `big` pictures
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=6, big=100),
    "large": dict(pictures=30_000, tags=20, embeddings=False, runs=12, big=3000),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=20), dict(role="guard", unit="ms", floor=10)
METRICS = {"grid_5000": C, "all_fields_5000": C, "big_stack": C, "grid_200": G, "all_fields_100": G, "some_fields": G, "small_stack": G, "visitor": G,
           "server_cpu": dict(role="guard", unit="ms", floor=20)}


def seed(db, rng, case):
    extras(db, rng, case["pictures"])
    lo = case["pictures"] // 4
    db.execute("INSERT INTO picturestack(id, created_at, updated_at) VALUES(900000, '2024-01-01 08:00:00.000000', '2024-01-01 08:00:00.000000')")
    db.execute("UPDATE picture SET stack_id=900000, stack_position=id - ? WHERE id >= ? AND id < ?", (lo, lo, lo + case["big"]))
    db.execute("DELETE FROM picturestack WHERE id NOT IN (SELECT stack_id FROM picture WHERE stack_id IS NOT NULL)"); cohesion(db)


def run(ctx):
    import time
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        grid, full = page(limit=5000, sort="DATE"), "/pictures?limit=5000&offset=0&sort=DATE&descending=true"
        r.add("grid_5000", grid); r.add("all_fields_5000", full, n=3)
        t = time.process_time(); r.get(grid); r.out["server_cpu"] = (time.process_time() - t) * 1e3
        r.add("grid_200", page(sort="DATE")); r.add("all_fields_100", "/pictures?limit=100&offset=0&sort=DATE&descending=true")
        r.add("some_fields", "/pictures?fields=id,score,tags,description&limit=200&sort=DATE")
        r.add("small_stack", "/stacks/2/pictures?fields=grid"); r.add("big_stack", "/stacks/900000/pictures?fields=grid", n=3)
        r.add("visitor", page(sort="DATE"), client=ctx.visitor(srv, c))
        return r.done()
