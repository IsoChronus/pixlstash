"""Memory of the first likeness search after a start, which is the clean way to see its highest point."""
from _b import extras, server
from f367 import seed  # noqa: F401
CLAIM = "no claim about memory in the text"
CASES = {"small": dict(pictures=2000, tags=5, faces=0, runs=6), "large": dict(pictures=100_000, tags=5, faces=0, runs=8), "two_models": dict(pictures=100_000, tags=5, faces=0, runs=6, mixed=True)}
METRICS = {"first_peak": dict(role="claim", unit="mib", need=1.2, floor=20), "first_ms": dict(role="guard", unit="ms", floor=50)}


def run(ctx):
    with server(ctx) as (srv, c):
        def post(): r = c.post(ctx.api + "/pictures/likeness-search?source_picture_id=3&top_n=100"); assert r.status_code == 200, r.text[:500]; return r.json()
        with ctx.peak() as p: ms, v = ctx.once(post)
        return {"first_peak": p.mib, "first_ms": ms, "_check": [(x["picture_id"], round(x["likeness"], 4)) for x in v][:50]}
