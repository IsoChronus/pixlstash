"""The question for task progress, every 5 s instead of every 2 s while background work runs and the task list is closed.

Reached by: any open window while PixlStash tags, scores or imports pictures. The tagger is pretended (no model here), the counts of every
answer are the real ones. closed_* = 40 s with the list closed; server_ms = the server's processor time in them;
beside = the user scrolls the grid to pictures not seen yet meanwhile. Guards: open_polls = 20 s with the list open (must stay
fast), gone_ms = from the end of the work until the title bar no longer shows it, start_ms = opening the list until a row is there.
"""
import _web

CLAIM = "With the task list closed, a window asks for progress every 5 s instead of every 2 s during background work: 2.5 times fewer library-wide counts"
FRONTEND = True
WRITES = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2k": dict(pictures=2000, runs=3, **S), "100k": dict(pictures=100000, runs=6, **S)}
METRICS = {"closed_polls": dict(role="claim", unit="", need=1.8, floor=2), "server_ms": dict(role="claim", unit="ms", need=1.3, floor=200), "beside_ms": dict(role="claim", unit="ms", need=1.2, floor=50),
           "open_polls": dict(unit="", floor=1), "gone_ms": dict(unit="ms", floor=1000), "start_ms": dict(unit="ms", floor=200), "poll_ms": dict(unit="ms", floor=20)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "f241.mjs", flags=("--patch=_e1_work",))
