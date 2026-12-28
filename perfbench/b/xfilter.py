"""Filters: a selection is decoded, filtered and encoded a few pictures at a time."""
import hashlib, os
from _b import digest, server
CLAIM = "a filter on 60 photos of 12 megapixels needs at least a gigabyte less memory and takes no longer"
LIBRARY = True
WRITES = True
KW = dict(pictures=2000, tags=5, embeddings=False)
# *shapes*: name -> (first picture id, how many, width, height, format, name of the filter setting)
CASES = {
    "small": dict(**KW, shapes={"one": (1, 6, 4000, 3000, "JPEG", "grey"), "ten": (11, 10, 4000, 3000, "JPEG", "grey"), "tiny": (101, 300, 320, 240, "JPEG", "grey")}, runs=8),
    "same": dict(**KW, shapes={"same": (1, 96, 1024, 1024, "PNG", "nothing")}, runs=8),
    # Formats that are only opened before the run. A filter that changes nothing encodes nothing, which would hide a second decode.
    "webp": dict(**KW, shapes={"webp": (1, 96, 1024, 1024, "WEBP", "nothing")}, runs=8),
    "heic": dict(**KW, shapes={"heic": (1, 16, 4000, 3000, "HEIC", "nothing")}, runs=8),
    "sixty": dict(**KW, shapes={"sixty": (1, 60, 4000, 3000, "JPEG", "grey")}, runs=8),
}


def C(need, floor, unit="MiB"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "peak_sixty": C(3, 1000), "peak_ten": C(1.3, 200),
    "ms_sixty": G(2000), "ms_ten": G(500), "ms_one": G(100), "peak_one": G(50, "MiB"),
    "ms_tiny": G(500), "peak_tiny": G(50, "MiB"), "ms_same": G(2000), "peak_same": G(50, "MiB"),
    "ms_webp": G(2000), "peak_webp": G(50, "MiB"), "ms_heic": G(1000), "peak_heic": G(50, "MiB"),
}
# The two cheapest filters as their forms send them. The second is a form that was not touched, which changes no pixel.
FILTER = {"grey": ("colour_filter", {"mode": "black_and_white"}), "nothing": ("brightness_contrast", {"brightness": 1.0, "contrast": 1.0})}


def seed(db, rng, case):
    """A smooth picture with some detail for each shape, moved by another distance in each file, so that all differ."""
    import numpy as np
    from PIL import Image
    from pillow_heif import register_heif_opener
    register_heif_opener()
    folder = os.path.join(next(r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main").split("/lib/")[0], "lib/images")
    os.makedirs(folder, exist_ok=True)
    for first, count, w, h, fmt, _ in case["shapes"].values():
        noise = lambda cell, lo, hi: Image.fromarray(rng.integers(lo, hi, (h // cell + 2, w // cell + 2, 3), dtype=np.uint8))
        base = Image.blend(noise(200, 30, 226).resize((w, h), Image.BICUBIC), noise(12, 0, 256).resize((w, h), Image.BILINEAR), .15)
        base = np.asarray(Image.blend(base, noise(2, 0, 256).resize((w, h), Image.BILINEAR), .12))
        for k in range(count):
            i = first + k; name = f"photo_{i:04}.{dict(PNG='png', WEBP='webp', HEIC='heic').get(fmt, 'jpg')}"; path = os.path.join(folder, name)
            exif = Image.Exif(); exif[0x0110] = "Example Camera"; exif.get_ifd(0x8769)[0x9003] = f"2024:05:01 10:{k // 60:02}:{k % 60:02}"
            if k % 3 == 1: exif[0x0112] = 6  # taken upright: the file holds it on its side
            Image.fromarray(np.roll(base, (k * 7, k * 13), (0, 1))).save(path, exif=exif, **({} if fmt == "PNG" else {"quality": 50 if fmt == "HEIC" else 92}))
            db.execute("UPDATE picture SET file_path=?, original_file_name=?, format=?, width=?, height=?, size_bytes=? WHERE id=?", (name, name, fmt, w, h, os.path.getsize(path), i))


def run(ctx):
    from sqlalchemy import text
    out, check = {}, {}
    with server(ctx) as (srv, c):
        def rows(sql): return srv.vault.db.run_immediate_read_task(lambda s: [tuple(map(str, r)) for r in s.execute(text(sql)).all()])

        def filtered(ids, setting):
            """The request the grid sends: (ms, MiB above the level before, what the user gets)."""
            name, parameters = FILTER[setting]
            with ctx.peak() as p:
                ms, r = ctx.once(lambda: c.post(f"{ctx.api}/pictures/plugins/{name}", json={"picture_ids": ids, "parameters": parameters, "stack": True}))
            assert r.status_code == 200, r.text[:500]
            a = r.json(); a["progress"] = [[x["current"], x["total"]] for x in a["progress"]]  # the texts differ on purpose
            assert len(a["progress"]) == len(ids) and not a["errors"], str(a)[:500]
            return ms, p.mib, a

        for shape, (first, count, _, _, _, setting) in ctx.case["shapes"].items():
            ids = list(range(first, first + count))
            if shape == "one":  # the first one also loads the filters, and is not measured
                took = [filtered([i], setting) for i in ids][1:]
                out["ms_one"], out["peak_one"] = sorted(t[0] for t in took)[len(took) // 2], sorted(t[1] for t in took)[len(took) // 2]
                check[shape] = digest([t[2] for t in took])
            else:
                out["ms_" + shape], out["peak_" + shape], a = filtered(ids, setting); made = a["created_picture_ids"]
                check[shape] = [len(made), digest(a)]; assert len(made) == (0 if setting == "nothing" else count), str(a)[:500]
        # Every new picture: its file, its data, its place in the stack, its sets and projects.
        new = rows("SELECT id, file_path FROM picture WHERE id > 2000 ORDER BY id")
        check["files"] = digest([hashlib.sha256(open(srv.vault.library_picture_path(p), "rb").read()).hexdigest() for _, p in new])
        check["rows"] = [len(new), digest(rows("SELECT id, format, width, height, size_bytes, created_at, pixel_sha, source_picture_id, stack_id, stack_position, description FROM picture WHERE id > 2000 OR stack_id IS NOT NULL ORDER BY id"))]
        check["groups"] = digest([rows("SELECT set_id, picture_id FROM picturesetmember WHERE picture_id > 2000 ORDER BY 1, 2"), rows("SELECT picture_id, project_id FROM pictureprojectmember WHERE picture_id > 2000 ORDER BY 1, 2")])
    return {**out, "_check": check}
