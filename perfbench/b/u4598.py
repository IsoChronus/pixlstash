"""Library scan every five minutes: what a rating or an import waits while the scan reads the pictures it knows."""
import _areaD as D
CLAIM = "During a scan new ratings, tags and imports had to wait while it read the list of known pictures (several seconds in a library of a few hundred thousand pictures); now it reads this list without making them wait"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6, n=3),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=10, n=1),
    # Worst shape: many rows in the list of deleted files, and pictures that carry long texts and vectors.
    "deleted": dict(pictures=30_000, tags=5, faces=0, runs=6, n=1, ledger=300_000),
}
METRICS = {
    "save_longest": dict(role="claim", unit="ms", need=3, floor=100), "save_blocked": dict(role="claim", unit="ms", need=3, floor=100),
    "scan": dict(role="guard", unit="ms", floor=200), "scan_cpu": dict(role="guard", unit="ms", floor=200), "memory": dict(role="guard", unit="MiB", floor=20),
}


def seed(db, rng, case):
    if case.get("ledger"):
        db.executemany("INSERT INTO deleted_file_log(path_sha, deleted_at) VALUES(?,?)", ((rng.bytes(32).hex(), "2024-05-01 08:00:00") for _ in range(case["ledger"])))


def prepare(ctx):
    with ctx.server() as (srv, _):
        D.touch(D.picture_files(ctx, srv)); D.scan(srv)


def run(ctx):
    with ctx.server() as (srv, _): return D.scan_metrics(ctx, srv, n=ctx.case["n"], memory=True)
