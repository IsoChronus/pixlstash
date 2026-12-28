"""Thumbnails of the grid after a picture was turned.

The PR puts the version of the thumbnail's address in the row of the listing. The person turns three pictures, another window turns
three more, then the person scrolls away and back, opens a set and comes back, and loads the page again. stale_* counts the pictures
on screen with another address than the server gives at that moment: more than on develop means that the row's version got old.
Nothing should get faster here; turn_ms is the neighbour.
"""
import _areaE2, _web

CLAIM = "The grid asked for every thumbnail twice, at two addresses. Each thumbnail now loads once (here: a turned picture still shows its new thumbnail)"
FRONTEND = WRITES = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6)}
METRICS = {"turn_ms": dict(floor=100), **{f"stale_{k}": dict(floor=.5) for k in ("start", "turned", "other", "scrolled", "set", "home", "reload")}}


def seed(db, rng, case): _areaE2.seed(db, rng, case)
def prepare(ctx): _web.prepare(ctx, originals=range(1940, 2001), own=True)
def run(ctx): return _web.web(ctx, "u4731_more.mjs", timeout=600)
