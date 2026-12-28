"""Watch folder: an imported picture keeps the full hash of its file, so the same file coming again needs no read of the library copy."""
import _areaD as D
CLAIM = "A watch-folder import now stores the full hash. If the same file arrives again, PixlStash need not read the library's copy to compare"
WRITES = True
SIZE = dict(tags=5, faces=0, embeddings=False)
CASES = {
    "small": dict(pictures=2000, **SIZE, files=30, w=4000, h=3000, runs=6),
    "large": dict(pictures=100_000, **SIZE, files=150, w=4000, h=3000, runs=10),
    # Worst shape: many small files, where one more look at each new file costs most and a read of the copy costs least.
    "tiny": dict(pictures=2000, **SIZE, files=1500, w=160, h=120, runs=6),
}
METRICS = {
    "again_read": dict(role="claim", unit="MiB", need=1.8, floor=10), "again": dict(role="claim", unit="ms", need=1.2, floor=100),
    "first": dict(role="guard", unit="ms", floor=200), "third": dict(role="guard", unit="ms", floor=100), "third_read": dict(role="guard", unit="MiB", floor=10),
}


def seed(db, rng, case): D.watch_folder(db)


def prepare(ctx): D.photos(ctx.lib + "/watched", ctx.case["files"], ctx.case["w"], ctx.case["h"])


def run(ctx):
    import os, time
    read = lambda: int(open("/proc/self/io").read().split("rchar: ")[1].split()[0]) / 2**20
    with ctx.server(keep=("WATCH_FOLDERS",)) as (srv, c):
        srv.vault._work_planner.stop(); at = D.last_id(ctx); f = D.watch_finder(srv)
        def one_pass():
            """Offer every file of the folder and import it, as after a restart of the server: (ms, MiB read)."""
            f._dispatched_stats.clear(); f._pending_stats.clear()
            f._last_check_at = None; assert f.find_task() is None
            for k, (sig, seen) in list(f._pending_stats.items()): f._pending_stats[k] = (sig, seen - 5)
            f._last_check_at = None; task = f.find_task(); assert task is not None and len(task._candidate_files) == ctx.case["files"]
            r0 = read(); ms, _ = ctx.once(task._run_task); return ms, read() - r0
        first, _ = one_pass(); state = D.imported(ctx, at)
        again, again_read = one_pass(); third, third_read = one_pass()
        assert D.imported(ctx, at) == state
        # A library copy that was changed by another program since: the old file is new again and must be imported.
        path, name = D.rows(ctx, f"SELECT file_path, original_file_name FROM picture WHERE id > {at} ORDER BY original_file_name LIMIT 1")[0]
        q = os.path.join(srv.vault.image_root, path); data = bytearray(open(q, "rb").read()); data[len(data) // 2] ^= 1; time.sleep(.02); open(q, "r+b").write(data)
        one_pass(); copies = len(D.pictures_named(ctx, name))
        stored = D.rows(ctx, f"SELECT count(*), count(full_sha) FROM picture WHERE id > {at}")
        return {"again_read": again_read, "again": again, "third": third, "third_read": third_read, "first": first,
                "_check": {"rows": D.digest(state), "copies": copies, "stored": stored[0][0]}}
