"""Opening a thumbnail, storyboard or waveform, and the searches by an uploaded face, while the library reads slowly."""
import hashlib, io, json, os
from _c import hold_reads, launch, others, people, put, settled, together

CLAIM = "Opening a thumbnail, storyboard or waveform and the three searches by an uploaded face no longer hold up other requests while the library reads slowly."
HOLD, N = 1, 300
C, G = dict(role="claim", unit="ms", need=5, floor=100), dict(role="guard", unit="ms", floor=1)
METRICS = {
    # The longest wait of an unrelated request (/version) while reads of the library wait a second, as during a restore.
    "others_thumbnail": C, "others_storyboard": C, "others_waveform": C, "others_by_person": C, "others_score": C, "others_by_face": C,
    # The same with nothing slow: a search over everything that has a face, only the library's own size makes it slow.
    "others_search_idle": dict(role="claim", unit="ms", need=1.5, floor=20),
    # What a person sees normally, everything in the cache: one thumbnail, a page of 300 over a browser's six connections, a storyboard, a waveform, a search.
    "thumbnail": G, "page_300": dict(role="guard", unit="ms", floor=50), "storyboard": {**G, "floor": 5}, "waveform": {**G, "floor": 5}, "by_face": dict(role="guard", unit="ms", floor=20),
}
CASES = {
    "small": dict(pictures=2000, tags=5, runs=6),
    "large": dict(pictures=100000, tags=5, runs=8),
}
CLIP = 301


def seed(db, rng, c):
    settled(db); people(db, 40)
    # Every tenth face belongs to a person, so there are faces to compare with.
    db.execute("UPDATE face SET character_id = 1 + (picture_id / 10) % 40 WHERE picture_id % 10 = 0")
    db.execute("UPDATE picture SET file_path='clip.mp4' WHERE id=?", (CLIP,))


def prepare(ctx):
    """Small photos for the first 300 pictures, and a stand-in clip whose frames and sound are in the cache already."""
    import sqlite3
    from _areaD import photo, write_photo
    from pixlstash.utils.image_processing.image_utils import ImageUtils
    from PIL import Image
    root = os.path.join(ctx.lib, "images")
    root = root if os.path.isdir(root) else os.path.dirname(ctx.vault_file())
    with sqlite3.connect(ctx.vault_file()) as db: names = [r[0] for r in db.execute("SELECT file_path FROM picture WHERE id <= ? ORDER BY id", (N,))]
    for i, f in enumerate(names):
        write_photo(os.path.join(root, f), photo(320, 240, i))
        with Image.open(os.path.join(root, f)) as im: assert ImageUtils.write_thumbnail_bytes(root, f, ImageUtils.generate_thumbnail_bytes(im.convert("RGB")))
    with open(os.path.join(root, "clip.mp4"), "wb") as h: h.write(b"\0" * 4096)
    for kind in ("storyboard", "waveform"):
        p = ImageUtils.derived_media_path(root, "clip.mp4", kind); os.makedirs(os.path.dirname(p), exist_ok=True)
        if kind == "storyboard": Image.new("RGB", (1600, 90), (90, 120, 60)).save(p, "WEBP")
        else: json.dump({"duration": 3.0, "peaks": [0.5] * 512}, open(p, "w"))


def stand_in_detector(srv):
    """The face detector needs a downloaded model. It finds one fixed face in each picture here; everything before and after it is the product's."""
    import numpy as np
    class Face: pass
    def found(task, timeout_s=60.0):
        out = []
        for i in range(len(task._bgr_images)):
            f = Face(); f.bbox = [10, 10, 90, 90]; f.embedding = np.random.default_rng(i).normal(size=512).astype("float32"); out.append([f])
        return out
    srv.vault._task_runner.submit_and_wait = found
    if srv.vault._engine is None: srv.vault._engine = object()
    return True


def run(ctx):
    from PIL import Image
    os.environ.setdefault("PIXLSTASH_FFMPEG", "/bin/true")  # only has to exist: the waveform comes from the cache
    b = io.BytesIO(); Image.new("RGB", (400, 400), (200, 150, 120)).save(b, "PNG"); up = b.getvalue()
    out, chk = {}, []; api = ctx.api
    with launch(ctx, "f273") as s:
        c = ctx.login(s); s.ask("stand_in_detector")
        def get(path):
            r = c.get(api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r
        def search(path, field="files", **form):
            r = c.post(api + path, files=[(field, ("a.png", up, "image/png"))], data=form); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r
        do = {"thumbnail": lambda: get("/pictures/thumbnails/5.webp"), "storyboard": lambda: get(f"/pictures/storyboards/{CLIP}.webp"), "waveform": lambda: get(f"/pictures/waveforms/{CLIP}.json"),
              "by_person": lambda: search("/characters/likeness-search"), "score": lambda: search("/pictures/score_character_likeness", reference_character_id="1"),
              "by_face": lambda: search("/pictures/face-search")}
        for k, f in do.items():
            r = f(); chk.append([k, hashlib.sha256(r.content).hexdigest()[:16], {h: v for h, v in r.headers.items() if h in ("content-type", "cache-control", "content-length")}])
        for k in ("thumbnail", "storyboard", "waveform"): out[k] = ctx.time(do[k], n=25, warm=5)
        out["by_face"] = ctx.time(do["by_face"], n=5, warm=1)
        def page(): _, r = together([lambda i=i: get(f"/pictures/thumbnails/{i}.webp").content for i in range(1, N + 1)], 6); return r
        out["page_300"] = ctx.time(page, n=5, warm=1); chk.append(hashlib.sha256(b"".join(page())).hexdigest()[:16])
        with others(s) as w: do["by_face"](); do["by_person"]()
        out["others_search_idle"] = w.longest
        for k, f in do.items():
            with others(s) as w: s.ask("hold_reads", HOLD); f()
            out["others_" + k] = w.longest
    out["_check"] = chk
    return out
