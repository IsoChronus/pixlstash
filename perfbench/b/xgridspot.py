"""Where the grid stands after a change of the sort: scrollTop, first card drawn, first card seen, with a trace. For finding a cause."""
import _web

CLAIM = "none: a timeline"
FRONTEND = True
S = dict(tags=2, sets=2, embeddings=False, pictures=100000, runs=2)
CASES = {"all": dict(S, pre="123"), "none": dict(S, pre="0"), "viewer": dict(S, pre="3"), "all, no anchor": dict(S, pre="123", anchor=False), "small, all": dict(S, pre="123", pictures=2000)}
METRICS = {"top_px": dict(role="guard", unit="px", floor=1)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgridspot.mjs", flags=("--patch=_xgrid_captions",))
