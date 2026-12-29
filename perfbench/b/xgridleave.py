"""A timeline of leaving the viewer at the last picture: which change or task in the grid comes last. For finding a cause, not for figures."""
import _web

CLAIM = "none: a timeline"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"20,000 pictures": dict(pictures=20_000, runs=4, **S)}


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {k: G(50) for k in ("leave_ms", "leave_last_ms", "logged_ms", "logged_last_ms", "leave_task_ms")}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=[*range(1, 9), *range(n - 99, n + 1)])
def run(ctx): return _web.web(ctx, "xgridleave.mjs")
