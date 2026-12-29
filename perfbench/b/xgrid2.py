"""The grid of a whole library, small, middle and large: a stack opens and closes. b/xgrid.py with every old metric, and the neighbours.

Reached by: the owner's own grid in the app or a browser, "All pictures" sorted by date. A real headless Chromium on the arm's built page
(Vue in production mode) and the arm's own server; b/xgrid.mjs acts, b/_xgrid_captions.py sends the event of a finished caption run.
open_ms, close_ms and star_ms end when the page is free again, viewer_ms when the picture is shown. caption_ms is the page's processor time.
Guards: the first stack of a visit, the arrow key right after a stack opened, the page's memory, a captions event of only two pictures
(its requests, and how many pictures the thumbnail requests ask for), and the event of 32 under the Smart score sort, where every named
card is still read whole: that is where the change gains least.
Added to it, claims: keys_ms (ten arrow keys), pointer_ms (tooltips open and close, a press), select_ms (Ctrl and Shift clicks). Guards: sort_ms (the
order turns round), scroll_ms and scroll_frame_ms (ten turns of the wheel, the page's processor time and its longest frame), load_ms (the page again).
viewer_ms and star_ms were claims of b/xgrid.py and are guards here: this branch does not promise them, and a star waits 0.8 s on purpose.
The answer compares the pictures on screen in order, the marks of an open stack, a selection made with the keyboard, the stars and the heart.
Added after the review, guards: caption_far_* (new captions for two pictures at both ends of the drawn cards) and, in cases of their own, the packed
layout with face boxes on: a thumbnail batch, a heart on one card, a stack that opens and closes. packed_*_draws is how often the grid component draws
itself: a second drawing in which no size changes costs less than any floor in ms, so it is counted. A case has only the metrics that it returns.
The requests of a captions event differ between the arms by design, so they are in the notes and not in the answer.
"""
import _web

CLAIM = "opening and closing a stack is faster in a small, a middle and a large library, because the cards behind the stack stay and no rule restyles the whole page"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2,000 pictures": dict(pictures=2000, runs=6, **S), "20,000 pictures": dict(pictures=20_000, runs=6, **S), "100,000 pictures": dict(pictures=100_000, runs=10, **S)}
# The packed (justified) layout with face boxes on. Every picture has two faces, as in b/xgrid2_keep.py.
BOXES = dict(tags=6, sets=2, faces=2, embeddings=True, packed=True)
CASES |= {"2,000 packed, face boxes": dict(pictures=2000, runs=6, **BOXES), "20,000 packed, face boxes": dict(pictures=20_000, runs=6, **BOXES)}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {"open_ms": C(1.4, 40), "close_ms": C(1.4, 40), "caption_ms": C(3, 100), "caption_api": C(10, 10, "requests"),
           "keys_ms": C(1.1, 20), "pointer_ms": C(1.1, 20), "select_ms": C(1.1, 20),
           "viewer_ms": G(50), "star_ms": G(50), "first_open_ms": G(100), "step_ms": G(50), "caption_sorted_api": G(5, "requests"),
           "caption_two_api": G(5, "requests"), "caption_two_ids": G(10, "pictures"), "heap_mib": G(20, "MiB"),
           "sort_ms": G(50), "scroll_ms": G(50), "scroll_frame_ms": G(50), "load_ms": G(100),
           "caption_far_api": G(5, "requests"), "caption_far_ids": G(10, "pictures"), "caption_far_kb": G(10, "KB"),
           "packed_batch_ms": G(50), "packed_row_ms": G(50), "packed_open_ms": G(50), "packed_close_ms": G(50),
           "packed_batch_draws": G(.5, "draws"), "packed_row_draws": G(.5, "draws"), "packed_open_draws": G(.5, "draws"), "packed_close_draws": G(.5, "draws")}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))  # the newest pictures are on top of the grid
def run(ctx): return _web.web(ctx, "xgrid2.mjs", flags=("--patch=_xgrid_captions",))
