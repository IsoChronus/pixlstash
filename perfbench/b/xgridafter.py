"""Which step before it makes the first wheel scroll of a visit slower: b/xgrid2.mjs, steps chosen by the case, then two scrolls. For finding a cause."""
import _web

CLAIM = "none: a timeline"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False, pictures=2000, runs=6)
CASES = {name: dict(S, pre=pre) for name, pre in {"all steps": "all", "no steps": "0", "captions": "1", "stacks": "2", "viewer": "3", "smart sort": "4", "date sorts": "5"}.items()}
CASES |= {f"{k}, profile": dict(v, profile=True) for k, v in list(CASES.items())}


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {f"{r}_{k}": G(10) for r in ("first", "second") for k in ("long_ms", "frame_ms", "task_ms", "script_ms", "until_ms")} | {f"{r}_draws": G(1, "draws") for r in ("first", "second")}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgridafter.mjs", flags=("--patch=_xgrid_captions",))
