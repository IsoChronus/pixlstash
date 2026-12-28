"""Folder scans, and the hourly check for missing files. A scan runs again and again while the server is up."""
import os, shutil, time
from _areaD import OLD, as_reference_folder, picture_files, ref_dir, rows, saves, scan, touch, write_photo, photo, LIB
from _c import digest

CLAIM = "A folder scan and the check for missing files load only the few values they use, not large blocks of search data. (No figures.)"
C, G = dict(role="claim", unit="ms", need=1.2, floor=50), dict(role="guard", unit="ms", floor=20)
METRICS = {"scan": C, "peak_mib": dict(role="claim", unit="MiB", need=1.2, floor=20), "missing_files_pass": C,
           "save_longest": {**G, "floor": 50}, "scan_with_changes": {**G, "floor": 100}}
CASES = {
    # Small, and with real changes on disk: a file moved, deleted, replaced, a new one, and tag and caption files beside pictures.
    "small": dict(pictures=2000, ref=True, changes=True, runs=6),
    "root": dict(pictures=100000, ref=False, runs=8),
    "folder": dict(pictures=100000, ref=True, runs=8),
    # Worst for the claim: rows without embeddings, so the columns that are left out are small.
    "light": dict(pictures=100000, embeddings=False, faces=0, tags=5, ref=False, runs=6),
}


def seed(db, rng, c):
    from _c import settled
    settled(db)
    if c["ref"]: as_reference_folder(db, 500, tags_suffix=".txt", desc_suffix=".caption", sync=0)


def prepare(ctx):
    with ctx.server() as (srv, _): touch(picture_files(ctx, srv))


def missing_pass(srv):
    """One whole pass of the check: every batch it asks for, and the look at the files."""
    from pixlstash.tasks.missing_file_purge_finder import MissingFilePurgeFinder
    f = MissingFilePurgeFinder(srv.vault.db); n = 0
    while (t := f.find_task()) is not None:
        r = t._run_task(); n += len(t._pictures); assert not r["purged"], r
    return n


def changed(ctx, srv):
    """A scan that finds moved, deleted, replaced and new files and sidecar files, in a subfolder of this run's own."""
    top = os.path.join(ref_dir(LIB(srv)), f"run{time.time_ns()}"); a, b = f"{top}/a", f"{top}/b"
    for k in range(40): write_photo(f"{a}/p{k:02}.jpg", photo(320, 240, k))
    first = scan(srv, 1)
    os.makedirs(b)
    for k in range(10): os.rename(f"{a}/p{k:02}.jpg", f"{b}/moved{k:02}.jpg")
    for k in range(10, 16): os.remove(f"{a}/p{k:02}.jpg")
    for k in range(16, 20): write_photo(f"{a}/p{k:02}.jpg", photo(400, 300, 100 + k)); os.utime(f"{a}/p{k:02}.jpg", (OLD + 5, OLD + 5))
    for k in range(20, 24): touch([f"{a}/p{k:02}.txt"], data=b"red dress, long hair"); touch([f"{a}/p{k:02}.caption"], data="Ein Bild für den Test".encode())
    write_photo(f"{b}/new.jpg", photo(320, 240, 77))
    ms, second = ctx.once(lambda: scan(srv, 1)); third = scan(srv, 1)
    state = [(p.replace(top, ""), *r) for p, *r in rows(ctx, f"SELECT p.file_path, p.deleted, p.vanished_at IS NULL, p.size_bytes, p.pixel_sha, p.description, replace(p.tags_file,'{top}',''), p.tags_file_mtime, replace(p.description_file,'{top}',''), p.description_file_mtime, (SELECT group_concat(tag) FROM (SELECT tag FROM tag WHERE picture_id=p.id ORDER BY tag)) FROM picture p WHERE p.file_path LIKE '{top}/%' ORDER BY p.file_path")]
    n = lambda r: {k: v for k, v in r.items() if v and isinstance(v, (int, bool))}
    shutil.rmtree(top); scan(srv, 1)
    return ms, [n(first), n(second), n(third), len(state), sum(r[1] for r in state), digest(state)]


def run(ctx):
    c, out = ctx.case, {}; folder = 1 if c["ref"] else None
    with ctx.server() as (srv, _):
        first = scan(srv, folder)
        out["scan"] = ctx.time(lambda: scan(srv, folder), n=3, warm=0)
        with ctx.peak() as p: scan(srv, folder)
        out["peak_mib"] = p.mib
        with saves(srv) as w: last = scan(srv, folder)
        out["save_longest"] = w.longest
        n = missing_pass(srv); out["missing_files_pass"] = ctx.time(lambda: missing_pass(srv), n=3, warm=0)
        num = lambda r: {k: v for k, v in r.items() if v and isinstance(v, (int, bool))}
        out["_check"] = [num(first), num(last), n, digest(rows(ctx, "SELECT id, file_path, deleted, pixel_sha, size_bytes FROM picture WHERE file_path LIKE '%bench_%' ORDER BY id"))]
        if c.get("changes"): out["scan_with_changes"], more = changed(ctx, srv); out["_check"] += [more]
    return out
