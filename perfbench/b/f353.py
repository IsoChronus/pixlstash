"""Reading text in photos and finding objects: how long a batch waits for its pictures to be opened and shrunk, and whether the boxes stay in place.

The PR builds on u4926. Its change is in a function that u4926 does not touch, so the numbers are the same against develop."""
import json, os
from _areaF import cost, models, read_all, store, test_pictures, trim
CLAIM = "JPEG photos are now opened at the smallest size that still has all the detail the model uses, before text is read or objects are found"
BASE, LIBRARY = "u4926", False
CASES = {
    "small": dict(n=24, w=1200, h=900, runs=10),             # already near the model's size: nothing to win, the extra steps only cost
    "jpeg12": dict(n=8, w=4000, h=3000, big=True, runs=10),
    "jpeg24": dict(n=8, w=6000, h=4000, big=True, runs=8),
    "jpeg48": dict(n=4, w=8000, h=6000, big=True, runs=6),
    "png12": dict(n=6, w=4000, h=3000, ext="png", runs=6),   # a PNG cannot be opened smaller
    "shapes": dict(shapes=True, runs=3),                     # turned photos, other formats and odd sizes: where a box could land in the wrong place
    "real": dict(real=True, runs=3),                         # the real Florence-2 on the processor: words read, objects found, share of the whole time
}
METRICS = {
    "text": dict(role="claim", need=1.3, unit="ms/pic", floor=10), "text_cpu": dict(role="claim", need=1.3, unit="ms/pic", floor=10),
    "objects": dict(role="claim", need=1.3, unit="ms/pic", floor=10), "objects_cpu": dict(role="claim", need=1.3, unit="ms/pic", floor=10),
    "same_text": dict(role="guard", unit="ms/pic", floor=3), "same_objects": dict(role="guard", unit="ms/pic", floor=3), "peak": dict(role="guard", unit="MiB", floor=20),
    "box_off": dict(role="guard", unit="per mille", floor=2),
    "words_missed": dict(role="guard", unit="%", floor=3), "words_changed": dict(role="guard", unit="%", floor=5), "objects_changed": dict(role="guard", unit="%", floor=10),
    "whole_text": dict(role="guard", unit="ms/pic", floor=500), "whole_objects": dict(role="guard", unit="ms/pic", floor=500),
}
# name: (format, EXIF orientation, width and height as shown, colour mode)
SHAPES = {f"jpeg_o{o}": ("jpg", o, 4000, 3000, "RGB") for o in range(1, 9)} | {
    "square_o6": ("jpg", 6, 3001, 3000, "RGB"), "square_o8": ("jpg", 8, 4095, 4097, "RGB"), "tall": ("jpg", 1, 3000, 4000, "RGB"), "strip": ("jpg", 6, 9000, 1100, "RGB"),
    "gray_o6": ("jpg", 6, 4000, 3000, "L"), "cmyk": ("jpg", 1, 4000, 3000, "CMYK"), "two_in_one_o6": ("mpo", 6, 4000, 3000, "RGB"),
    "png_o6": ("png", 6, 2400, 1800, "RGB"), "webp_o6": ("webp", 6, 2400, 1800, "RGB"), "tiff_o6": ("tiff", 6, 2400, 1800, "RGB"), "small_o8": ("jpg", 8, 900, 600, "RGB")}


def spot(i): return .08 + .02 * (i % 20), .15 + .02 * (i % 20), .30 + .02 * (i % 20), .40 + .02 * (i % 20)  # where picture i has its white field, as fractions of the shown picture


def draw(w, h, i):
    """A dim photo with one white field at spot(i)."""
    import _areaD as D
    a = (D.photo(w, h, i, tile=0 if w * h < 5e6 else 512) * .5).astype("uint8"); x, y, r, b = spot(i); a[round(y * h):round(b * h), round(x * w):round(r * w)] = 250; return a


