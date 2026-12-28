"""Library scan every five minutes: the age of a file is read only when no picture row holds it."""
import _areaD as D
CLAIM = "The scan read the age of every picture file; now it reads the age of files that are not in the library yet only"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, n=3),
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=10, n=1),
    # Worst shape: nearly every file is new and still being copied in, so every age is read as before.
    "all_new": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, n=1, new=50_000),
}
METRICS = {
    "scan": dict(role="claim", unit="ms", need=1.2, floor=200), "scan_cpu": dict(role="claim", unit="ms", need=1.2, floor=200),
    "ages_read": dict(role="claim", unit="files", need=2, floor=1000),
    "save_longest": dict(role="guard", unit="ms", floor=50), "save_blocked": dict(role="guard", unit="ms", floor=50),
}


def new_files(srv, case):
    import os
    return [os.path.join(srv.vault.image_root, "incoming", f"d{i // 500:04}", f"new_{i:07}.jpg") for i in range(case.get("new", 0))]


def prepare(ctx):
    with ctx.server() as (srv, _):
        D.touch(D.picture_files(ctx, srv)); D.touch(new_files(srv, ctx.case), when=None); D.scan(srv)


def run(ctx):
    import os
    from pixlstash.tasks import reference_folder_scan_task as task
    with ctx.server() as (srv, _):
        for p in new_files(srv, ctx.case): os.utime(p)
        out = D.scan_metrics(ctx, srv, n=ctx.case["n"])
        with D.counted(task, "_last_write") as c: D.scan(srv)
        out["ages_read"] = c.n
    return out
