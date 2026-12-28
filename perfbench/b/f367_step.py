"""Memory of the prepare step alone, as the first big read after a start."""
from _b import server
from f367 import seed  # noqa: F401
CLAIM = "no claim about memory in the text"
CASES = {"small": dict(pictures=2000, tags=5, faces=0, runs=6), "large": dict(pictures=100_000, tags=5, faces=0, runs=8)}
METRICS = {"step_peak": dict(role="claim", unit="mib", need=1.2, floor=20), "step_first": dict(role="guard", unit="ms", floor=50)}


def run(ctx):
    from pixlstash.services import search_query_service as service
    with server(ctx) as (srv, c):
        with ctx.peak() as p: ms, v = ctx.once(lambda: service.fetch_candidate_clip_embeddings(srv.vault.db, None))
        return {"step_peak": p.mib, "step_first": ms, "_check": [len(v), v[0][0], v[-1][0]]}
