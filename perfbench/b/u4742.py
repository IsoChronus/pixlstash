"""Scrolling and selecting with everything selected.

The person presses Ctrl+A and scrolls with the wheel. Every rendered card asks whether its id is in the selection: develop searches the
list, which is long for cards near the end of the view. Expected faster: the page's processor time per wheel series near the end, at
50k and 100k; nothing at 2k. False if wheel_end_* at 100k does not drop by 20% and 100 ms over twelve turns. Neighbours: the Set is
built again for every change of the selection, so Ctrl+click, Shift+click and select all with a large selection are timed too.
"""
import _areaE2, _web

CLAIM = "After a select-all in a large library, scrolling became slow. The grid now finds a card's selection directly"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6), "50k": dict(pictures=50000, tags=6, sets=2, embeddings=False, runs=8), "100k": dict(pictures=100000, tags=6, sets=2, embeddings=False, runs=8)}
METRICS = {"wheel_end_task_ms": dict(role="claim", need=1.2, floor=100), "wheel_end_script_ms": dict(role="claim", need=1.2, floor=100), "wheel_top_task_ms": dict(floor=100), "wheel_none_task_ms": dict(floor=100),
           "jump_end_ms": dict(floor=50), "all_ms": dict(floor=50), "all_task_ms": dict(floor=50), "toggle_top_ms": dict(floor=30), "toggle_end_ms": dict(floor=30), "range_ms": dict(floor=30), "clear_ms": dict(floor=50)}


def seed(db, rng, case): _areaE2.seed(db, rng, case)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4742.mjs")
