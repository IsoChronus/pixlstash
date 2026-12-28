"""What u4740 and u4741 share: the library, the server patch and the script of the grid's loads."""
import _areaE2, _web

CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6), "50k": dict(pictures=50000, tags=6, sets=2, embeddings=False, runs=8)}
SIDE = {"side_loads": dict(floor=.5), "side_ms": dict(floor=150), "session_api": dict(floor=5)}


def seed(db, rng, case):
    _areaE2.seed(db, rng, case, people=8); _areaE2.found(db, 20, case["pictures"])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "E2_loads.mjs", flags=("--patch=_E2_text",))
