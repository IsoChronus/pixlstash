"""Not a measurement: what the grid looks like after each action, to compare two arms card by card (b/xgrid2_keep.mjs)."""
import _web
S = dict(tags=6, sets=8, faces=2, embeddings=True)
CASES = {"keep": dict(pictures=900, runs=1, **S)}
METRICS = {"ok": dict(role="guard", unit="", floor=1)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "xgrid2_keep.mjs")
