"""The list of new pictures behind the "new pictures" pill during a long import from outside.

The page gets the ids of new pictures in small groups (here 20) and adds each group to a list. Develop copies the whole list each
time. Expected less: the time of one more group when the list is long (last_add_ms) and of all groups together (adds_ms). False if
last_add_ms does not drop, or does not matter: 50,000 pictures come in 2,500 groups over hours, so a saving below one frame (16 ms)
per group is not something a person can see (floor). The real page runs, and the groups arrive as from the socket's handler.
Must stay right: the pill's number, no id twice, a picture that a load for another order shows leaves the pill, and a later change
of that picture still brings up the "order changed" pill (lost_pills: 1 when it does not come).
"""
import _areaE2, _web

CLAIM = "During a large import from outside, every new group of pictures copied the whole list of waiting pictures. The list now grows in place"
FRONTEND = WRITES = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, queue=2000, runs=6), "50k": dict(pictures=2000, tags=6, sets=2, embeddings=False, queue=50000, runs=8), "100k": dict(pictures=2000, tags=6, sets=2, embeddings=False, queue=100000, runs=6)}
METRICS = {"adds_ms": dict(role="claim", need=1.2, floor=100), "last_add_ms": dict(role="claim", need=1.2, floor=16), "adds_task_ms": dict(floor=100), "sort_adds_ms": dict(floor=50), "drop_ms": dict(floor=16), "clear_ms": dict(floor=16), "reload_ms": dict(floor=100), "lost_pills": dict(floor=0.5)}


def seed(db, rng, case): _areaE2.seed(db, rng, case)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4735.mjs", timeout=600)
