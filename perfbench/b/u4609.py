"""Text check: a very large photo is checked at a smaller size (at least 1440 px on its short side)."""
import _areaD as D
CLAIM = "It uses a smaller copy of a very large photo. A 24-megapixel photo takes about 0.35 seconds instead of 0.48. Photos of 12 megapixels and less take the same time as before"
WRITES = True
# One case: the change works per file, so the library's size plays no part. The kinds of picture are the shapes.
CASES = {"pictures": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=8)}
METRICS = {
    "photo_24mp": dict(role="claim", unit="ms", need=1.2, floor=50), "square_24mp": dict(role="claim", unit="ms", need=1.2, floor=50),
    "page_24mp": dict(role="claim", unit="ms", need=1.2, floor=50),
    "photo_12mp": dict(role="guard", unit="ms", floor=30), "png_2mp": dict(role="guard", unit="ms", floor=10), "png_24mp": dict(role="guard", unit="ms", floor=50),
    "long_shot": dict(role="guard", unit="ms", floor=30),
    "text_missed": dict(role="guard", unit="pictures", floor=1), "photos_as_text": dict(role="guard", unit="pictures", floor=1),
}
WORDS = "invoice total amount due customer number delivery address payment terms thank you for your order item quantity price subtotal".split()


def page(w, h, letter, k, ink=30, paper=238, noise=0.0, blur=0.0, scene=None):
    """A printed page as a camera or a screen shows it: lines of words of *letter* px; *scene*: it lies on a dark table."""
    import cv2, numpy as np
    from PIL import Image, ImageDraw, ImageFont
    rng = np.random.default_rng(k); im = Image.new("L", (w, h), paper); d = ImageDraw.Draw(im); font = ImageFont.load_default(letter)
    x0, y0, x1, y1 = (0, 0, w, h) if not scene else (int(w * .25), int(h * .15), int(w * .75), int(h * .85))
    if scene: im.paste(45, (0, 0, w, h)); im.paste(paper, (x0, y0, x1, y1))
    m = (x1 - x0) // 14; y = y0 + m
    while y < y1 - m:
        if rng.random() < .85: d.text((x0 + m, y), " ".join(rng.choice(WORDS, 60))[:max(4, int((x1 - x0 - 2 * m) / letter / .62 * rng.uniform(.5, .95)))], fill=ink, font=font)
        y += int(letter * 1.6)
    a = np.asarray(im).astype(np.float32)
    if blur: a = cv2.GaussianBlur(a, (0, 0), blur)
    if noise: a = a * np.linspace(.88, 1.0, w, dtype=np.float32)[None] + rng.normal(0, noise, a.shape).astype(np.float32)   # uneven light and sensor noise
    return np.repeat(np.clip(a, 0, 255).astype(np.uint8)[..., None], 3, 2)