def prepare(ctx):
    from PIL import Image
    c = ctx.case; root = os.path.dirname(ctx.lib) + "/pics"; os.makedirs(root)
    if c.get("real"): return prepare_real(ctx, root)
    if not c.get("shapes"):
        import _areaD as D
        for i in range(c["n"]): D.write_photo(f"{root}/p{i:03}.{c.get('ext', 'jpg')}", draw(c["w"], c["h"], i))
        return
    T = Image.Transpose; back = {2: T.FLIP_LEFT_RIGHT, 3: T.ROTATE_180, 4: T.FLIP_TOP_BOTTOM, 5: T.TRANSPOSE, 6: T.ROTATE_90, 7: T.TRANSVERSE, 8: T.ROTATE_270}
    for i, (name, (ext, o, w, h, mode)) in enumerate(SHAPES.items()):
        im = Image.fromarray(draw(w, h, i)).convert(mode); im = im.transpose(back[o]) if o > 1 else im
        e = Image.Exif(); e[274] = o; more = dict(exif=e) if ext != "tiff" else dict(tiffinfo={274: o})
        if ext == "mpo": more.update(save_all=True, append_images=[im.resize((im.width // 4, im.height // 4))])
        im.save(f"{root}/{name}.{ext}", quality=92, **more) if ext != "png" else im.save(f"{root}/{name}.png", compress_level=1, **more)
    whole = open(f"{root}/jpeg_o1.jpg", "rb").read(); open(f"{root}/zz_cut.jpg", "wb").write(whole[:len(whole) // 3]); open(f"{root}/zz_text.jpg", "w").write("not a picture")


def service():
    """The product's Florence-2 service with a model that answers at once: it reports the white field of the picture that it was handed, in the size it is asked for."""
    import numpy as np, torch
    from types import SimpleNamespace as N
    from pixlstash.tagger_plugins.florence2 import Florence2Service
    s = Florence2Service("cpu"); s.fed, s.look, s.at = [], False, 0
    def find(im):
        ys, xs = np.where(np.asarray(im.convert("RGB")).min(-1) > 160); return xs.min() / im.width, ys.min() / im.height, (xs.max() + 1) / im.width, (ys.max() + 1) / im.height
    class Ask:
        tokenizer = N(pad_token_id=0)
        def __call__(self, text, images, **k): s.fed = images; return dict(input_ids=torch.zeros(len(images), 1), pixel_values=torch.zeros(len(images), 1))
        def batch_decode(self, ids, **k): return [str(i) for i in range(len(ids))]
        def post_process_generation(self, text, task, image_size):
            x, y, r, b = find(s.fed[int(text)]) if s.look else (.1, .1, .5, .5); w, h = image_size; x, r, y, b = float(x * w), float(r * w), float(y * h), float(b * h)
            return {task: {"quad_boxes": [[x, y, r, y, r, b, x, b]], "bboxes": [[x, y, r, b]], "labels": ["field"]}}
    s._model, s._processor, s._model_device, s._dtype = N(generate=lambda input_ids, **k: input_ids), Ask(), torch.device("cpu"), torch.float32
    return s


def run(ctx):
    c = ctx.case; root = os.path.dirname(ctx.lib) + "/pics"
    if c.get("real"): return real(ctx, root)
    ps = sorted(f"{root}/{f}" for f in os.listdir(root)); n = len(ps); read_all(root); s = service(); out = {}
    if not c.get("shapes"):
        s.read_text(ps[:1]); s.fed = []; trim()
        with ctx.peak() as p: s.read_text(ps)
        out["peak"] = p.mib
        for name, fn in (("text", s.read_text), ("objects", s.detect_objects)):
            runs = [cost(lambda: fn(ps))[:2] for _ in range(3)]; ctx.notes[name] = runs; wall, cpu = sorted(r[0] for r in runs)[1] / n, sorted(r[1] for r in runs)[1] / n
            out.update({name: wall, name + "_cpu": cpu} if c.get("big") else {"same_" + name: wall})
    s.look = True; words, things = s.read_text(ps), s.detect_objects(ps); worst, rows = 0.0, {}
    for p in ps:
        k = os.path.basename(p).split(".")[0]
        if p not in words or p not in things: rows[k] = f"text {p in words}, objects {p in things}"; continue
        i = list(SHAPES).index(k) if c.get("shapes") else int(k[1:]); w, h = (SHAPES[k][2:4] if c.get("shapes") else (c["w"], c["h"])); t = spot(i)
        (label, (x1, y1, x2, y2), _), = things[p]; (word,), = words[p]; x, y, bw, bh = word["box"]
        off = [max(abs(a - b) for a, b in zip(t, box)) * 1000 for box in ((x1 / w, y1 / h, x2 / w, y2 / h), (x, y, x + bw, y + bh))]
        worst = max(worst, *off); ctx.notes.setdefault("off", {})[k] = off; rows[k] = [label, word["text"], *(o < 5 for o in off)]
    return {**out, "box_off": worst, "_check": rows}


WORDS = "harbour market winter bridge copper window garden signal station village paper engine summer candle river morning ticket museum forest letter silver planet orange travel bottle camera kitchen shadow mirror thunder".split()


def real_service(ctx):
    os.environ["HF_HOME"] = store(ctx) + "/huggingface"; read_all(os.environ["HF_HOME"])
    from pixlstash.tagger_plugins.florence2 import Florence2Service
    s = Florence2Service("cpu"); s.ensure_ready(); assert s._model is not None; return s


def two(fn, ps): return {k: v for i in range(0, len(ps), 2) for k, v in fn(ps[i:i + 2]).items()}


def key(p): return os.path.basename(p)[:-4]


def prepare_real(ctx, root):
    """Four photographed pages of words and four pictures; and what the model says about a full-size read of each: the same photos as PNG, which no arm can open smaller."""
    import random
    from PIL import Image, ImageDraw, ImageFont
    models(ctx, "florence"); os.makedirs(root + "-png"); pages = []
    for i, size in enumerate((150, 110, 80, 60)):  # 38, 28, 20 and 15 pixels high in the copy that the model gets
        a = 255 - draw(4000, 3000, i) // 3; a[a < 175] = 225; im = Image.fromarray(a); d = ImageDraw.Draw(im); ws = random.Random(i).sample(WORDS, 20)
        for k in range(5): d.text((300, 300 + 480 * k), " ".join(ws[4 * k:4 * k + 4]), fill=(20, 20, 30), font=ImageFont.load_default(size))
        pages.append(f"{root}/page{i}.jpg"); im.save(pages[-1], quality=92); json.dump(ws, open(f"{root}/page{i}.txt", "w"))
    pics = test_pictures(ctx, root, ("Reference2", "TaggerTest", "TaggerTest3", "TaggerTest5"), scale=3)
    for p in pages + pics: Image.open(p).convert("RGB").save(f"{root}-png/{key(p)}.png", compress_level=1)
    s = real_service(ctx); full = lambda ps: [f"{root}-png/{key(p)}.png" for p in ps]
    json.dump(dict(pages=pages, pics=pics, words={key(p): v for p, v in two(s.read_text, full(pages)).items()}, things={key(p): v for p, v in two(s.detect_objects, full(pics)).items()}), open(root + "/full.json", "w"))


def real(ctx, root):
    from collections import Counter
    full = json.load(open(root + "/full.json")); s = real_service(ctx); pages, pics = full["pages"], full["pics"]; read_all(root)
    tw, _, words = cost(lambda: two(s.read_text, pages)); ow, _, things = cost(lambda: two(s.detect_objects, pics))
    said = lambda lines: [w["text"].lower().strip(".,") for l in lines or [] for w in l]
    miss = lambda want, got: sum((Counter(want) - Counter(got)).values())
    truth = {key(p): json.load(open(p[:-4] + ".txt")) for p in pages}; n = sum(map(len, truth.values()))
    before = {k: said(v) for k, v in full["words"].items()}; after = {key(p): said(v) for p, v in words.items()}
    lost = total = 0
    for p in pics:
        old, new = full["things"].get(key(p), []), [list(t) for t in things.get(p, [])]; total += max(len(old), len(new)); left = list(new)
        for label, box, _ in old:
            hit = next((t for t in left if t[0] == label and iou(t[1], box) > .9), None)
            if hit: left.remove(hit)
            else: lost += 1
        lost += max(0, len(new) - len(old))
    ctx.notes.update(full=before, got=after, full_missed=sum(miss(truth[k], before.get(k, [])) for k in truth), things=full["things"], now={key(p): v for p, v in things.items()}, lost=lost, total=total)
    return dict(whole_text=tw / len(pages), whole_objects=ow / len(pics), words_missed=100 * sum(miss(truth[k], after.get(k, [])) for k in truth) / n,
                words_changed=100 * sum(miss(before.get(k, []), after.get(k, [])) for k in truth) / n, objects_changed=100 * lost / max(1, total), _check=dict(read=len(words), found=len(things)))


def iou(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1]); both = max(0, w) * max(0, h)
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)
