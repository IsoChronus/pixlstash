"""#4901: the first update of the smart sets, with the fresh copy of the library on disk before it."""
import os
import u4901 as first
from _b import digest, server
from u4901 import members, seed  # noqa: F401
CLAIM = "none, the first update is a guard"
CASES = {"small": dict(first.CASES["small"], runs=4), "claimed": dict(first.CASES["claimed"], runs=6), "large": dict(first.CASES["large"], runs=6)}
WRITES = True
METRICS = {"refresh_first": dict(role="guard", unit="ms", floor=200), "refresh_steady": dict(role="claim", unit="ms", need=1.2, floor=50)}


def run(ctx):
    from pixlstash.utils.service.smart_set_refresher import refresh_smart_sets
    os.sync()
    with server(ctx) as (srv, c):
        out = {"refresh_first": ctx.once(lambda: refresh_smart_sets(srv))[0], "refresh_steady": ctx.time(lambda: refresh_smart_sets(srv), n=3)}
        return {**out, "_check": {"members": digest(srv.vault.db.run_immediate_read_task(members))}}
