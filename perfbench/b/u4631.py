"""Older libraries: opening a picture moves its old thumbnail, and that move started a scan of the whole library."""
import _areaD as D
CLAIM = "PixlStash saw that move as a change and scanned the whole library folder, but found nothing to do. It now ignores these thumbnail files"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, settle=4),
    # An owner who scrolls through an old library: three groups of thumbnails, each long enough after the last scan. One run takes about 40 s.
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=10, settle=9),
}
METRICS = {
    "scans": dict(role="claim", unit="scans", need=2, floor=2), "cpu": dict(role="claim", unit="ms", need=1.2, floor=200),
    "thumbnails": dict(role="guard", unit="ms", floor=50),            # reading the thumbnails that have to move
    "renamed_seen": dict(role="guard", unit="ms", floor=1000),        # a picture renamed in the same folder must still start a scan; time until that scan has ended
}
GROUPS, EACH = 3, 12


def prepare(ctx):
    from PIL import Image
    with ctx.server() as (srv, _):
        files = D.picture_files(ctx, srv); D.touch(files)
        for p in files[:GROUPS * EACH]: Image.fromarray(D.photo(256, 384, 1)).save(p.rsplit(".", 1)[0] + "_thumb.webp")
        D.scan(srv)


def run(ctx):
    import os, time
    from pixlstash.tasks.reference_folder_scan_task import ReferenceFolderScanTask as T
    ids = [r[0] for r in D.rows(ctx, "SELECT id FROM picture ORDER BY id")]
    ended = []; real = T._run_task
    def f(self): r = real(self); ended.append(time.perf_counter()); return r
    T._run_task = f
    # The driver's copy gives each file a new date; a thumbnail older than its picture would be thrown away instead of moved.
    for i in range(1, GROUPS * EACH + 1): os.utime(os.path.join(os.path.dirname(ctx.vault_file()), f"bench_{i:07}.jpg"), (D.OLD, D.OLD))
    with ctx.server(keep=("REFERENCE_FOLDER_SCAN",)) as (srv, c):
        D.wait_for(lambda: ended, limit=300); time.sleep(3); n0, c0, ms = len(ended), time.process_time(), 0.0
        files = [os.path.join(srv.vault.image_root, p) for (p,) in D.rows(ctx, "SELECT file_path FROM picture ORDER BY id")]
        for g in range(GROUPS):
            def read():
                for i in ids[g * EACH:(g + 1) * EACH]:
                    r = c.get(f"{ctx.api}/pictures/thumbnails/{i}.webp"); assert r.status_code == 200, (r.status_code, r.text[:200])
            ms += ctx.once(read)[0]; time.sleep(ctx.case["settle"])
        cpu, scans = (time.process_time() - c0) * 1e3, len(ended) - n0
        moved = sum(not os.path.exists(p.rsplit(".", 1)[0] + "_thumb.webp") for p in files[:GROUPS * EACH])
        kept = len(D.rows(ctx, "SELECT 1 FROM picture WHERE deleted = 0"))
        n1, old = len(ended), files[100]; os.rename(old, old.replace("bench_", "renamed_"))
        # Until the scan that the rename must start has ended. The files are empty, so what that scan makes of the renamed one is not compared.
        seen = D.wait_for(lambda: len(ended) > n1, limit=180) * 1e3
        return {"scans": scans, "cpu": cpu, "thumbnails": ms, "renamed_seen": seen,
                "_check": [moved, kept]}
