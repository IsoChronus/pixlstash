"""The same branch, but the first save also waits ten seconds."""
from _xwatch_where import CASES, METRICS, TASK, WRITES, prepare, repair, run, seed  # noqa: F401
CLAIM = "a look, no claim"
repair("xwatch_b10", [(TASK, "_FIRST_BATCH = 200\n", "_FIRST_BATCH = 10**9\n")])
