"""The same branch, but every picture is saved after the last file, as develop does: only the cheaper work for each file is left."""
from _xwatch_where import CASES, METRICS, TASK, WRITES, prepare, repair, run, seed  # noqa: F401
CLAIM = "a look, no claim"
repair("xwatch_once", [(TASK, "_FIRST_BATCH = 200\n_SAVE_EVERY_S = 10.0\n", "_FIRST_BATCH = 10**9\n_SAVE_EVERY_S = 1e9\n")])
