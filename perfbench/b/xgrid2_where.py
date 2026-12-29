"""Diagnosis, no evidence: where does the grid stand after the sort by smart score, and what moved it there?

The steps of b/xgrid2.mjs up to its step 4, with a log of the scroll position. A: as in the bench. B: again, without stars before it. C: as B with
the browser's own scroll anchoring off. D: as A (stars) with the anchoring off. The log is in the notes: each write of scrollTop by the app, each
change of the position or of the drawn cards per frame, each list load, and the place of the followed picture in the new order.
"""
import _web

CLAIM = "diagnosis only"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2,000 pictures": dict(pictures=2000, runs=1, **S), "20,000 pictures": dict(pictures=20_000, runs=1, **S), "100,000 pictures": dict(pictures=100_000, runs=2, **S)}
METRICS = {f"{k}_{m}": dict(role="guard", unit=u, floor=1e9) for k in "abcd" for m, u in (("top", "px"), ("index", "place"), ("first", "place"), ("follow_y", "px"))}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgrid2_where.mjs", flags=("--patch=_xgrid_captions",))
