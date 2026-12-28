"""Scrolling with the shared badges.

The person scrolls the grid step by step into rows that were not loaded yet. 300 ms after such a step the page asks which pictures are
shared, and develop replaces the set every card reads, so all cards are drawn again. Expected less: the page's processor time per step
(step_*, and rest_* = after the grid is filled). False if they do not drop, or if a badge is missing or is shown for a picture that is
not shared. Steps back to loaded rows never ask on develop (back_*): nothing to gain there. Worst shape: shared pictures between the
others in every new row, so every answer changes the set and the PR may cost nothing extra (shared_*).
"""
import _areaE2, _web

CLAIM = "About 300 ms after each scroll step, the grid drew all its current cards again. It now leaves the cards alone when the server's answer matches"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=2, embeddings=False, runs=6), "50k": dict(pictures=50000, tags=6, sets=2, embeddings=False, runs=8)}
METRICS = {"step_task_ms": dict(role="claim", need=1.1, floor=10), "rest_task_ms": dict(role="claim", need=1.2, floor=5), "rest_script_ms": dict(role="claim", need=1.2, floor=5), "step_script_ms": dict(role="claim", need=1.1, floor=5), "session_script_ms": dict(role="claim", need=1.1, floor=20), "shared_step_script_ms": dict(floor=10),
           "session_task_ms": dict(role="claim", need=1.1, floor=100), "shared_step_task_ms": dict(floor=20), "fill_ms": dict(floor=50), "back_task_ms": dict(floor=20), "wheel_task_ms": dict(floor=100),
           "frame_max_ms": dict(floor=30), "select_ms": dict(floor=30), "badge_ms": dict(floor=100)}


def seed(db, rng, case): _areaE2.seed(db, rng, case)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4734.mjs", timeout=600)
