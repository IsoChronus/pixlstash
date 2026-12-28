"""Does the first save after the bench copied the library wait for that copy to reach the disk? The same request with and without a flush before it."""
import os, time
from _b import digest, server
from u4891 import seed  # noqa: F401
CLAIM = "none, this only checks the bench: the first save of a run may pay for writing the fresh copy of the library to disk"
CASES = {
    "small": dict(pictures=2000, tags=10, faces=0, runs=4, big=100, flush=True),
    "as_before": dict(pictures=100_000, tags=5, faces=0, runs=4, big=800, flush=False),
    "flushed": dict(pictures=100_000, tags=5, faces=0, runs=8, big=800, flush=True),
    "flushed_big": dict(pictures=100_000, tags=5, faces=0, runs=4, big=6000, flush=True),
}
WRITES = True
C, G = dict(role="claim", unit="ms", need=1.5, floor=100), dict(role="guard", unit="ms", floor=100)
METRICS = {"flush": G, "set_add": C, "writer_longest": C, "set_2_add": C, "person_add": C, "pictures_add": C, "leave": G}


def run(ctx):
    big = ctx.case["big"]; step = ctx.case["pictures"] // big; out = {}
    with server(ctx) as (srv, c):
        def one(name, path, **body):
            out[name], r = ctx.once(lambda: c.patch(ctx.api + path, json=body)); assert r.status_code == 200, r.text[:500]
        if ctx.case["flush"]:
            t = time.perf_counter(); os.sync(); out["flush"] = (time.perf_counter() - t) * 1e3
        with ctx.writer_probe(srv) as w: one("set_add", "/picture_sets/1", project_ids=[2])
        out["writer_longest"] = w.longest
        if big < 5000:
            one("set_2_add", "/picture_sets/2", project_ids=[2])
            one("person_add", "/characters/1", project_ids=[3])
            one("pictures_add", "/pictures/project", picture_ids=[1 + k * step for k in range(min(big, 500))], project_id=4, mode="add")
            one("leave", "/picture_sets/1", project_ids=[])
        check = srv.vault.db.run_immediate_read_task(lambda s: digest([tuple(r) for r in s.connection().exec_driver_sql("SELECT picture_id, project_id FROM pictureprojectmember ORDER BY 1, 2")]))
        return {**out, "_check": check}
