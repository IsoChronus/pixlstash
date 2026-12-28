"""#4873: the page of 25 groups that the app sends, twice, with the fresh copy of the library on disk before it."""
import os
import u4873 as first
from _b import digest, server
from u4873 import prepare, seed  # noqa: F401
CLAIM = "none, the page of 25 groups is a guard"
CASES = {"small": dict(first.CASES["small"], runs=4), "claimed": dict(first.CASES["claimed"], runs=6)}
WRITES = True
G = dict(role="guard", unit="ms", floor=100)
METRICS = {"page_25": G, "page_25_next": G}


def run(ctx):
    os.sync()
    with server(ctx) as (srv, c):
        out, seen = {}, []
        for k in METRICS:
            out[k], r = ctx.once(lambda: c.post(ctx.api + "/dedup/auto-stack", json=dict(dry_run=False, limit=25))); assert r.status_code == 200, r.text[:500]; seen.append(r.json()["groups"])
        return {**out, "_check": digest(seen)}
