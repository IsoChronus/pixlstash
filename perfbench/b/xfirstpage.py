"""The first pictures of a view: how long the grid stays empty after a click on a view or a filter.

Reached by: the owner's own grid in the app or a browser, sorted by date, a click on All media or a tick in the Filters menu, and the start of
the app. A real headless Chromium on the arm's built page and the arm's own server; b/xfirstpage.mjs acts, b/_xfirstpage_onereader.py makes the
server run one database read at a time while it is asked to.
Every timed view starts from an empty one that is idle, so nothing of the view before is still loading. The times end when the first screen is filled
with loaded thumbnails (all_ms, filter_ms), when the full scroll height is right (…_height_ms) or when the text of an empty view shows (empty_…).
The gain is the shorter of the two answers plus one round trip. So the claims are at 100,000 pictures and on a slow connection, and the small
libraries are guards. Other guards: the first page's own request beside the count, layout shift, a wrong text, more requests, views clicked quickly
one after the other, the start of the app, and the server with one reader, where an empty view does worst.
The answer compares the first cards of every view in order, the last ones at 2,000 pictures, the empty texts and the "N of M" of the filter strip.
"""
import _web

CLAIM = "a view shows its first pictures sooner, because the grid no longer waits for the count before it asks for the first page"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2,000 pictures": dict(pictures=2000, runs=6, **S), "20,000 pictures": dict(pictures=20_000, runs=6, **S), "100,000 pictures": dict(pictures=100_000, runs=10, **S)}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {"all_ms": C(1.1, 50), "filter_ms": C(1.05, 50), "slow_all_ms": C(1.1, 50), "slow_filter_ms": C(1.1, 50),
           "small_all_ms": G(50), "small_filter_ms": G(50), "all_page_ms": G(50), "filter_page_ms": G(50), "all_height_ms": G(50), "filter_height_ms": G(50),
           "shift": G(20, "/1000"), "flash": G(.5, "texts"), "empty_ms": G(50), "empty_filter_ms": G(50),
           "all_api": G(2, "requests"), "filter_api": G(2, "requests"), "empty_api": G(1, "requests"),
           "switch_ms": G(100), "switch_api": G(4, "requests"), "start_ms": G(100),
           "one_reader_all_ms": G(50), "one_reader_filter_ms": G(50), "one_reader_all_height_ms": G(100), "one_reader_filter_height_ms": G(100), "one_reader_empty_ms": G(100)}


def seed(db, rng, case):
    """Four persons own a face in every fourth picture, another fourth has a face of nobody: "No character" has something to leave out."""
    _web.seed(db, case)
    from _b import put
    put(db, "character", ("id", "name"), [(i, f"Person {i}") for i in range(1, 5)])
    put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "model_pack"),
        [(p, 0, 0, 1 + p // 4 % 4 if p % 4 == 0 else None, "[100, 120, 400, 520]", "buffalo_l") for p in range(2, case["pictures"] + 1, 2)])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "xfirstpage.mjs", flags=("--patch=_xfirstpage_onereader",))
