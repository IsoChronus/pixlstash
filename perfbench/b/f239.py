"""The clean-up after every batch on the graphics card's queue: how long it stops the server, and whether memory grows.

No graphics card is needed: the product's own TaskRunner runs stand-in tasks on that queue. A task reads photos, resizes
them and runs small models with random weights on the processor, with the real model libraries loaded.
"""
import gc, os
from _areaD import photo, write_photo
from _c import digest, full_pause, gc_seen, launch, load_models, now, others, settled, watch_gc  # noqa: F401

CLAIM = "The stop after each batch is much shorter: 0.2 to 0.6 s before, under 20 ms now. Old objects are still freed by Python's own full clean-ups."
WRITES = True
C = dict(role="claim", unit="ms")
M = dict(role="guard", unit="MiB", floor=50)
METRICS = {
    # All clean-ups while the batches run, Python's own included, and the time in which an unrelated request waits over 50 ms.
    "clean_up_a_batch": dict(C, need=5, floor=20), "stopped_a_batch": dict(C, need=2, floor=20), "batch": dict(C, need=1.05, floor=20),
    "longest_clean_up": dict(role="guard", unit="ms", floor=20),
    # The most memory during the batches, and what is left after them: ordinary batches, batches that fail,
    # and the worst shape: photos in a reference cycle that is old before the batch ends.
    "peak_mib": M, "left_mib": M, "failing_peak_mib": M, "failing_left_mib": M, "cycles_peak_mib": M, "cycles_left_mib": M,
}
CASES = {
    "small": dict(pictures=2000, tags=2, sets=5, batches=8, photos=4, runs=6),
    # The library's size does not matter here; the number and size of the batches does.
    "long": dict(pictures=2000, tags=2, sets=5, batches=30, photos=8, runs=10),
}


def seed(db, rng, c): settled(db)


def prepare(ctx):
    os.makedirs(os.path.join(ctx.lib, "bench"), exist_ok=True)
    for i in range(8): write_photo(os.path.join(ctx.lib, "bench", f"{i}.jpg"), photo(2000, 1500, i))


def batches(srv, folder, kind, count, photos):
    """*count* tasks one after another through the runner. Gives the answers of the last one."""
    import numpy as np, torch
    from PIL import Image
    from pixlstash.tasks.base_task import BaseTask, QueueType
    from transformers import BartConfig, BartForConditionalGeneration
    if not hasattr(srv, "_bench_text"):
        torch.manual_seed(1)
        srv._bench_text = BartForConditionalGeneration(BartConfig(vocab_size=500, d_model=64, encoder_layers=2, decoder_layers=2, encoder_ffn_dim=128, decoder_ffn_dim=128, encoder_attention_heads=4, decoder_attention_heads=4)).eval()
        for p in srv._bench_models[1].parameters(): torch.nn.init.normal_(p, 0, .02)

    class Batch(BaseTask):
        queue_type = property(lambda self: QueueType.GPU)

        def _run_task(self):
            images = {}
            for i in range(photos):
                with Image.open(os.path.join(folder, f"{i}.jpg")) as im: images[i] = np.asarray(im.convert("RGB")).copy()
            if kind == "cycles":
                images["self"] = images
                made = [[i] for i in range(40000)]; del made
            small = np.stack([np.asarray(Image.fromarray(images[i]).resize((224, 224))) for i in range(photos)])
            with torch.no_grad():
                scores = srv._bench_models[1](torch.from_numpy(small).permute(0, 3, 1, 2).float() / 255)
                words = srv._bench_text.generate(torch.arange(3, 23).repeat(photos, 1), max_new_tokens=24, do_sample=False)
            if kind == "failing": raise ValueError("a photo could not be read")
            return {i: {"tags": [{"tag": int(k), "score": round(float(v), 3)} for v, k in zip(*scores[i].topk(20))], "text": words[i].tolist()} for i in range(photos)}

    class Last(BaseTask):
        queue_type = property(lambda self: QueueType.GPU)
        def _run_task(self): return None
    run, r = srv.vault._task_runner, None
    for _ in range(count):
        try: r = run.submit_and_wait(Batch("bench", {}), 600)
        except RuntimeError: assert kind == "failing"; r = "failed"
    run.submit_and_wait(Last("bench", {}), 600)  # it starts only after the last clean-up
    return r


def left(srv): return gc.collect()


def run(ctx):
    n, photos, out, chk = ctx.case["batches"], ctx.case["photos"], {}, []; folder = os.path.join(ctx.lib, "bench")
    with launch(ctx, "f239") as s:
        c = ctx.login(s)
        ctx.notes["objects"] = s.ask("load_models"); s.ask("batches", folder, "normal", 2, photos); s.ask("left")
        ctx.notes["full_clean_up_ms"] = s.ask("full_pause"); s.ask("watch_gc")
        for kind, name in (("normal", ""), ("failing", "failing_"), ("cycles", "cycles_")):
            count = n if kind == "normal" else n // 2
            s.ask("left"); s.reset_peak(); start = s.mem(); s.ask("gc_seen")
            with others(s, every=.005, client=c) as w: t = now(); r = s.ask("batches", folder, kind, count, photos); ms = (now() - t) * 1e3
            seen = s.ask("gc_seen"); chk.append(digest(r))
            out[name + "peak_mib"], out[name + "left_mib"] = s.mem("VmHWM") - start, s.mem() - start
            ctx.notes[kind] = dict(ms=round(ms), full=sum(1 for g, _ in seen if g == 2), all=len(seen), found_afterwards=s.ask("left"), wait_mean=round(w.mean, 2), wait_longest=round(w.longest))
            if kind == "normal":
                out["clean_up_a_batch"], out["longest_clean_up"], out["batch"] = sum(x for _, x in seen) / count, max(x for _, x in seen), ms / count
                out["stopped_a_batch"] = sum(x for x in w.ms if x > 50) / count
    out["_check"] = chk
    return out
