"""A full restore reads ids and paths of the pictures in two steps, not whole rows."""
import _areaD as D
CLAIM = "In both steps it read every column of every picture, with the large data used for search. In a made-up library of 8,000 pictures, the second step held 1.2 MiB instead of 71 MiB"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=True, runs=6),
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=True, runs=6),     # 6 runs: each copies a library, a snapshot and 100,000 files
}
METRICS = {
    "frontier_heap": dict(role="claim", unit="MiB", need=10, floor=5), "files_heap": dict(role="claim", unit="MiB", need=2, floor=5),
    "restore_memory": dict(role="claim", unit="MiB", need=1.2, floor=50),       # the whole restore: what the process grows
    "restore": dict(role="guard", unit="ms", floor=1000), "frontier": dict(role="guard", unit="ms", floor=100), "files": dict(role="guard", unit="ms", floor=100),
    "save_longest": dict(role="guard", unit="ms", floor=500),
}


def prepare(ctx):
    import sqlite3
    with ctx.server() as (srv, c):
        files = D.picture_files(ctx, srv); D.touch(files); D.scan(srv)
        import os; os.unlink(files[9]); os.unlink(files[10])                     # two pictures whose file is gone
        r = c.post(ctx.api + "/snapshots", json={"label": "before"}); assert r.status_code == 201, r.text
    db = sqlite3.connect(ctx.vault_file()); db.execute("UPDATE picture SET description='changed', score=5, metadata_hash=NULL WHERE id % 2 = 0"); db.commit(); db.close()


def run(ctx):
    import os
    from pixlstash.db_models.picture_likeness import PictureLikenessFrontier as F
    with ctx.server() as (srv, c):
        snap = [s for s in c.get(ctx.api + "/snapshots").json() if s["label"] == "before"][0]["id"]; rs, v = srv.vault.restore_service, srv.vault
        with D.saves(srv) as w, ctx.peak() as p:
            ms, r = ctx.once(lambda: c.post(f"{ctx.api}/snapshots/{snap}/restore", json={})); assert r.status_code == 200, r.text
        report = r.json(); path = os.path.join(v.image_root, rs._get_snapshot_or_raise(snap).relative_path)
        find = lambda: rs._find_missing_file_ids(path, v.image_root); ensure = lambda: v.db.run_task(F.ensure_all)
        ensure(); files, frontier = ctx.time(find, n=3), ctx.time(ensure, n=3)
        with ctx.pyheap() as a: found = find()
        with ctx.pyheap() as b: ensure()
        return {"frontier_heap": b.mib, "files_heap": a.mib, "restore_memory": p.mib, "restore": ms, "frontier": frontier, "files": files, "save_longest": w.longest,
                "_check": [report, found, D.digest(D.rows(ctx, "SELECT id, file_path, description, score, deleted FROM picture ORDER BY id")), D.rows(ctx, "SELECT count(*), sum(j_max) FROM picturelikenessfrontier"), D.rows(ctx, "SELECT count(*) FROM tag")]}
