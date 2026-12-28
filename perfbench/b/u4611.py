"""PNG: the camera data is read without unpacking the pixels, when no metadata follows them."""
import _areaD as D
CLAIM = "For a 12-megapixel PNG, looking for the camera data went from about 121 ms to about 1 ms. Turning a picture and reading its details gain from this too"
WRITES = True
LIB = dict(pictures=2000, tags=5, faces=0, embeddings=False)   # the change works per file: the library's size plays no part
CASES = {
    "png12": dict(**LIB, files=20, w=4000, h=3000, kind="png", runs=10),
    # Shapes with nothing to skip, or more work than before.
    "late": dict(**LIB, files=20, w=4000, h=3000, kind="late", runs=6),       # the text is stored after the pixels
    "chunks": dict(**LIB, files=12, w=6000, h=4000, kind="chunks", runs=6),   # pixels in thousands of 8 KB pieces
    "small_png": dict(**LIB, files=200, w=512, h=512, kind="png", runs=6),
    "jpeg": dict(**LIB, files=40, w=4000, h=3000, kind="jpg", runs=6),
}
METRICS = {
    "exif_step": dict(role="claim", unit="ms", need=50, floor=20), "details": dict(role="claim", unit="ms", need=1.2, floor=20),
    "import_per_file": dict(role="claim", unit="ms", need=1.2, floor=20), "turn": dict(role="claim", unit="ms", need=1.2, floor=20),
    "save_longest": dict(role="guard", unit="ms", floor=50),
}
PROMPT = "a photo of a harbour at dawn, soft light\nNegative prompt: blurry\nSteps: 30, Sampler: Euler, CFG scale: 7, Seed: 1234, Size: 4000x3000, Model: example"


def chunk(kind, body):
    import struct, zlib
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def rebuild(path, late=False, piece=None):
    """The same PNG with its text and camera data after the pixels, or with the pixels in small pieces."""
    import struct
    data = open(path, "rb").read(); at = 8; before, pixels, after = [], b"", []
    while at < len(data):
        n, kind = struct.unpack(">I4s", data[at:at + 8]); body = data[at + 8:at + 8 + n]; at += 12 + n
        if kind == b"IDAT": pixels += body
        elif kind == b"IEND": pass
        elif late and kind in (b"tEXt", b"eXIf"): after.append((kind, body))
        else: before.append((kind, body))
    piece = piece or 65536
    with open(path, "wb") as h:
        h.write(data[:8] + b"".join(chunk(*c) for c in before)); h.writelines(chunk(b"IDAT", pixels[i:i + piece]) for i in range(0, len(pixels), piece))
        h.write(b"".join(chunk(*c) for c in after) + chunk(b"IEND", b""))


