"""One load of the grid for Show all pictures (on top of u4740, which it contains).

The person's filter shows nothing and they click Show all pictures. Expected: one load of the whole list instead of two (All
pictures) or three (a person's view), and the last paint earlier. False if show_all_loads stays 2, or a filter, Clear all, a set
or Back loads more often, or shows other pictures. A load that is started
and overtaken at once stops after its GET /pictures/count, so the counts show it too (show_all_counts). The other actions are the neighbours: the PR joins the view's and the filters' watchers.
"""
from _E2_loads import CASES, SIDE, prepare, run, seed

CLAIM = "It loaded twice from a filtered view of all pictures, and three times from a person's filtered view. It now loads once"
BASE = "u4740"
FRONTEND = True
METRICS = {"show_all_counts": dict(role="claim", need=1.3, floor=.5), "show_all_person_counts": dict(role="claim", need=1.3, floor=.5), "show_all_loads": dict(role="claim", need=1.5, floor=.5), "show_all_person_loads": dict(role="claim", need=1.5, floor=.5), "show_all_bytes": dict(role="claim", need=1.3, floor=1000), "show_all_person_server_ms": dict(role="claim", need=1.3, floor=30),
           "show_all_last_ms": dict(floor=100), "show_all_person_last_ms": dict(floor=100), "clear_loads": dict(floor=.5), "clear_quick_loads": dict(floor=.5), "person_sort_loads": dict(floor=.5), "clear_last_ms": dict(floor=100), **SIDE}
