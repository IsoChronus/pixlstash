"""Tag changes that arrive 2.3 s apart (a tagger run's batches) while the grid's side panel shows the view's statistics.

Reached by: the side panel open, nothing selected, a tagger run, an agent or a second window that tags pictures. open = the
sections Co-occurrences and Tag confidence are open too (closed is the default). beside = the user scrolls to pictures not seen
yet during the tag changes. again = a click on Look again during a pass: the PR makes it wait for the pass that is out.
view = a click on a set during a pass. final_ms = from the last tag change to the last paint of the panel (2 s of it is the
panel's own wait). most = the statistics reads that were out at the same time.
"""
import _web, _web_labels

CLAIM = "The statistics panel runs one refresh at a time and one more after it, so tag changes no longer pile up work on the server; it ends on the same numbers"
FRONTEND = WRITES = True
S = dict(tags=6, preds=6, sets=2, embeddings=False, labels=600)
CASES = {"2k": dict(pictures=2000, open=0, runs=6, **S), "100k": dict(pictures=100000, open=0, runs=8, **S), "100k, sections open": dict(pictures=100000, open=1, runs=8, **S), "2k, sections open": dict(pictures=2000, open=1, runs=6, **S)}
METRICS = {"reads": dict(role="claim", unit="", need=1.2, floor=2), "most": dict(role="claim", unit="", need=1.2, floor=1), "server_ms": dict(role="claim", unit="ms", need=1.2, floor=500),
           "final_ms": dict(role="claim", unit="ms", need=1.2, floor=300), "beside_ms": dict(role="claim", unit="ms", need=1.2, floor=50),
           "one_ms": dict(unit="ms", floor=200), "again_ms": dict(unit="ms", floor=300), "view_ms": dict(unit="ms", floor=200)}


def seed(db, rng, case): _web.seed(db, case); _web_labels.keep(db, case["labels"])
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "f276.mjs", flags=("--patch=_web_tagger",))
