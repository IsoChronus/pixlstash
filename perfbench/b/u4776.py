"""Closing the lightbox in a large library.

The person double-clicks a picture, looks at a few with the arrow keys, and presses Escape. Expected faster: the time from Escape
to the last paint, and only in a large grid; develop walks the grid's whole list once at the close. False if close_* at 50k and
100k does not drop by 100 ms, or if opening, the arrow keys or the filmstrip (its current thumbnail in view after a second
opening) get worse. Worst shape: the last picture of the grid. Files are real, so the picture itself loads.
"""
import _areaE2, _web

CLAIM = "In a test with 50,000 pictures, closing took 432 to 488 ms before and 51 to 58 ms now"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6), "50k": dict(pictures=50000, tags=6, sets=2, embeddings=False, runs=8), "100k": dict(pictures=100000, tags=6, sets=2, embeddings=False, runs=8)}
METRICS = {"close_ms": dict(role="claim", need=1.5, floor=100), "close_far_ms": dict(role="claim", need=1.5, floor=100), "close_task_ms": dict(role="claim", need=1.5, floor=100),
           "open_ms": dict(floor=50), "open_far_ms": dict(floor=50), "reopen_ms": dict(floor=50), "next_ms": dict(floor=30), "after_step_ms": dict(floor=50)}


def seed(db, rng, case): _areaE2.seed(db, rng, case)
def prepare(ctx): _web.prepare(ctx); _areaE2.files(ctx)
def run(ctx): return _web.web(ctx, "u4776.mjs")
