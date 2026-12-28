"""The built-in tagger: how many pictures it hands to the model at a time, and what that is worth on a processor."""
import os, threading, time
from types import SimpleNamespace as N
from _areaF import cost, models, now, rss, test_pictures
CLAIM = "The default tagger now works on several pictures at once, 8 of them on a processor; before it took them one by one unless WD14 was loaded"
LIBRARY = False
CASES = {
    "calls": dict(n=64, runs=3),       # counted with a stand-in model: processor, a card with the default 4 GB budget, a card without a budget
    "real": dict(real=True, runs=6),   # the real tagger, one tag task of 8 pictures, as the product makes them without a graphics card
}
METRICS = {
    "calls_cpu": dict(role="claim", need=4, unit="calls", floor=8), "calls_card": dict(role="claim", need=4, unit="calls", floor=8), "calls_card_no_budget": dict(role="claim", need=4, unit="calls", floor=8),
    "calls_wd14": dict(role="guard", unit="calls", floor=1), "calls_mac": dict(role="claim", need=4, unit="calls", floor=8),
    "tag": dict(role="claim", need=1.1, unit="ms/pic", floor=50), "tag_cpu": dict(role="guard", unit="ms/pic", floor=100),
    "stop_wait": dict(role="guard", unit="ms", floor=500), "peak": dict(role="guard", unit="MiB", floor=100), "score_diff": dict(role="guard", unit="of 1", floor=.003),
}


def workflow(service, device="cpu", budget=None, wd14=1):
    """The product's tag workflow for a computer with this device. Only the numbers of the engine are stand-ins."""
    from pixlstash.inference.engine import InferenceEngine
    from pixlstash.inference.workflows.tagging import TaggingWorkflow
    from pixlstash.utils.vram_utils import vram_limited_batch_cap as cap
    e = N(device=device, pixlstash_tagger_service=service, wd14_service=N(batch_capacity=lambda: wd14), vram_budget=N(limited_batch_cap=lambda base_mb, per_item_mb: cap(budget, device, base_mb, per_item_mb)))
    e.max_concurrent_images = lambda: InferenceEngine.max_concurrent_images(e); return TaggingWorkflow(e, use_wd14=wd14 > 1, use_pixlstash_tagger=True)


def prepare(ctx):
    from PIL import Image
    d = os.path.dirname(ctx.lib) + "/pics"
    if ctx.case.get("real"): models(ctx, "tagger"); test_pictures(ctx, d, scale=1); return
    os.makedirs(d)
    for i in range(ctx.case["n"]):  # eight upright bars: white where the bit of i is set
        im = Image.new("RGB", (640, 480)); [im.paste((255, 255, 255), (80 * b, 0, 80 * b + 80, 480)) for b in range(8) if i >> b & 1]; im.save(f"{d}/p{i:02}.png", compress_level=1)
    open(f"{d}/p20.png", "w").write("not a picture")


def run(ctx):
    import torch
    from pixlstash.tagger_plugins.pixlstash_tagger import PixlStashTaggerService
    d = os.path.dirname(ctx.lib) + "/pics"
    if ctx.case.get("real"): return real(ctx, d)
    ps = sorted(f"{d}/{f}" for f in os.listdir(d)); calls, out, right = [], {}, {}
    def model(x): calls.append(len(x)); return torch.stack([x[:, :, 100:400, 72 * b + 10:72 * b + 60].mean((1, 2, 3)) for b in range(8)], 1) * 5
    for name, how in dict(cpu={}, card=dict(device="cuda", budget=4096), card_no_budget=dict(device="cuda"), wd14=dict(device="cuda", budget=4096, wd14=64), mac=dict(device="mps", budget=8192)).items():
        s = PixlStashTaggerService("cpu", "none", lambda: w.effective_pixlstash_tagger_batch_size()); w = workflow(s, **how)
        s._model, s._labels, s._transform = model, [f"bit {b}" for b in range(8)], True; calls.clear(); scores = {}
        tags = w._tag_images_custom(ps, out_raw_scores=scores); first = list(calls); plain = w._tag_images_custom(ps[:9])
        want = {p: [f"bit {b}" for b in range(8) if i >> b & 1] for i, p in enumerate(ps) if i != 20}
        ctx.notes[name] = dict(batches=first, task=w.suggested_task_size()); out["calls_" + name] = len(first)
        right[name] = [tags == want, plain == {p: want[p] for p in ps[:9]}, len(scores)]
    return {**out, "_check": right}


def real(ctx, d):
    from PIL import Image
    from f287 import apart, odds, tagger
    ps = test_pictures(ctx, d, scale=1); s = tagger(ctx, lambda: w.effective_pixlstash_tagger_batch_size()); w = workflow(s)
    ready = {p: w.full_pass_input(Image.open(p).convert("RGB")) for p in ps}; w._tag_images_custom(ps[:1], preloaded_images=ready)
    with ctx.peak() as p: w._tag_images_custom(ps, preloaded_images=ready, out_raw_scores={})
    runs = [cost(lambda: w._tag_images_custom(ps, preloaded_images=ready, out_raw_scores={})) for _ in range(2)]
    _, scores = s.tag_and_score_items(list(ready.items()), min_confidence=0.0); alone = odds(s, ready.values(), together=False)
    # the app is closed 0.3 s after the model began: how long until the task lets go
    began, stop, inner, sizes = threading.Event(), threading.Event(), s._model, []
    def model(x): sizes.append(len(x)); began.set(); return inner(x)
    s._model = model; t = threading.Thread(target=lambda: w._tag_images_custom(ps, stop_event=stop, preloaded_images=ready)); t.start(); began.wait(120); time.sleep(.3); stop.set(); a = now(); t.join(); waited = (now() - a) * 1e3
    ctx.notes.update(runs=[r[:2] for r in runs], arch=s._arch, batches_until_stop=sizes, task=w.suggested_task_size(), tags=runs[0][2], held=rss("VmRSS"))
    return dict(tag=min(r[0] for r in runs) / len(ps), tag_cpu=min(r[1] for r in runs) / len(ps), peak=p.mib, stop_wait=waited, score_diff=apart(s, alone, [scores[k] for k in ready]), _check=runs[0][2])
