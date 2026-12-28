"""A tag event about one picture of a large selection, while the grid's side panel shows that selection.

Reached by: a tagger run, a second window or an agent that tags pictures while the user has many selected. Far = the picture is
past the first 100, near = among them (develop and the PR do the same there). beside = the user scrolls during such an event.
free_ms = the time from the event until the page answers again. labels = different tags in the library.
"""
import _web, _web_labels

CLAIM = "With 1,000 pictures selected, a tag event about a picture past the first 100 sends 2 requests instead of 102; up to 100 selected nothing changes"
FRONTEND = WRITES = True
S = dict(tags=6, preds=20, sets=2, embeddings=False)
CASES = {"2k": dict(pictures=2000, labels=300, events=3, runs=6, **S), "2k, 900 labels": dict(pictures=2000, labels=900, events=1, runs=6, **S), "50k": dict(pictures=50000, labels=600, events=2, runs=8, **S)}
METRICS = {"far_api": dict(role="claim", unit="", need=10, floor=50), "far_bytes": dict(role="claim", unit="B", need=2, floor=1e5), "far_server_ms": dict(role="claim", unit="ms", need=1.2, floor=100),
           "far_free_ms": dict(role="claim", unit="ms", need=1.2, floor=100), "beside_ms": dict(role="claim", unit="ms", need=1.2, floor=50),
           "near_api": dict(unit="", floor=0), "near_free_ms": dict(unit="ms", floor=300), "few_api": dict(unit="", floor=0), "few_free_ms": dict(unit="ms", floor=150), "select_ms": dict(unit="ms", floor=300)}


def seed(db, rng, case):
    _web.seed(db, case); db.execute("UPDATE tag_prediction SET status='REJECTED' WHERE status='PENDING' AND id % 3 = 0"); _web_labels.keep(db, case["labels"])


def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "f683.mjs", flags=("--patch=_web_tagger",))
