"""Where the time goes when a person with 2,000 pictures joins or leaves a project."""
from _b import server, where_time_goes
from u4922 import seed  # noqa: F401
CLAIM = "none, this only looks where the time goes"
WRITES = True
CASES = {"small": dict(pictures=2000, tags=10, embeddings=False, runs=2, one=500), "large": dict(pictures=100_000, tags=5, embeddings=False, runs=2, one=2000)}
METRICS = {"join": dict(role="guard", unit="ms", floor=100), "leave": dict(role="guard", unit="ms", floor=100)}


def run(ctx):
    out = {}
    with server(ctx) as (srv, c):
        for name, ids in (("join", [2]), ("leave", [])):
            with where_time_goes(ctx.notes.setdefault(name, {})): out[name], r = ctx.once(lambda: c.patch(ctx.api + "/characters/1", json={"project_ids": ids}))
            assert r.status_code == 200, r.text[:500]
        return {**out, "_check": 1}
