"""The first jump after opening the grid: does it land on the right picture, and does it cost anything? b/xgridjump.mjs.

Reached by: the owner's own grid, "All pictures" by date, in the app or a browser. Each jump is the first action after the page was loaded:
sort_*: the fourth picture is opened and closed (it is then selected), then the grid is sorted by smart score.
end_*:  the End key. leave_*: the first picture is opened, the left arrow key goes round to the last one, Escape.
*_right_ms: until the pictures in view at the end are loaded and the grid stands still. *_ms goes on to the last change of all, also a tooltip that comes
because a star lies under the resting pointer.
*_off is how far the grid ended from the right place, in pixels (0 is right); a repair of the place is not a claim of speed, so all times are guards.
keys_ms (ten arrow keys), wheel_ms (ten turns of the wheel) and load_ms (the page again) are what must not pay for it.
"""
import _web

CLAIM = "the first jump after opening the grid lands on the right picture"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2,000 pictures": dict(pictures=2000, runs=6, **S), "20,000 pictures": dict(pictures=20_000, runs=6, **S), "100,000 pictures": dict(pictures=100_000, runs=6, **S)}


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {"sort_off": G(5, "px"), "end_off": G(5, "px"), "leave_off": G(5, "px"), "sort_ms": G(50), "end_ms": G(50), "leave_ms": G(50), "sort_right_ms": G(50), "end_right_ms": G(50), "leave_right_ms": G(50), "sort_task_ms": G(50), "end_task_ms": G(50),
           "leave_task_ms": G(50), "end_api": G(2, "requests"), "leave_api": G(2, "requests"), "sort_api": G(2, "requests"), "keys_ms": G(20), "wheel_ms": G(50), "load_ms": G(100)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=[*range(1, 9), *range(n - 99, n + 1)])  # both ends of the list can be opened
def run(ctx): return _web.web(ctx, "xgridjump.mjs")
