"""Eight fast scrolls over pictures that are not loaded yet and eight over loaded ones: the longest frame and what runs in it. For finding a cause."""
import _web

CLAIM = "none: a timeline"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2,000 pictures": dict(pictures=2000, runs=4, **S), "20,000 pictures": dict(pictures=20_000, runs=4, **S), "100,000 pictures": dict(pictures=100_000, runs=4, **S)}


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {f"{kind}_{k}": G(10) for kind in ("new", "seen") for k in ("frame_ms", "long_ms", "task_ms", "script_ms", "until_ms")} | {f"{kind}_over50": G(1, "frames") for kind in ("new", "seen")}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgridscroll.mjs")
