"""One load of the grid when a text search ends, or when a person is picked for the likeness sort.

The person searches, looks, and clicks the X of the search; or sorts by likeness and picks a person. Expected: the grid's whole list
is asked for once instead of twice, so the action's bytes and server time halve, and the last paint comes about a second earlier.
False if clear_loads stays 2, or any other action loads more often or shows other pictures. Worst shape: a second end of a search
within 1.2 s of the first one (the reload then waits in another timer, which the PR does not cancel).
"""
from _E2_loads import CASES, SIDE, prepare, run, seed

CLAIM = "Clearing a text search loaded the whole grid twice, the second time about a second later. It now loads once"
FRONTEND = True
METRICS = {"clear_loads": dict(role="claim", need=1.5, floor=.5), "clear_bytes": dict(role="claim", need=1.3, floor=1000), "clear_server_ms": dict(role="claim", need=1.3, floor=30), "clear_last_ms": dict(role="claim", need=1.3, floor=100),
           "person_sort_loads": dict(floor=.5), "clear_quick_loads": dict(floor=.5), "show_all_loads": dict(floor=.5), "show_all_person_loads": dict(floor=.5), "show_all_last_ms": dict(floor=100), **SIDE}
