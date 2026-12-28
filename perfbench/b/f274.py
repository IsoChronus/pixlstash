"""Selecting pictures in the grid with the side panel open: the panel reads the rejected tags of up to 100 pictures, one request each.

change = the user adds a neighbour picture to a selection of 100, event = another client tags one of the selected pictures: the panel
draws its list again for every answer that carries thresholds. free_ms = until the page answers again. labels = different tags.
"no tagger" is the shape with nothing to save on the server: without the tagger there is no description file to read.
"""
import _web, _web_labels

CLAIM = "Of the up to 100 reads of a selection, only the first asks for the tagger's thresholds, so the server parses the tagger's file once instead of 100 times and sends the thresholds once"
FRONTEND = WRITES = True
S = dict(tags=6, preds=20, sets=2, embeddings=False)
CASES = {"2k": dict(pictures=2000, labels=300, tagger=1, runs=8, **S), "no tagger": dict(pictures=2000, labels=300, tagger=0, runs=6, **S), "2k, 900 labels": dict(pictures=2000, labels=900, tagger=1, runs=6, **S),
         "50k": dict(pictures=50000, labels=600, tagger=1, runs=8, **S)}
METRICS = {"meta": dict(role="claim", unit="", need=20, floor=50), "bytes": dict(role="claim", unit="B", need=2, floor=1e5), "server_ms": dict(role="claim", unit="ms", need=1.2, floor=100), "all_ms": dict(role="claim", unit="ms", need=1.2, floor=50),
           "change_ms": dict(role="claim", unit="ms", need=1.2, floor=100), "event_ms": dict(role="claim", unit="ms", need=1.2, floor=100), "ten_ms": dict(role="claim", unit="ms", need=1.2, floor=30), "one_ms": dict(unit="ms", floor=50), "api": dict(unit="", floor=0)}


def seed(db, rng, case):
    _web.seed(db, case); db.execute("UPDATE tag_prediction SET status='REJECTED' WHERE status='PENDING' AND id % 3 = 0"); _web_labels.keep(db, case["labels"])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "f274.mjs", flags=("--patch=_web_tagger",) if ctx.case["tagger"] else ())
