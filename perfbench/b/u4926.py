"""Captions: how long a batch waits for its pictures to be opened and shrunk, before the model sees them."""
import json, os
from _areaF import cost, models, read_all, store, test_pictures, trim
CLAIM = "before Florence-2 or JoyCaption describes a large JPEG, the whole picture was loaded and then shrunk, one after another; now a smaller copy is read straight from the file, and Florence-2 loads four pictures at a time"
LIBRARY = False
CASES = {
    "small": dict(n=32, w=1024, h=768, runs=10),               # already near the model's size: the reduced read cannot help, only the threads count
    "jpeg12": dict(n=32, w=4000, h=3000, big=True, runs=10),   # one full batch of a graphics card
    "jpeg24": dict(n=16, w=6000, h=4000, big=True, runs=8),
    "png12": dict(n=16, w=4000, h=3000, ext="png", runs=8),    # no reduced read, and four full-size pictures in memory at once: the worst case for memory
    "cpu2": dict(n=8, chunk=2, w=4000, h=3000, big=True, runs=8),  # without a graphics card the product sends two at a time
    "joy": dict(n=8, joy=True, w=4000, h=3000, big=True, runs=6),  # JoyCaption: descriptions and tags
    "real": dict(real=True, runs=3),                           # the real Florence-2 on the processor: what the change does to the words, and its share of the whole time
}
METRICS = {
    "load": dict(role="claim", need=1.5, unit="ms/pic", floor=5), "load_cpu": dict(role="claim", need=1.3, unit="ms/pic", floor=5), "one": dict(role="claim", need=1.3, unit="ms/pic", floor=5),
    "describe": dict(role="claim", need=1.3, unit="ms/pic", floor=5), "tag": dict(role="claim", need=1.3, unit="ms/pic", floor=5),
    "same_load": dict(role="guard", unit="ms/pic", floor=3), "same_cpu": dict(role="guard", unit="ms/pic", floor=3), "peak": dict(role="guard", unit="MiB", floor=30),
    "pixel_diff": dict(role="guard", unit="levels", floor=2), "words_changed": dict(role="guard", unit="%", floor=5), "whole": dict(role="guard", unit="ms/pic", floor=300),
}


def service():
    """The product's Florence-2 service with a model that answers at once: its caption is the size and the number of the picture it was handed."""
    import torch
    from types import SimpleNamespace as N
    from pixlstash.tagger_plugins.florence2 import Florence2Service
    s = Florence2Service("cpu"); s.fed = []
    class Ask:
        tokenizer = N(pad_token_id=0)
        def __call__(self, text, images, **k):
            images = images if isinstance(images, list) else [images]; s.fed += images
            return dict(input_ids=torch.zeros(len(images), 1), pixel_values=torch.zeros(len(images), 1))
        def batch_decode(self, ids, **k): return [f"A picture of {i.width} by {i.height}, number {number(i)}." for i in s.fed[-len(ids):]]
        def post_process_generation(self, text, task, **k): return {task: text}
    s._model, s._processor, s._model_device, s._dtype = N(generate=lambda input_ids, **k: input_ids), Ask(), torch.device("cpu"), torch.float32
    return s


