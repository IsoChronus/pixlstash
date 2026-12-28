"""Proof of the browser helper: two copies of develop must give the same counts and the same page. Not a PR."""
import _web

CLAIM = "none: develop against develop"
FRONTEND = True
CASES = {"small": dict(pictures=2000, tags=6, hashes=False, runs=4)}
METRICS = {m: dict(role="guard", unit=u, need=1.2, floor=f) for m, u, f in (
    ("load_api", "", 1), ("load_ms", "ms", 100), ("scroll_api", "", 1), ("scroll_bytes", "B", 1), ("scroll_server_ms", "ms", 200),
    ("open_api", "", 1), ("open_bytes", "B", 1), ("open_ms", "ms", 50), ("select_api", "", 1), ("select_ms", "ms", 50))}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx, originals=range(1900, 2001))
def run(ctx): return _web.web(ctx, "develop_web.mjs")
