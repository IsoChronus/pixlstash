"""ZIP exports store the pictures instead of compressing them again."""
import _areaD as D
CLAIM = "On 106 MB of sample pictures, the speed went from about 32 MB to about 410 MB per second. The ZIP is less than 1% larger. Project exports have the same change"
CASES = {
    "small": dict(pictures=2000, tags=20, faces=0, embeddings=False, runs=6),      # project export: 50 pictures of 1 MB
    "large": dict(pictures=100_000, tags=20, faces=0, embeddings=False, runs=6),   # project export: 2,500 pictures, 2.5 GB before; 6 runs: one export takes over a minute
}
KINDS = {"jpeg": (1, 20, "jpg"), "png": (21, 28, "png"), "screens": (29, 48, "png"), "bmp": (49, 52, "bmp"), "tiff": (53, 56, "tiff")}
METRICS = {
    "jpeg": dict(role="claim", unit="ms", need=6, floor=1000), "project": dict(role="claim", unit="ms", need=6, floor=1000),
    "png": dict(role="claim", unit="ms", need=1.2, floor=300),
    "screens": dict(role="guard", unit="ms", floor=300), "bmp": dict(role="guard", unit="ms", floor=300), "tiff": dict(role="guard", unit="ms", floor=300), "captions": dict(role="guard", unit="ms", floor=300),
    # The size of the ZIP: more than 1 % larger counts as worse.
    **{f"zip_{k}": dict(role="guard", unit="MiB", floor=.01, limit=1.01) for k in (*KINDS, "captions", "project")},
}


def seed(db, rng, case):
    for a, b, ext in KINDS.values(): db.execute("UPDATE picture SET file_path = replace(file_path, '.jpg', ?), format = ? WHERE id BETWEEN ? AND ?", ("." + ext, ext, a, b))
    # Project 1 holds as many sets of the fixture as give 50 or 2,500 pictures.
    db.execute("INSERT INTO picturesetprojectmember(set_id, project_id) SELECT id, 1 FROM pictureset WHERE id <= 3")
    db.execute("DELETE FROM picturesetmember WHERE set_id <= 3 AND picture_id <= 56")            # the project holds photos only; the other kinds are measured by themselves


def screenshot(path, k):
    """A page of text and boxes, as a screenshot of a desktop looks."""
    import random
    from PIL import Image, ImageDraw
    r = random.Random(k); im = Image.new("RGB", (2560, 1440), (250, 250, 252)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 380, 1440), fill=(38, 42, 54)); d.rectangle((0, 0, 2560, 60), fill=(225, 228, 235))
    for y in range(80, 1420, 18):
        d.text((400, y), " ".join("".join(r.choice("etaoinshrdlucmfwypvbgkjqxz") for _ in range(r.randint(2, 11))) for _ in range(45)), fill=(30, 30, 34))
        if y % 3 == 0: d.text((20, y), "".join(r.choice("etaoinshrdlu") for _ in range(30)), fill=(210, 214, 222))
    im.save(path)


def prepare(ctx):
    import os
    from PIL import Image
    with ctx.server() as (srv, _):
        root = srv.vault.image_root; name = lambda i, e: os.path.join(root, f"bench_{i:07}.{e}")
        for kind, (a, b, ext) in KINDS.items():
            for i in range(a, b + 1):
                if kind == "jpeg": D.write_photo(name(i, ext), D.photo(4000, 3000, i, tile=0))
                elif kind == "screens": screenshot(name(i, ext), i)
                elif kind == "png": Image.fromarray(D.photo(3000, 2000, i, tile=0)).save(name(i, ext), compress_level=4)      # as ComfyUI saves
                else: Image.fromarray(D.photo(2000, 1500, i, tile=0)).save(name(i, ext))
        ids = [r[0] for r in D.rows(ctx, "SELECT picture_id FROM picturesetmember WHERE set_id <= 3 AND picture_id > 56 UNION SELECT id FROM picture WHERE id BETWEEN 101 AND 200")]
        D.linked_photos(ctx, srv, ids, 1600, 1200, kinds=30, tile=0)


def run(ctx):
    import io, zipfile
    out, checks = {}, {}
    with ctx.server() as (srv, c):
        ctx.notes["settle_ms"] = D.settle(srv)
        D.export(srv, c, ctx.api, "/pictures/export?caption_mode=none", {"picture_ids": [150]})
        def one(key, ids, mode="none"):
            ms, (inside, size) = ctx.once(lambda: D.export(srv, c, ctx.api, f"/pictures/export?caption_mode={mode}", {"picture_ids": ids})); assert len(inside) >= len(ids), len(inside)
            out[key], out["zip_" + key], checks[key] = ms, size / 2**20, D.digest(inside); ctx.notes[key] = [len(inside), round(sum(i[2] for i in inside) / 2**20, 1)]
        for kind, (a, b, _) in KINDS.items(): one(kind, list(range(a, b + 1)))
        one("captions", list(range(101, 201)), "tags")
        ms, r = ctx.once(lambda: c.get(ctx.api + "/projects/1/export")); assert r.status_code == 200, r.text[:300]
        with zipfile.ZipFile(io.BytesIO(r.content)) as z: inside = [(i.filename, i.CRC, i.file_size) for i in z.infolist() if not i.filename.endswith("project.json")]  # project.json holds the time of the export
        assert len(inside) > 40, len(inside); out["project"], out["zip_project"], checks["project"] = ms, len(r.content) / 2**20, D.digest(inside); ctx.notes["project"] = [len(inside), round(sum(i[2] for i in inside) / 2**20, 1)]
        if ctx.case["pictures"] <= 2000:
            r = ctx.visitor(srv, c, kind="project").get(ctx.api + "/projects/1/export"); assert r.status_code == 200, r.text[:300]
            with zipfile.ZipFile(io.BytesIO(r.content)) as z: assert z.testzip() is None; checks["link"] = D.digest([(i.filename, i.CRC, i.file_size) for i in z.infolist() if not i.filename.endswith("project.json")])
    return {**out, "_check": checks}
