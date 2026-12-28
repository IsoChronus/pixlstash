"""Face finding: the memory that the pack holds once it is loaded, on a computer without a graphics card."""
import os
from types import SimpleNamespace as N
from _areaF import cost, models, read_all, rss, store, test_pictures, trim
CLAIM = "the three other models took about 150 MB of graphics memory or main memory for as long as the pack was loaded; PixlStash now loads only the two models it needs"
LIBRARY = False
CASES = {"real": dict(runs=10)}  # the real buffalo_l pack and the repository's own test pictures
METRICS = {
    "held": dict(role="claim", need=1.3, unit="MiB", floor=50), "held_after_use": dict(role="claim", need=1.2, unit="MiB", floor=50), "spare_held": dict(role="claim", need=1.3, unit="MiB", floor=50),
    "peak": dict(role="guard", unit="MiB", floor=30), "load": dict(role="guard", unit="ms", floor=200), "load_cpu": dict(role="guard", unit="ms", floor=200), "faces": dict(role="guard", unit="ms/pic", floor=10),
}


def prepare(ctx): models(ctx, "faces"); test_pictures(ctx, os.path.dirname(ctx.lib) + "/pics")


def run(ctx):
    import cv2, numpy, onnxruntime, torch  # noqa: F401 - loaded before the count starts
    from insightface.app import FaceAnalysis  # noqa: F401
    from pixlstash.tasks.face_extraction_task import FaceExtractionTask as T
    from pixlstash.utils.insightface_model_utils import set_insightface_root
    import _areaD as D
    d = store(ctx) + "/insightface"; read_all(d); set_insightface_root(d); engine = N(insightface_model_pack="buffalo_l", force_cpu=True, vram_budget=None)
    pics = [cv2.imread(p) for p in test_pictures(ctx, os.path.dirname(ctx.lib) + "/pics")]; pics = [cv2.resize(p, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) for p in pics for k in [min(1, 1024 / max(p.shape))]]
    trim(); base = rss()
    with ctx.peak() as p: load, load_cpu, app = cost(lambda: T.get_or_init_insightface(engine))
    raw = rss() - base; trim(); held = rss() - base
    T.detect_faces_in_images(app, pics[:1]); wall, _, found = cost(lambda: T.detect_faces_in_images(app, pics)); trim(); used = rss() - base
    trim(); base = rss(); spare = T.get_or_init_insightface(engine, cpu_spillover=True); trim(); more = rss() - base  # the second copy, for work that a full card hands to the processor
    again = T.detect_faces_in_images(spare, pics)
    ctx.notes.update(models=sorted(app.models), spare=sorted(spare.models), before_trim=raw, digest=D.digest([[[f.bbox.tolist(), f.embedding.tolist()] for f in fs] for fs in found]))
    show = lambda r: [[[round(float(v)) for v in f.bbox] + [f.kps is not None, len(f.embedding)] for f in fs] for fs in r]
    return dict(held=held, held_after_use=used, spare_held=more, peak=p.mib, load=load, load_cpu=load_cpu, faces=wall / len(pics),
                _check=dict(found=show(found), spare=show(again) == show(found), two={"detection", "recognition"} <= set(app.models), finder=app.det_model is app.models["detection"]))