def odd_files(folder):
    """Small files of every kind the shared reader meets; only their answers are compared."""
    import os
    from PIL import Image, PngImagePlugin
    os.makedirs(folder, exist_ok=True); a = D.photo(320, 200, 9999); im = Image.fromarray(a); p = lambda n: os.path.join(folder, n)
    for turn in (1, 3, 6, 8):
        e = Image.Exif(); e[274] = turn; e[306] = "2024:06:01 08:00:00"; sub = e.get_ifd(0x8769); sub[36867] = "2023:01:02 03:04:05"
        for ext in ("png", "jpg", "webp", "tiff"): im.save(p(f"turn{turn}.{ext}"), exif=e.tobytes())
        im.save(p(f"turn{turn}_late.png"), exif=e.tobytes()); rebuild(p(f"turn{turn}_late.png"), late=True)
        for z in (True, False):
            info = PngImagePlugin.PngInfo(); raw = e.tobytes(); info.add_text("Raw profile type exif", f"\nexif\n{len(raw):8}\n{raw.hex()}\n", zip=z); im.save(p(f"turn{turn}_raw{int(z)}.png"), pnginfo=info)
            xmp = PngImagePlugin.PngInfo(); xmp.add_itxt("XML:com.adobe.xmp", f'<x:xmpmeta><rdf:Description tiff:Orientation="{turn}"/></x:xmpmeta>', zip=z); im.save(p(f"turn{turn}_xmp{int(z)}.png"), pnginfo=xmp)
    im.convert("P").save(p("palette.png")); im.convert("RGBA").save(p("alpha.png")); im.save(p("plain.gif")); im.save(p("plain.bmp"))
    im.save(p("moving.png"), save_all=True, append_images=[Image.fromarray(D.photo(320, 200, 9998))]); im.save(p("moving.gif"), save_all=True, append_images=[Image.fromarray(D.photo(320, 200, 9998))])
    whole = open(p("turn6_late.png"), "rb").read()
    open(p("cut_short.png"), "wb").write(whole[:len(whole) // 2]); open(p("cut_at_end.png"), "wb").write(whole[:-30]); open(p("trailing.png"), "wb").write(whole + b"extra bytes after the end" * 50)
    return folder


def prepare(ctx):
    # A PNG that carries camera data in front of its pixels was already fast on develop (1 ms); the slow kind has none, as image tools write it.
    c = ctx.case; ext = "jpg" if c["kind"] == "jpg" else "png"
    for q in D.photos(ctx.lib + "/src", c["files"] + 2, c["w"], c["h"], ext, **({} if ext == "jpg" else dict(text=PROMPT, exif=c["kind"] == "late"))):
        if c["kind"] == "late": rebuild(q, late=True)
        if c["kind"] == "chunks": rebuild(q, piece=8192)
    odd_files(ctx.lib + "/odd")


def run(ctx):
    import glob, os
    from pixlstash.utils.image_processing import orientation as o
    from pixlstash.utils.image_processing.image_utils import ImageUtils
    src = sorted(glob.glob(ctx.lib + "/src/*")); n = ctx.case["files"]
    def each(fn, files): 
        def go(): return [fn(f) for f in files]
        return go
    def safe(fn, f):
        try: return fn(f)
        except Exception as e: return type(e).__name__
    def fresh(f):
        # The server keeps details it has read; the person who opens a picture's details for the first time waits for the read itself.
        ImageUtils._extract_embedded_metadata_cached.cache_clear(); return ImageUtils.extract_embedded_metadata(f)
    with ctx.server() as (srv, c):
        few = src[:min(n, 10)]
        out = {"exif_step": ctx.time(each(o.read_orientation, few), n=3) / len(few), "details": ctx.time(each(fresh, few), n=3) / len(few)}
        answers = {os.path.basename(f): [safe(o.read_orientation, f), safe(ImageUtils.extract_embedded_metadata, f)] for f in few + sorted(glob.glob(ctx.lib + "/odd/*"))}
        D.drop_in(srv, c, src[n:]); at = D.last_id(ctx)
        with D.saves(srv) as w: r = D.drop_in(srv, c, src[:n])
        out["import_per_file"], out["save_longest"] = r.seconds * 1e3 / n, w.longest
        rows = D.imported(ctx, at); ids = [i for (i,) in D.rows(ctx, f"SELECT id FROM picture WHERE id > {at} ORDER BY original_file_name")]
        def turn():
            q = c.post(ctx.api + "/pictures/rotate", json={"picture_ids": ids[:6], "direction": "cw"}); assert q.status_code == 200, q.text; return q.json()
        ms, _ = ctx.once(turn); out["turn"] = ms / 6
        meta = [c.get(f"{ctx.api}/pictures/{i}/metadata").json() for i in ids[:3]]
        D.drop_in(srv, c, [f for f in sorted(glob.glob(ctx.lib + "/odd/*")) if "cut" not in f])
        odd = D.imported(ctx, ids[-1] if ids else 0)
    out["_check"] = {"answers": D.digest(answers), "rows": D.digest(rows), "odd": D.digest(odd), "details": D.digest([{k: v for k, v in m.items() if k in ("width", "height", "metadata", "orientation", "comfyui_positive_prompt")} for m in meta])}
    ctx.notes["odd"] = answers
    return out
