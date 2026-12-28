"""Library scan every five minutes: the check that each picture's stored path lies inside the library folder."""
import _areaD as D
CLAIM = "Each library scan used a slow check for every picture's path; now most pictures pass a quick check"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, n=3),
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=10, n=1),
    # Worst shape: half of the rows point outside the library folder, so they need both checks.
    "outside": dict(pictures=30_000, tags=5, faces=0, embeddings=False, runs=6, n=1, outside=1),
}
METRICS = {
    "scan": dict(role="claim", unit="ms", need=1.2, floor=200), "scan_cpu": dict(role="claim", unit="ms", need=1.2, floor=200),
    "save_longest": dict(role="guard", unit="ms", floor=50), "save_blocked": dict(role="guard", unit="ms", floor=50),
}


def seed(db, rng, case):
    if case.get("outside"): db.execute("UPDATE picture SET file_path='/srv/elsewhere/' || file_path WHERE id % 2 = 0")


def prepare(ctx):
    with ctx.server() as (srv, _):
        D.touch(D.picture_files(ctx, srv)); D.scan(srv)


def run(ctx):
    with ctx.server() as (srv, _): return D.scan_metrics(ctx, srv, n=ctx.case["n"])
