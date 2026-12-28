"""Scan of a reference folder that writes tag files: what a save waits while the scan reads its settings and all tags."""
import _areaD as D
CLAIM = "Each folder scan read its settings and tags in the queue that saves changes, so every rating, tag and import had to wait; people with large folders that write tag files notice it most"
CASES = {
    "small": dict(pictures=2000, tags=20, faces=0, embeddings=False, runs=6, n=3, sync=1),
    "large": dict(pictures=100_000, tags=20, faces=0, embeddings=False, runs=6, n=1, sync=1),  # 6 runs: a run is 4 scans of 300,000 files
    # Worst shape: a folder that writes no tag files. The scan then reads only its settings.
    "no_sync": dict(pictures=30_000, tags=20, faces=0, embeddings=False, runs=6, n=1, sync=0),
}
METRICS = {
    "save_blocked": dict(role="claim", unit="ms", need=1.3, floor=100),
    "save_longest": dict(role="guard", unit="ms", floor=50), "scan": dict(role="guard", unit="ms", floor=200), "scan_cpu": dict(role="guard", unit="ms", floor=200),
}
SUFFIX = ("_tags.txt", "_description.txt")


def seed(db, rng, case):
    D.as_reference_folder(db, 100, *(SUFFIX if case["sync"] else ()), sync=case["sync"])
    if case["sync"]:  # caption files that an earlier scan has read already
        db.execute("UPDATE picture SET tags_file=replace(file_path,'.jpg',?), description_file=replace(file_path,'.jpg',?), tags_file_mtime=?, description_file_mtime=?", (*SUFFIX, D.OLD, D.OLD))


def prepare(ctx):
    with ctx.server() as (srv, _):
        for f in ("file_path", "tags_file", "description_file"):
            D.touch(p for (p,) in D.rows(ctx, f"SELECT {f} FROM picture WHERE {f} IS NOT NULL"))
        D.scan(srv, 1)


def run(ctx):
    with ctx.server() as (srv, _): return D.scan_metrics(ctx, srv, 1, n=ctx.case["n"])
