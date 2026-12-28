"""A video in a watch folder is hashed and copied in pieces, not read whole into memory."""
import _areaD as D
CLAIM = "importing a large video from a watch folder needs a few MiB of memory instead of the size of the video"
WRITES = True
SIZE = dict(pictures=200, tags=5, faces=0, embeddings=False)
CASES = {"video_1g": dict(**SIZE, mib=1024, runs=6), "video_20m": dict(**SIZE, mib=20, runs=8), "photos": dict(**SIZE, mib=0, runs=8)}
METRICS = {"peak": dict(role="claim", unit="mib", need=2, floor=20), "seconds": dict(role="guard", unit="ms", floor=200)}


def seed(db, rng, case): D.watch_folder(db)


def prepare(ctx):
    import os
    os.makedirs(ctx.lib + "/watched", exist_ok=True); src = ctx.lib + "/src"; os.makedirs(src, exist_ok=True)
    if not ctx.case["mib"]: D.photos(src, 12, 4000, 3000); return
    import cv2, numpy as np
    path = src + "/clip.mp4"; w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 10, (640, 480))
    for k in range(20): w.write(D.photo(640, 480, k))
    w.release()
    # Filled up to its size with a box that players skip.
    fill = ctx.case["mib"] * 2**20 - os.path.getsize(path); part = np.random.default_rng(1).bytes(2**20)
    with open(path, "ab") as h:
        h.write((1).to_bytes(4, "big") + b"free" + fill.to_bytes(8, "big")); left = fill - 16
        while left: b = part[:left]; h.write(b); left -= len(b)
    os.utime(path, (D.OLD, D.OLD))


def run(ctx):
    import glob, os, shutil, time
    from pixlstash.tasks.watch_folder_import_task import WatchFolderImportTask as T
    os.sync(); src = sorted(glob.glob(ctx.lib + "/src/*"))
    with ctx.server(keep=("WATCH_FOLDERS",)) as (srv, c):
        f = D.watch_finder(srv); srv.vault._work_planner.stop(); folder = D.watched(srv)
        for p in src: shutil.copy2(p, folder); 
        os.sync(); time.sleep(.5)
        def one():
            t = None; end = time.monotonic() + 60
            while t is None and time.monotonic() < end:
                t = f.find_task()
                if t is None: time.sleep(.2)
            assert isinstance(t, T), t; return t
        t = one()
        with ctx.peak() as p: ms, r = ctx.once(t._run_task)
        rows = D.rows(ctx, "SELECT original_file_name, width, height, format, size_bytes, pixel_sha, CASE WHEN format = 'MP4' THEN created_at > '2026-01-01' ELSE created_at END, import_source_folder IS NOT NULL FROM picture WHERE id > 200 ORDER BY original_file_name")
        assert len(rows) == len(src), (rows, r)
        copies = [os.path.getsize(q) for q in D.picture_files(ctx, srv) if os.path.basename(q) and os.path.exists(q)][-len(src):]
    ctx.notes["rows"] = rows
    return {"peak": p.mib, "seconds": ms, "_check": [rows, copies]}
