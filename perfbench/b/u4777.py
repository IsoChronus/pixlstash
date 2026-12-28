"""Stepping quickly through the lightbox: how soon the side panel shows the picture on which the user stops.

A picture is opened, then ArrowRight is pressed 15 times (every 80 ms, or every 33 ms as a held key does), three walks per run. info_ms = from the
last key to the last change painted in the side panel; reads_ms = the last picture's own five reads (faces, detections, metadata, recipe, text), from the first
question to the last answer; old_* = answers for the passed pictures that still arrived in full. Guards: one single step, a step back, the first open, the picture itself.
The panel's text must be equal on every picture on which the walk stops, after a quick there and back, after a tag from another window, and after close and open.
"""
import _web

CLAIM = "The reads of passed pictures are cancelled, so the panel of the picture on which the user stops is filled sooner"
FRONTEND = True
WRITES = True
S = dict(faces=0, tags=6, sets=2, embeddings=False, pictures=2000, steps=15, every=80)
CASES = {"2k, this machine": dict(latency=0, mbit=0, runs=6, **S), "2k, home network": dict(latency=10, mbit=100, runs=6, **S), "2k, far away": dict(latency=60, mbit=20, runs=6, **S),
         "2k, far away, key held": dict(latency=60, mbit=20, runs=6, **{**S, "every": 33, "steps": 20}), "100k, this machine": dict(latency=0, mbit=0, runs=8, **{**S, "pictures": 100000})}
METRICS = {"info_ms": dict(role="claim", unit="ms", need=1.2, floor=50), "reads_ms": dict(role="claim", unit="ms", need=1.2, floor=50), "old_reads": dict(role="claim", unit="", need=1.5, floor=10),
           "old_bytes": dict(role="claim", unit="B", need=1.5, floor=20000), "server_ms": dict(role="claim", unit="ms", need=1.1, floor=100), "shown_ms": dict(unit="ms", floor=50), "one_ms": dict(unit="ms", floor=50),
           "one_shown_ms": dict(unit="ms", floor=50), "back_ms": dict(unit="ms", floor=50), "open_ms": dict(unit="ms", floor=100)}


def seed(db, rng, case):
    import _b
    _web.seed(db, case, stacks_every=0); n = case["pictures"]
    _b.put(db, "face", ("picture_id", "frame_index", "face_index", "bbox"), [(p, 0, k, f"[{100 + 300 * k}, 120, {300 + 300 * k}, 420]") for p in range(n - 120, n + 1) for k in range(2)])


def prepare(ctx):
    n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n, n - 3 * ctx.case["steps"] - 30, -1))


def run(ctx): return _web.web(ctx, "u4777.mjs")
