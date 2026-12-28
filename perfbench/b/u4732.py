"""Opening a large picture set.

The person clicks a set in the sidebar. Expected: develop also reads the whole set (every picture with its details) to learn its
name; now the sidebar's name is used, so that answer (some 130 MB for 73,000 pictures), its server time and the server's memory
disappear. False if open_bytes at 100k does not fall by tens of MB, or if the grid, its title or its count differ. Neighbours: the
grid of the set itself, a person's view, the reload of a set's own address (the sidebar's names come later there), a small set.
"""
import _areaE2, _web

CLAIM = "Opening a picture set downloaded the details of every picture in it, only to read the set's name. On a set of 73,000 pictures, that answer was about 132 MB"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=6, big=1460, embeddings=False, runs=6), "100k": dict(pictures=100000, tags=6, sets=6, big=73000, embeddings=False, runs=8)}
METRICS = {"open_bytes": dict(role="claim", need=3, floor=100000), "open_server_ms": dict(role="claim", need=1.5, floor=100), "open_quiet_ms": dict(role="claim", need=1.3, floor=300), "peak_mib": dict(role="claim", need=1.1, floor=100),
           "open_filled_ms": dict(floor=100), "small_filled_ms": dict(floor=100), "deep_ready_ms": dict(floor=200), "person_ms": dict(floor=100), "all_ms": dict(floor=100), "heap_mib": dict(floor=30)}


def seed(db, rng, case): _areaE2.seed(db, rng, case, people=4, big_set=case["big"])
def prepare(ctx): _web.prepare(ctx)


def run(ctx):
    out = _web.web(ctx, "u4732.mjs"); out["peak_mib"] = ctx.notes["peak_mib"]
    return out
