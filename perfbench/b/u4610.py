"""Import: the first thumbnail of a new picture is written without waiting for the drive (fsync)."""
import _areaD as D
CLAIM = "The import no longer waits for the drive after each thumbnail. On one test drive, the wait was about 24 seconds per thousand pictures"
WRITES = True
SIZE = dict(tags=5, faces=0, embeddings=False)
CASES = {
    "small": dict(pictures=2000, **SIZE, files=60, w=1600, h=1200, runs=6),
    "large": dict(pictures=100_000, **SIZE, files=300, w=1600, h=1200, runs=10),
    # Worst shape: big photos, where decoding takes the time and one short wait per file is the smallest share.
    "big_photos": dict(pictures=2000, **SIZE, files=40, w=6000, h=4000, runs=6),
}
METRICS = {
    "import_per_1000": dict(role="claim", unit="ms", need=1.2, floor=1000),
    "fsyncs": dict(role="claim", unit="calls", need=2, floor=20),
    "fsync_share": dict(role="guard", unit="ms", floor=1000),  # what the waits themselves cost per 1000 pictures on this disk
    "save_longest": dict(role="guard", unit="ms", floor=50), "save_blocked": dict(role="guard", unit="ms", floor=100),
    "rebuild_fsyncs": dict(role="guard", unit="calls", floor=1),
}


def prepare(ctx): D.photos(ctx.lib + "/src", ctx.case["files"] + 10, ctx.case["w"], ctx.case["h"])


def run(ctx):
    import glob, os
    from pixlstash.utils.image_processing.image_utils import ImageUtils
    src = sorted(glob.glob(ctx.lib + "/src/*.jpg")); n = ctx.case["files"]; real = os.fsync; spent = []
    def timed(fd): t = D.now(); real(fd); spent.append(D.now() - t)
    with ctx.server() as (srv, c):
        D.drop_in(srv, c, src[n:]); at = D.last_id(ctx)      # the first import also loads modules
        os.fsync = timed
        try:
            with D.saves(srv) as w: r = D.drop_in(srv, c, src[:n])
        finally: os.fsync = real
        out = {"import_per_1000": r.seconds * 1e6 / n, "fsyncs": len(spent), "fsync_share": sum(spent) * 1e6 / n, "save_longest": w.longest, "save_blocked": w.blocked}
        rows = D.imported(ctx, at); one = D.rows(ctx, f"SELECT id, file_path FROM picture WHERE id > {at} ORDER BY original_file_name")
        thumbs = [D.hashlib.sha256(open(ImageUtils.get_thumbnail_path(srv.vault.image_root, p), "rb").read()).hexdigest()[:12] for _, p in one]
        spent.clear(); os.fsync = timed   # a thumbnail that is rebuilt for a picture already on disk must still be safe
        try: ImageUtils.write_thumbnail_bytes(srv.vault.image_root, one[0][1], b"RIFF0000WEBP")
        finally: os.fsync = real
        out["rebuild_fsyncs"] = len(spent)
    out["_check"] = {"rows": rows, "thumbs": thumbs}
    return out
