"""Where the time still goes when a set of 800 (or 6,000) pictures joins a project."""
from _b import server, where_time_goes
from u4891 import seed  # noqa: F401
CLAIM = "none, this only looks where the remaining time goes"
WRITES = True
CASES = {"small": dict(pictures=2000, tags=10, faces=0, runs=2, big=100), "large": dict(pictures=100_000, tags=5, faces=0, runs=2, big=800), "big_set": dict(pictures=100_000, tags=5, faces=0, runs=2, big=6000)}
METRICS = {"set_add": dict(role="guard", unit="ms", floor=100), "leave": dict(role="guard", unit="ms", floor=100)}


def run(ctx):
    out = {}
    with server(ctx) as (srv, c):
        for name, ids in (("set_add", [2]), ("leave", [])):
            with where_time_goes(ctx.notes.setdefault(name, {})): out[name], r = ctx.once(lambda: c.patch(ctx.api + "/picture_sets/1", json={"project_ids": ids}))
            assert r.status_code == 200, r.text[:500]
        return {**out, "_check": 1}
