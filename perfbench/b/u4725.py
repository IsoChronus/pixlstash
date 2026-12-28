"""Opening the Filter menu again.

The person opens the Filter menu, looks at Workflow and Tags, closes it and opens it again within half a minute. Develop reads the
lists of tags, models, LoRAs and workflows at each opening; the PR keeps them for 30 s. Expected less: API requests, bytes and server
time of an opening after the first (reopen_*). False if they are not lower. The rows were on the screen at once before too (develop
shows the old rows while it reads), so reopen_ms is a guard, not the gain.
Must stay right: what another window or an agent changed. The check holds the new tag (the PR reads tags again after a change); stale_name
and stale_count count the openings within 30 s that show the old name of a renamed workflow, and the old number of a tag after pictures were deleted.
"""
import _areaE2, _web

CLAIM = "The Filter menu asked the server for its lists of tags, models, LoRAs and workflows each time it was opened. It now uses the lists of the last 30 seconds"
FRONTEND = WRITES = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6), "100k": dict(pictures=100000, tags=6, sets=2, embeddings=False, runs=10)}
METRICS = {"reopen_api": dict(role="claim", need=1.2, floor=0.5), "reopen_bytes": dict(role="claim", need=1.2, floor=1000), "reopen_server_ms": dict(role="claim", need=1.2, floor=20),
           "first_ms": dict(floor=50), "first_server_ms": dict(floor=50), "reopen_ms": dict(floor=50), "workflow_ms": dict(floor=50), "tags_ms": dict(floor=50), "search_ms": dict(floor=50), "stale_name": dict(floor=0.5), "stale_count": dict(floor=0.5)}


def seed(db, rng, case):
    _areaE2.seed(db, rng, case)
    db.executemany("INSERT INTO tag(picture_id, tag) VALUES(?, 'zz quay')", [(p,) for p in (5, 6, 7, 8, 9)])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4725.mjs", timeout=600)
