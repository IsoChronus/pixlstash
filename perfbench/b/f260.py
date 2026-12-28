"""Two polls no longer send a new read while the last one is still out: the status of the folders in the left side bar (every 3 s) and
the loaded taggers in Settings > Behaviour (every 5 s).

Reached by: an app that stays open while a reference folder's drive is not there (the first poll never stops then), with a server that
answers late. The delay is made in front of the real server, for these two addresses only. beside = the user scrolls the grid
to pictures not seen yet at that moment: a browser has six connections to a server, and every read that is out holds one. The case "busy" has no
delay: it asks whether a server at work on 100,000 pictures gets slow enough by itself. scan_ms is the price: the user looks at a
folder whose first scan ends at that moment, until the notice "Scanning" is gone.
"""
import sys

import _web

CLAIM = "A poll of the side bar and one of Settings no longer pile up requests when the server answers slower than they ask"
FRONTEND = True
WRITES = True
S = dict(tags=6, sets=2, embeddings=False, pictures=2000)
CASES = {"2k, usual server": dict(slow=0, runs=3, **S), "100k, busy, no delay": dict(slow=0, busy=1, runs=4, **{**S, "pictures": 100000}),
         "2k, answer after 10 s": dict(slow=10, runs=6, **S), "2k, answer after 30 s": dict(slow=30, runs=3, **S)}
METRICS = {"folder_reads": dict(role="claim", unit="", need=1.2, floor=1), "folder_most": dict(role="claim", unit="", need=1.2, floor=1), "tagger_reads": dict(role="claim", unit="", need=1.2, floor=1),
           "tagger_most": dict(role="claim", unit="", need=1.2, floor=1), "beside_ms": dict(role="claim", unit="ms", need=1.2, floor=100), "scan_ms": dict(unit="ms", floor=1000), "page_ms": dict(unit="ms", floor=200)}


def seed(db, rng, case):
    import _b
    _web.seed(db, case)
    _b.put(db, "reference_folder", ("id", "folder", "label", "allow_delete_file", "sync_descriptions", "sync_tags", "status", "last_scanned", "pending_reimport"),
           [(1, "/mnt/example-drive/photos", "Old drive", 0, 0, 0, "mount_error", 1.7e9, 0),
            (2, "/mnt/example-drive/new", "New folder", 0, 0, 0, "active", None, 0)])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "f260.mjs", py=sys.executable, vault=ctx.vault_file(), timeout=1500)
