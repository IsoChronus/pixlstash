"""Adding pictures with collapsed stacks to a project, and deleting them.

The person opens a set with 21 collapsed stacks, selects all and picks a project, or presses Delete. Develop reads the stacks one
after another. Expected less: the time from the click to the end of the change (project_ms, delete_ms), most on a slow connection
(*_slow_ms, 50 ms per request). False if project_slow_ms and delete_slow_ms do not fall by half. Worst shape: select all in All media
(a collapsed stack at every 18th picture: 111, 1,111 or 2,778 reads at once). There the reads fill the browser's queue: beside_ms is
the time until a scrolled grid shows its thumbnails meanwhile, all_failed the stack reads that the browser refused, and
all_missing the pictures that were selected and are not in the project at the end: a stack that was not read loses three of its four. A read fails
when the browser refuses it or when it waited more than 60 s (the page's own time limit counts from the moment it is asked for).
"""
import _areaE2, _web

CLAIM = "With 20 collapsed stacks, delete, move and add to project started only after 20 answers in a row. All stacks are now read at the same time"
FRONTEND = WRITES = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=4, embeddings=False, runs=6), "20k": dict(pictures=20000, tags=6, sets=4, embeddings=False, runs=4), "50k": dict(pictures=50000, tags=6, sets=4, embeddings=False, runs=4)}
METRICS = {"project_ms": dict(role="claim", need=1.2, floor=50), "delete_ms": dict(role="claim", need=1.2, floor=50), "project_slow_ms": dict(role="claim", need=2, floor=200), "delete_slow_ms": dict(role="claim", need=2, floor=200),
           "all_project_ms": dict(floor=200), "beside_ms": dict(floor=100), "all_failed": dict(floor=0.5), "all_missing": dict(floor=0.5), "all_script_ms": dict(floor=100), "all_server_ms": dict(floor=200), "open_set_ms": dict(floor=50), "loose_ms": dict(floor=50)}


def seed(db, rng, case):
    _areaE2.seed(db, rng, case)
    db.execute("DELETE FROM picturesetmember")  # sets 1 to 4: 378 neighbours each, 21 stacks among them
    db.executemany("INSERT INTO picturesetmember(set_id, picture_id) VALUES(?, ?)", [(1 + (p - 1) // 378, p) for p in range(1, 4 * 378 + 1)])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4737.mjs", timeout=1200)
