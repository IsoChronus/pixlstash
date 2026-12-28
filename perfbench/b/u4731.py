"""Thumbnails of the grid.

The person opens the library, scrolls, opens a set and a stack. Develop first draws a thumbnail from an address made of the import
time, then swaps it for the server's own address, so the browser asks for each picture twice (and the server sends the file twice).
Expected less: thumbnails sent per picture shown (sent_per_picture 2 -> 1), bytes (load_bytes, scroll_bytes), server time while
scrolling. False if sent_per_picture stays near 2, or if the time to a filled screen (load_ms, fill_ms) rises.
The price: one more read of the database and a longer row for every picture of the listing, also for those never shown. At 100,000
pictures that is the worst shape: stream_server_ms and stream_bytes of a page of the listing, full_ms until the whole list is loaded.
"""
import _areaE2, _web

CLAIM = "The grid asked for every thumbnail twice, at two addresses. Each thumbnail now loads once"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, runs=6), "100k": dict(pictures=100000, tags=6, sets=2, runs=8)}
METRICS = {"sent_per_picture": dict(role="claim", need=1.5, floor=0.2), "load_thumb_bytes": dict(role="claim", need=1.5, floor=10000), "scroll_thumb_bytes": dict(role="claim", need=1.5, floor=10000), "scroll_server_ms": dict(role="claim", need=1.1, floor=20),
           "load_ms": dict(floor=50), "fill_ms": dict(floor=30), "slow_fill_ms": dict(floor=50), "full_ms": dict(floor=100), "stream_ms": dict(floor=5), "stream_server_ms": dict(floor=5), "stream_bytes": dict(floor=10000), "stack_ms": dict(floor=50), "set_ms": dict(floor=50),
           "search_ms": dict(floor=50), "search_sent_per_picture": dict(floor=0.2)}


def seed(db, rng, case): _areaE2.seed(db, rng, case); _areaE2.found(db, 5, case["pictures"])
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4731.mjs", flags=("--patch=_E2_text",), timeout=600)
