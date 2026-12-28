"""A thumbnail that is made again (after a turn, or when it is missing) decodes a large JPEG at a reduced size, as the import does."""
import _areaD as D
CLAIM = "making the thumbnail of a large JPEG again takes less than half the time"
WRITES = True
SIZE = dict(pictures=200, tags=5, faces=0, embeddings=False, runs=10)
CASES = {"jpg_12mp": dict(**SIZE, w=4000, h=3000, ext="jpg"), "jpg_1mp": dict(**SIZE, w=1216, h=832, ext="jpg"), "png_12mp": dict(**SIZE, w=4000, h=3000, ext="png")}
METRICS = {"missing": dict(role="claim", unit="ms", need=1.1, floor=5), "after_turn": dict(role="claim", unit="ms", need=1.1, floor=5), "peak": dict(role="guard", unit="mib", floor=10)}


def prepare(ctx): D.photos(ctx.lib + "/src", 6, ctx.case["w"], ctx.case["h"], ctx.case["ext"])


def run(ctx):
    import glob, io, os, statistics
    from PIL import Image
    from pixlstash.utils.image_processing.image_utils import ImageUtils
    os.sync(); src = sorted(glob.glob(ctx.lib + "/src/*"))
    with ctx.server() as (srv, c):
        D.drop_in(srv, c, src); got = D.rows(ctx, "SELECT id, file_path FROM picture WHERE original_file_name LIKE 'photo_%' ORDER BY original_file_name"); assert len(got) == 6, got
        root = srv.vault.image_root; seen = []
        def get(i):
            q = c.get(f"{ctx.api}/pictures/thumbnails/{i}.webp"); assert q.status_code == 200, q.text; return q.content
        def again(i, path):
            os.remove(ImageUtils.find_thumbnail(root, path)); ms, b = ctx.once(lambda: get(i)); seen.append(Image.open(io.BytesIO(b)).size); return ms
        again(*got[0])  # first use
        missing = statistics.median(again(*g) for g in got for _ in range(2))
        turned = []
        for i, path in got:
            q = c.post(ctx.api + "/pictures/rotate", json={"picture_ids": [i], "direction": "cw"}); assert q.status_code == 200, q.text
            old = ImageUtils.find_thumbnail(root, path)
            if old: os.utime(old, (1, 1))  # always older than the turned file, also within one tick of the clock
            ms, b = ctx.once(lambda: get(i)); turned.append(ms); seen.append(Image.open(io.BytesIO(b)).size)
        os.remove(ImageUtils.find_thumbnail(root, got[0][1]))
        with ctx.peak() as p: get(got[0][0])
    return {"missing": missing, "after_turn": statistics.median(turned), "peak": p.mib, "_check": seen}