def number(im):
    """The number that stamp() put in the corner: five squares, dark or light."""
    import numpy as np
    a = np.asarray(im.convert("L")); c = im.width // 16
    return sum(int(a[c // 4:c // 2, k * c + c // 4:k * c + c // 2].mean() > 128) << k for k in range(5))


def prepare(ctx):
    import _areaD as D
    c = ctx.case; root = os.path.dirname(ctx.lib) + "/pics"
    if c.get("real"):
        # the words of the model for a full-size read: the same photos as PNG, which no arm can open smaller
        models(ctx, "florence"); s = real_service(ctx)
        full = [as_png(p) for p in test_pictures(ctx, root)]; got = describe(s, full)
        json.dump({os.path.basename(p)[:-4]: got.get(p) for p in full}, open(root + "/words.json", "w")); return
    for i in range(c["n"]):
        a = D.photo(c["w"], c["h"], i, tile=0 if c.get("ext") else 512); q = c["w"] // 16
        for k in range(5): a[:q, k * q:(k + 1) * q] = 240 if i >> k & 1 else 15
        D.write_photo(f"{root}/p{i:03}.{c.get('ext', 'jpg')}", a)


def run(ctx):
    from PIL import Image
    c = ctx.case; root = os.path.dirname(ctx.lib) + "/pics"
    if c.get("real"): return real(ctx, root)
    import numpy as np
    import pixlstash.tagger_plugins.florence2 as F
    ps = sorted(f"{root}/{f}" for f in os.listdir(root)); read_all(root); n = len(ps); out = {}
    if c.get("joy"): return joy(ctx, ps)
    s = service(); step = c.get("chunk", n)
    def batches():
        got = {}
        for i in range(0, n, step): got.update(s.generate_captions_batch(ps[i:i + step]))
        return got
    s.generate_captions_batch(ps[:1]); s.fed.clear(); trim()
    with ctx.peak() as p: got = batches()
    out["peak"] = p.mib; fed = list(s.fed); s.fed.clear(); runs = []
    for _ in range(3): runs.append(cost(batches)[:2]); s.fed.clear()
    wall, cpu = sorted(r[0] for r in runs)[1] / n, sorted(r[1] for r in runs)[1] / n
    out.update({"load": wall, "load_cpu": cpu} if c.get("big") else {"same_load": wall, "same_cpu": cpu})
    if c.get("big") and "chunk" not in c: out["one"] = ctx.time(lambda: s.generate_caption(ps[1]), n=5)
    diffs = []
    for q, im in list(zip(ps, fed))[:6]:  # against a full-size read
        full = F._resize_to_max_dim(Image.open(q).convert("RGB"), max_dim=640); assert full.size == im.size, (q, full.size, im.size)
        diffs.append(float(np.abs(np.asarray(full, np.int16) - np.asarray(im, np.int16)).mean()))
    out["pixel_diff"] = max(diffs); ctx.notes.update(runs=runs, diffs=diffs)
    # each picture gets its own words, also with a file that cannot be read in the middle, and one alone
    bad = os.path.join(ctx.tmp, "broken.jpg"); open(bad, "wb").write(open(ps[0], "rb").read()[:3000]); s.fed.clear()
    mixed = s.generate_captions_batch([ps[2], bad, ps[1], "/nowhere/gone.jpg", ps[0]])
    out["_check"] = dict(words=[got[q] for q in ps], right=[got[q].endswith(f"number {i}.") for i, q in enumerate(ps)].count(True), mixed=[(os.path.basename(k), v) for k, v in mixed.items()], alone=s.generate_caption(ps[3]))
    return out


def joy(ctx, ps):
    """JoyCaption with a stand-in for its language model: only the reading of the pictures is left."""
    from pixlstash.tagger_plugins.joycaption import JoyCaptionPlugin
    class Said(JoyCaptionPlugin): service = None
    p, seen, n = Said.__new__(Said), [], len(ps)
    class S:
        def generate_caption(self, im, *a): seen.append(im.size); return f"number {number(im)}"
        def generate_captions_batch(self, ims, *a): seen.extend(i.size for i in ims); return [f"number {number(i)}" for i in ims]
    Said.service = S(); p.generate_descriptions(ps[:1], {})
    trim()
    with ctx.peak() as m: said = p.generate_descriptions(ps, {})
    tags = p.tag_images(ps, {})
    return dict(peak=m.mib, describe=ctx.time(lambda: p.generate_descriptions(ps, {}), n=3) / n, tag=ctx.time(lambda: p.tag_images(ps, {}), n=3) / n,
                _check=dict(said=[said[q] for q in ps], tags=[[t.tag for t in tags[q]] for q in ps], sizes=sorted(set(map(str, seen)))))


def real_service(ctx):
    os.environ["HF_HOME"] = store(ctx) + "/huggingface"; read_all(os.environ["HF_HOME"])
    from pixlstash.tagger_plugins.florence2 import Florence2Service
    s = Florence2Service("cpu"); s.ensure_ready(); assert s._model is not None; return s


def describe(s, ps):
    return {k: v for i in range(0, len(ps), 2) for k, v in s.generate_captions_batch(ps[i:i + 2]).items()}


def as_png(p):
    from PIL import Image
    q = os.path.dirname(p) + "-png/" + os.path.basename(p)[:-4] + ".png"; os.makedirs(os.path.dirname(q), exist_ok=True); Image.open(p).convert("RGB").save(q, compress_level=1); return q


def real(ctx, root):
    import difflib
    full = json.load(open(root + "/words.json")); s = real_service(ctx)
    ps = [f"{root}/{f}.jpg" for f in full]; describe(s, ps[:2]); wall, cpu, got = cost(lambda: describe(s, ps))
    changed = total = 0
    for p in ps:
        a, b = (full[os.path.basename(p)[:-4]] or "").split(), (got.get(p) or "").split(); total += len(a)
        changed += max(len(a), len(b)) - sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    ctx.notes.update(full=full, got={os.path.basename(k): v for k, v in got.items()}, changed=changed, total=total)
    return dict(whole=wall / len(ps), words_changed=100 * changed / total, _check=dict(described=sum(bool(v) for v in got.values()), of=len(ps)))
