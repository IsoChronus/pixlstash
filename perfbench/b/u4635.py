"""Scan of a reference folder with caption sync off (the default): the search for caption files beside each picture."""
import _areaD as D
CLAIM = "A scan looked for ten possible caption files for each picture, although most folders hold none; now it lists each folder once and looks only for caption files that are there"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, n=3, per_dir=100),
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=10, n=1, per_dir=100),
    # Worst shapes: every picture has a caption file, all in one folder; and one picture per folder, so that a listing serves one picture only.
    "captions": dict(pictures=50_000, tags=5, faces=0, embeddings=False, runs=6, n=1, per_dir=0, captions=1),
    "tiny_dirs": dict(pictures=30_000, tags=5, faces=0, embeddings=False, runs=6, n=1, per_dir=1),
}
METRICS = {
    "scan": dict(role="claim", unit="ms", need=1.2, floor=200), "scan_cpu": dict(role="claim", unit="ms", need=1.2, floor=200),
    "lookups": dict(role="claim", unit="lookups", need=2, floor=1000),
    "save_longest": dict(role="guard", unit="ms", floor=50), "save_blocked": dict(role="guard", unit="ms", floor=50),
}


def seed(db, rng, case):
    D.as_reference_folder(db, case["per_dir"])
    if case.get("captions"): db.execute("UPDATE picture SET tags_file=replace(file_path,'.jpg','.txt'), tags_file_mtime=?", (D.OLD,))


def prepare(ctx):
    with ctx.server() as (srv, _):
        for f in ("file_path", "tags_file"):
            D.touch((p for (p,) in D.rows(ctx, f"SELECT {f} FROM picture WHERE {f} IS NOT NULL")), data=b"" if f == "file_path" else b"red hair, blue sky, tree, river")
        D.scan(srv, 1)


def run(ctx):
    import os
    with ctx.server() as (srv, _):
        out = D.scan_metrics(ctx, srv, 1, n=ctx.case["n"])
        from pixlstash.utils import caption_file_utils as cap
        import types
        n = [0]
        class P(types.ModuleType):
            def __getattr__(self, k): return getattr(os.path, k)
        class O(types.ModuleType):
            def __getattr__(self, k): return getattr(os, k)
        path, osm = P("path"), O("os"); osm.path = path
        def isfile(p): n[0] += 1; return os.path.isfile(p)
        path.isfile = isfile; cap.os = osm
        try: D.scan(srv, 1)
        finally: cap.os = os
        out["lookups"] = n[0]
    return out
