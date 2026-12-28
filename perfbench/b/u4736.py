"""The counts of the All media view.

The person opens the app, comes back from a set to All media, and the grid refreshes its counts after an import. Each time develop asks
for the same summary of all pictures twice, one after the other. Expected less: one request (summary_requests) with its bytes and
server time per refresh, and the count is settled earlier (counts_ms: from the click to the last summary answer). False if
summary_requests is not lower, or if a count beside the grid or in the sidebar differs. The other views ask for two different
summaries and must cost the same (set_counts_ms).
"""
import _areaE2, _web

CLAIM = "In the All pictures view, the app asked the server for the same picture count twice whenever the counts were refreshed. It now asks once"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6), "100k": dict(pictures=100000, tags=6, sets=2, embeddings=False, runs=10)}
METRICS = {"summary_requests": dict(role="claim", need=1.2, floor=0.5), "summary_ms": dict(role="claim", need=1.2, floor=5), "refresh_server_ms": dict(role="claim", need=1.05, floor=20), "counts_ms": dict(role="claim", need=1.1, floor=10),
           "home_ms": dict(floor=50), "back_ms": dict(floor=100), "set_counts_ms": dict(floor=30), "set_ms": dict(floor=100), "filter_ms": dict(floor=100), "session_api": dict(floor=0.5)}


def seed(db, rng, case): _areaE2.seed(db, rng, case, people=4)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4736.mjs", timeout=600)
