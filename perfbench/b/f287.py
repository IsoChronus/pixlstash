"""The built-in tagger: what it costs to make the model's input from the pictures of one batch.

`card_*` is the way to a graphics card without the card: torch's "meta" device takes the tensors and does nothing, so only the processor's part is left. The copy to a real card is not measured."""
import io, os
from _areaF import cost, models, now, read_all, store, test_pictures
CLAIM = "For 64 pictures of 1024 x 768 resized to 576, the processor work per batch fell from about 570 ms to 390 ms in a CPU benchmark; tags and scores do not change"
LIBRARY = False
CASES = {
    "text": dict(n=64, batch=64, w=1024, h=768, claim=True, runs=10),           # the case in the PR's text
    "ready": dict(n=64, batch=64, w=576, h=576, claim=True, runs=10),           # what the tag task hands over: it has resized its pictures before
    "crops": dict(n=64, batch=64, w=320, h=320, size=320, claim=True, runs=8),  # the face crops, also resized before
    "single": dict(n=32, batch=1, w=576, h=576, runs=8),                        # develop's own batch while WD14 is not loaded: nothing to share
    "big": dict(n=8, batch=8, w=4000, h=3000, runs=8),                          # the resize is nearly all of the work
    "real": dict(real=True, runs=4),                                            # the real tagger on the processor: share of the whole time, change in the scores
}
METRICS = {
    "cpu": dict(role="claim", need=1.3, unit="ms/pic", floor=.5), "wall": dict(role="claim", need=1.3, unit="ms/pic", floor=.5),
    "card_cpu": dict(role="claim", need=1.3, unit="ms/pic", floor=.5), "card_wall": dict(role="claim", need=1.3, unit="ms/pic", floor=.5),
    "same_cpu": dict(role="guard", unit="ms/pic", floor=.5), "same_wall": dict(role="guard", unit="ms/pic", floor=.5),
    "same_card_cpu": dict(role="guard", unit="ms/pic", floor=.5), "same_card_wall": dict(role="guard", unit="ms/pic", floor=.5),
    "peak": dict(role="guard", unit="MiB", floor=20), "whole": dict(role="guard", unit="ms/pic", floor=100), "score_diff": dict(role="guard", unit="of 1", floor=.0005),
}
LABELS = 100


def service(batch, device="cpu"):
    """The product's tagger with a model that finds nothing, at once."""
    import torch
    from pixlstash.tagger_plugins.pixlstash_tagger import PixlStashTaggerService
    s = PixlStashTaggerService(device, "none", lambda: batch); s.keep, s.fed = False, []
    def model(x):
        if s.keep: s.fed.append(x.clone())
        s.shape = tuple(x.shape), str(x.dtype); return torch.full((len(x), LABELS), -9.0)
    s._model, s._labels, s._transform, s._dtype = model, [f"label {i}" for i in range(LABELS)], True, torch.float16 if device == "meta" else torch.float32
    return s


def prepare(ctx):
    if ctx.case.get("real"): models(ctx, "tagger"); test_pictures(ctx, os.path.dirname(ctx.lib) + "/pics", scale=1)


def run(ctx):
    import torch
    from PIL import Image
    c = ctx.case
    if c.get("real"): return real(ctx)
    import _areaD as D
    size = c.get("size", 576); some = [Image.fromarray(D.photo(c["w"], c["h"], i)) for i in range(min(c["n"], 16))]
    items = [(f"p{i:02}", some[i % len(some)]) for i in range(c["n"])]; out = {}; same = "" if c.get("claim") else "same_"
    host, card = service(c["batch"]), service(c["batch"], "meta")
    for s in (host, card): s.tag_and_score_items(items[:1], image_size=size)
    with ctx.peak() as p: host.tag_and_score_items(items, image_size=size)
    out["peak"] = p.mib
    for name, s in (("", host), ("card_", card)):
        runs = [cost(lambda: s.tag_and_score_items(items, image_size=size))[:2] for _ in range(5)]; ctx.notes[name or "host"] = runs
        out[f"{same}{name}wall"], out[f"{same}{name}cpu"] = sorted(r[0] for r in runs)[2] / c["n"], sorted(r[1] for r in runs)[2] / c["n"]
    host.keep = True; tags = host.tag_items(items, image_size=size); fed = torch.cat(host.fed); step = host._get_transform(size)
    off = max(float((fed[i] - step(im)).abs().max()) for i, (_, im) in enumerate(items)) * 255 * .229  # in steps of 0 to 255
    b = io.BytesIO(); some[0].save(b, "JPEG", quality=92); t = now(); [Image.open(b).convert("RGB") for _ in range(5)]
    ctx.notes.update(off=off, card=card.shape, decode_ms=(now() - t) * 200)
    return {**out, "_check": dict(input_right=off < .001, shape=list(fed.shape), kind=str(fed.dtype), card=list(card.shape[0]), tagged=len(tags), empty=not any(tags.values()))}


def tagger(ctx, batch):
    from pixlstash.tagger_plugins.pixlstash_tagger import PixlStashTaggerService
    d = store(ctx) + "/tagger"; read_all(d); s = PixlStashTaggerService("cpu", d, batch); s.init(); assert s.is_loaded(); return s


def odds(s, pictures, together=True):
    """What the model says about pictures that the old torchvision steps prepared: {label: probability} for each."""
    import torch
    step = s._get_transform(s._image_size_full); x = torch.stack([step(im) for im in pictures])
    with torch.inference_mode(): y = torch.cat([torch.sigmoid(s._model(b)) for b in ([x] if together else x.split(1))]).numpy()
    return y


def apart(s, want, scores):
    """The largest difference between *want* and what the product reports; a label is reported by its natural name, the highest of its spellings."""
    from pixlstash.tagger_plugins.pixlstash_tagger import sanitise_tag
    worst = 0.0
    for row, got in zip(want, scores):
        best = {}
        for label, p in zip(s._labels, row):
            k = sanitise_tag(label)
            if k: best[k] = max(best.get(k, 0.0), float(p))
        worst = max([worst, *(abs(best[k] - v) for k, v in got.items())])
    return worst


def real(ctx):
    from PIL import Image
    ps = test_pictures(ctx, os.path.dirname(ctx.lib) + "/pics", scale=1); s = tagger(ctx, lambda: len(ps)); items = [(os.path.basename(p), Image.open(p).convert("RGB")) for p in ps]
    s.tag_items(items[:1]); wall, cpu, (tags, scores) = cost(lambda: s.tag_and_score_items(items, min_confidence=0.0)); want = odds(s, [im for _, im in items])
    ctx.notes.update(cpu=cpu / len(ps), tags=tags, labels=len(s._labels), arch=s._arch)
    return dict(whole=wall / len(ps), score_diff=apart(s, want, [scores[k] for k, _ in items]), _check=tags)