def kinds():
    """name -> (group, is it a text picture, extension, picture)."""
    out = {}
    for k in range(3): out[f"photo_{k}"] = ("photo_24mp", False, "jpg", lambda k=k: D.photo(6000, 4000, k))
    for k in range(2): out[f"square_{k}"] = ("square_24mp", False, "jpg", lambda k=k: D.photo(4900, 4900, 10 + k))
    for k in range(3): out[f"mid_{k}"] = ("photo_12mp", False, "jpg", lambda k=k: D.photo(4000, 3000, 20 + k))
    for k in range(3): out[f"small_{k}"] = ("png_2mp", False, "png", lambda k=k: D.photo(1920, 1080, 30 + k))
    out["big_png"] = ("png_24mp", False, "png", lambda: D.photo(6000, 4000, 40))
    # Printed pages photographed at 24 MP: large to tiny letters, a clean and a noisy sensor, slightly out of focus, on a dark table.
    for letter in (120, 60, 36, 24, 16):
        for noise in (3, 14, 24): out[f"page_{letter}_{noise}"] = ("page_24mp", True, "jpg", lambda l=letter, n=noise: page(6000, 4000, l, l + n, noise=n, blur=1.2))
        out[f"table_{letter}"] = ("page_24mp", True, "jpg", lambda l=letter: page(4000, 6000, l, l, noise=8, blur=1.2, scene=True))
    # Grey and dim paper: near the limits of the check.
    for paper in (150, 170, 190, 205): out[f"dim_{paper}"] = ("page_24mp", True, "jpg", lambda p=paper: page(6000, 4000, 60, p, paper=p, ink=p - 110, noise=10, blur=1.2))
    for letter in (14, 22, 30): out[f"screen4k_{letter}"] = ("page_24mp", True, "png", lambda l=letter: page(3840, 2160, l, l))
    for letter in (22, 34): out[f"long_{letter}"] = ("long_shot", True, "png", lambda l=letter: page(1170, 16000, l, l))
    out["long_wide"] = ("long_shot", True, "png", lambda: page(2880, 12000, 30, 5))
    # A bright wall or sky with grain: no text, but smoothing the grain away makes the ground look more even.
    for n in (12, 25, 40):
        import numpy as np
        out[f"wall_{n}"] = ("page_24mp", False, "jpg", lambda n=n: np.clip(np.random.default_rng(n).normal(215, n, (4000, 6000, 1)).repeat(3, 2), 0, 255).astype(np.uint8))
        out[f"sky_{n}"] = ("page_24mp", False, "jpg", lambda n=n: np.clip(D.photo(6000, 4000, 60 + n, noise=n).astype(np.float32) * .35 + 150, 0, 255).astype(np.uint8))
    return out


def seed(db, rng, case):
    from PIL import Image
    names = list(kinds()); sizes = {}
    for i, n in enumerate(names, 1):
        ext = kinds()[n][2]
        w, h = {"photo": (6000, 4000), "square": (4900, 4900), "mid": (4000, 3000), "small": (1920, 1080), "big": (6000, 4000), "page": (6000, 4000), "table": (4000, 6000),
                "dim": (6000, 4000), "screen4k": (3840, 2160), "long": (2880, 12000) if n == "long_wide" else (1170, 16000), "wall": (6000, 4000), "sky": (6000, 4000)}[n.split("_")[0]]
        db.execute("UPDATE picture SET file_path=?, width=?, height=?, format=?, text_score=NULL WHERE id=?", (f"text/{n}.{ext}", w, h, ext, i))


def prepare(ctx):
    import os
    root = os.path.dirname(ctx.vault_file())
    for n, (_, _, ext, make) in kinds().items(): D.write_photo(os.path.join(root, "text", f"{n}.{ext}"), make())


def run(ctx):
    import statistics
    from sqlmodel import select
    from pixlstash.db_models import Picture
    from pixlstash.tasks.ocr_task import OCR_MIN_TEXT_SCORE
    from pixlstash.tasks.text_score_task import TextScoreTask
    all_kinds = kinds(); groups = {}; spent = {}
    with ctx.server() as (srv, c):
        db = srv.vault.db
        pics = {p.id: p for p in db.run_immediate_read_task(lambda s: s.exec(select(Picture).where(Picture.id <= len(all_kinds))).all())}
        TextScoreTask(db, [pics[1]])._run_task()
        for i, (n, (group, *_)) in enumerate(all_kinds.items(), 1): ms, _ = ctx.once(TextScoreTask(db, [pics[i]])._run_task); groups.setdefault(group, []).append(ms)
        scores = dict(D.rows(ctx, f"SELECT id, text_score FROM picture WHERE id <= {len(all_kinds)}"))
    out = {g: statistics.median(v) for g, v in groups.items()}
    found = {n: scores[i] is not None and scores[i] >= OCR_MIN_TEXT_SCORE for i, n in enumerate(all_kinds, 1)}
    out["text_missed"] = sum(all_kinds[n][1] and not f for n, f in found.items()); out["photos_as_text"] = sum(not all_kinds[n][1] and f for n, f in found.items())
    ctx.notes["scores"] = {n: round(scores[i], 3) for i, n in enumerate(all_kinds, 1)}
    # The exact scores may differ a little by design; whether the text is read at all may not.
    out["_check"] = found
    return out
