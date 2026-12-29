"""The change of the sort, traced: when each request ran, which element changed when, which picture loaded last. For finding a cause."""
import _web

CLAIM = "none: a timeline"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2,000 pictures": dict(pictures=2000, runs=4, **S), "20,000 pictures": dict(pictures=20_000, runs=4, **S), "100,000 pictures": dict(pictures=100_000, runs=4, **S),
         # As in xgrid2: pictures were opened and one was rated before, so one card is still selected when the order changes.
         "2,000 held": dict(pictures=2000, runs=4, held=True, **S), "20,000 held": dict(pictures=20_000, runs=4, held=True, **S), "100,000 held": dict(pictures=100_000, runs=4, held=True, **S)}


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {f"act{n}_{k}": G(10) for n in (1, 2, 3, 4) for k in ("free_ms", "filled_ms", "task_ms", "long_ms")}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgridsort.mjs")
