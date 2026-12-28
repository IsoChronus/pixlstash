"""Leaving a view before it has loaded.

The person clicks down the sidebar through five sets, or searches a text and opens a set before the answer is there. Develop lets
the old reads run on; the PR cancels them. Expected less: on a slow connection (40 ms, 20 Mbit/s) the time from the last click to the
filled grid and the bytes received (leave_search_*, switch_slow_*). False if leave_search_ms and leave_search_bytes do not drop: then
the old answers did not hold up the new view. The server finishes a read it has begun, so server_ms may stay as it was.
Worst shape: fast switches on this machine (switch_ms), where nothing waits. A cancelled read must not show an error or leave a
half-filled or wrong grid (check: ids, length of the grid, notices).
"""
import subprocess

import _areaE2, _web, arms

# Both heads are fixed: #4953 has been changed since, and against its new head #4738 would differ by that repair too. Both commits are in #4738.
PINNED = {"u4738": "d07c20c262c6a81e5a0c486cc9b8652e43aeff34", "u4953": "646e2de60093d713e448017d19a1d49fb0a55531"}
for _arm, _sha in PINNED.items():
    if subprocess.run(["git", "-C", arms.REPO, "rev-parse", "-q", "--verify", f"refs/pb/{_arm}"], stdout=subprocess.DEVNULL).returncode:
        arms.git("fetch", "-q", arms.URL["u"], "+refs/pull/4738/head:refs/pb/pull4738"); arms.git("update-ref", f"refs/pb/{_arm}", _sha)

CLAIM = "Switching between views quickly left the old view's reads running. Now a new load cancels the reads of the old one"
BASE = "u4953"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=5, faces=0, runs=6), "50k": dict(pictures=50000, tags=6, sets=5, faces=0, runs=8)}
METRICS = {"leave_search_ms": dict(role="claim", need=1.2, floor=100), "leave_search_bytes": dict(role="claim", need=1.2, floor=10000), "switch_slow_ms": dict(role="claim", need=1.1, floor=100), "switch_slow_bytes": dict(role="claim", need=1.1, floor=10000),
           "switch_ms": dict(floor=50), "switch_server_ms": dict(floor=100), "open_ms": dict(floor=100), "open_slow_ms": dict(floor=100), "back_ms": dict(floor=50), "search_ms": dict(floor=100), "scroll_ms": dict(floor=100)}


def seed(db, rng, case): _areaE2.seed(db, rng, case, people=4); _areaE2.found(db, 5, case["pictures"])
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4738.mjs", flags=("--patch=_E2_text",), timeout=600)
