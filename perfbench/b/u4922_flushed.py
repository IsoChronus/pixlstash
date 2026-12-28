"""#4922: a person joins and leaves a project, with the fresh copy of the library on disk before it."""
import os
import u4922 as first
from _b import digest, server
from u4922 import members, seed  # noqa: F401
CLAIM = "none, joining and leaving a project are guards"
CASES = {"small": dict(first.CASES["small"], runs=4), "large": dict(first.CASES["large"], runs=6)}
WRITES = True
G = dict(role="guard", unit="ms", floor=100)
METRICS = {"join_project": G, "leave_project": G}


def run(ctx):
    os.sync(); out = {"_check": {}}
    with server(ctx) as (srv, c):
        for name, ids in (("join_project", [2]), ("leave_project", [])):
            out[name], a = ctx.once(lambda: c.patch(ctx.api + "/characters/1", json={"project_ids": ids})); assert a.status_code == 200, a.text
            out["_check"][name] = digest(sorted(srv.vault.db.run_immediate_read_task(members)))
        return out
