"""A click with the wand in the Edit tab no longer copies the whole picture before it looks at it.

shape_* is one wand step on the decoded picture, request_* the whole answer the browser waits for (POST /pictures/{id}/mask, picture already in the cache),
steps_* a mask of twelve wand clicks (the mask is made again from all steps after each click), four_* four windows that ask at once.
Pictures: a photo with a smooth sky. "sky" floods half of the picture, "speck" some pixels (the copy is then nearly all of the step), "all" everything.
"""
import _web

CLAIM = "One wand click takes 118 MB less memory on a 7680 x 5120 picture, and the time of the copy"
WRITES = False
S = dict(pictures=200, tags=2, sets=1, embeddings=False)
CASES = {"1024 x 1024, sky": dict(size=(1024, 1024), at=(.5, .1), tol=40, runs=6, **S), "7680 x 5120, sky": dict(size=(7680, 5120), at=(.5, .1), tol=40, runs=8, **S),
         "7680 x 5120, speck": dict(size=(7680, 5120), at=(.31, .83), tol=0, runs=8, **S), "7680 x 5120, all": dict(size=(7680, 5120), at=(.5, .1), tol=255, runs=8, **S)}
METRICS = {"shape_mib": dict(role="claim", unit="MiB", need=1.5, floor=2), "shape_ms": dict(role="claim", unit="ms", need=1.2, floor=1), "request_mib": dict(role="claim", unit="MiB", need=1.2, floor=5),
           "request_ms": dict(role="claim", unit="ms", need=1.1, floor=5), "steps_ms": dict(role="claim", unit="ms", need=1.2, floor=20), "steps_mib": dict(unit="MiB", floor=5),
           "four_mib": dict(role="claim", unit="MiB", need=1.2, floor=20), "four_ms": dict(unit="ms", floor=30), "brush_ms": dict(unit="ms", floor=10)}


def seed(db, rng, case): _web.seed(db, case)


def photo(w, h):
    """A smooth sky over a grainy ground, the same picture each time."""
    import numpy as np
    rng = np.random.default_rng(7)
    top = np.linspace(200, 170, h // 2, dtype=np.float32)[:, None, None] * np.array([.7, .85, 1.0], np.float32) + rng.integers(-3, 4, (h // 2, w, 1))
    small = rng.integers(20, 150, ((h - h // 2) // 16 + 1, w // 16 + 1, 3)).repeat(16, 0).repeat(16, 1)[:h - h // 2, :w]
    return np.concatenate([top.clip(0, 255).astype(np.uint8), (small + rng.integers(-15, 16, small.shape)).clip(0, 255).astype(np.uint8)])


def run(ctx):
    import hashlib, threading
    import numpy as np
    from PIL import Image
    from pixlstash.services import edit_selection as E
    c = ctx.case; w, h = c["size"]; path = str(ctx.tmp) + "/photo.png"
    pixels = photo(w, h); Image.fromarray(pixels).save(path, compress_level=1); del pixels
    image = E.load_upright(path); before = hashlib.sha256(image).hexdigest()
    wand = lambda x, y, t, mode="add": dict(tool="wand", mode=mode, point=(x, y), tolerance=t)
    one = E.Selection(steps=[wand(*c["at"], c["tol"])]); step = one.steps[0]
    many = E.Selection(steps=[wand(c["at"][0] * (.4 + .1 * i), c["at"][1], c["tol"], ("add", "subtract")[i % 3 == 2]) for i in range(12)])
    brush = E.Selection(steps=[dict(tool="brush", points=[(.2, .2), (.7, .6)], radius=.05)])
    out = {}
    def four():
        ts = [threading.Thread(target=E.mask_png, args=(one, path)) for _ in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
    big = w > 2000; n = 5 if big else 15
    out["shape_ms"] = ctx.time(lambda: E._shape(step, image), n, 2); out["request_ms"] = ctx.time(lambda: E.mask_png(one, path), n, 1)
    out["steps_ms"] = ctx.time(lambda: E.render_mask(many, image), 3, 1); out["four_ms"] = ctx.time(four, 3, 1); out["brush_ms"] = ctx.time(lambda: E.mask_png(brush, path), 3, 1)
    # What Python, NumPy and OpenCV's results asked for at the highest point; the process's own peak is in the notes (it hides what the allocator kept).
    for name, fn in (("shape_mib", lambda: E._shape(step, image)), ("request_mib", lambda: E.mask_png(one, path)), ("steps_mib", lambda: E.render_mask(many, image)), ("four_mib", four)):
        got = []
        for _ in range(3):
            with ctx.pyheap() as p: r = fn()
            del r; got.append(p.mib)
        out[name] = sorted(got)[1]
        with ctx.peak() as p: r = fn()
        del r; ctx.notes[name] = [[round(x, 1) for x in got], "process", round(p.mib, 1)]
    digest = lambda a: hashlib.sha256(np.ascontiguousarray(a)).hexdigest()[:16]
    masks = [digest(E._shape(step, image)), digest(E.render_mask(many, image)), hashlib.sha256(E.mask_png(one, path)).hexdigest()[:16]]
    # The shared picture must stay as it was. "reversed" is how skin_detail_service._painted (body freckles in a marked area, on develop since
    # 17 December) calls it: BGR seen as RGB. It is part of the answer. "locked" is a note only, no caller has one.
    assert hashlib.sha256(image).hexdigest() == before, "the cached picture changed"
    odd = {}
    locked = image.copy(); locked.flags.writeable = False
    for name, a in (("locked", locked), ("reversed", image[..., ::-1])):
        try: odd[name] = digest(E._shape(step, a))
        except Exception as e: odd[name] = type(e).__name__ + ": " + str(e)[:160]
    ctx.notes["odd"] = odd; ctx.notes["share"] = float((E._shape(step, image) > 0).mean())
    return {**out, "_check": masks + [odd["reversed"]]}
