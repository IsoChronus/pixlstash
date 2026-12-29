"""Why requests are slower while the drawn-face pass loads ahead. A diagnosis with one pair, not a claim: nothing here is judged."""
import contextlib, functools, gc, hashlib, os, subprocess, sys, threading, time
from types import SimpleNamespace as NS
from concurrent.futures import ThreadPoolExecutor
from _b import page, server
import xdrawnface as x
CLAIM = "none: it shows what slows a request while pictures are loaded"
WRITES = True
SECONDS = 6
LOADS = ("none", "t1", "t2", "t3", "t4", "p4", "hash4", "decode4", "after4", "cv4", "face", "quality", "embed")
LOW = ("none", "t4", "n4", "n2", "p4", "np4", "face", "nface")  # n: the loaders have the lowest system priority
CASES = {
    "why": dict(**x.KW, name="why", pictures=264, count=256, batch=64, detector="wait", cores=0, loads=LOADS, runs=1),
    "whylow": dict(**x.KW, name="why", pictures=264, count=256, batch=64, detector="wait", cores=0, loads=LOW, runs=1),
    **{f"gpu{n}": dict(**x.KW, name="gpu", pictures=648, count=640, batch=64, detector="wait", cores=0, workers=n, runs=1) for n in (1, 2, 3, 4)},
    **{f"cpu{n}": dict(**x.KW, name="cpu", pictures=264, count=256, batch=64, detector="network", cores=0, workers=n, runs=1) for n in (1, 2)},
    "two2": dict(**x.KW, name="two", pictures=264, count=256, batch=64, detector="network", cores=2, workers=2, runs=1),
    **{f"gpu{n}low": dict(**x.KW, name="gpu", pictures=648, count=640, batch=64, detector="wait", cores=0, workers=n, low=True, runs=1) for n in (2, 4)},
    **{f"cpu{n}low": dict(**x.KW, name="cpu", pictures=264, count=256, batch=64, detector="network", cores=0, workers=n, low=True, runs=1) for n in (2, 4)},
    "two4low": dict(**x.KW, name="two", pictures=264, count=256, batch=64, detector="network", cores=2, workers=4, low=True, runs=1),
    # What holds up the one slow request of every batch: each case takes one candidate away.
    **{f"gpu{n}{k}": dict(**x.KW, name="cpu" if k == "alone" else "gpu", pictures=648, count=640, batch=64, detector="wait", cores=0, workers=n, without=k, runs=1)
       for n, k in ((1, "watch"), (1, "nogc"), (1, "notrim"), (1, "alone"), (4, "watch"), (4, "nogc"))},
}
G = dict(role="guard", unit="", floor=1)
METRICS = {**{f"{k}_{n}": G for n in dict.fromkeys(LOADS + LOW) for k in ("ms", "p95", "loads")},
           **{k: G for k in (*x.METRICS, "requests", "over100", "over100_save", "longest", "ms_outside_save", "p95_outside_save", "saves_ms", "slow_begin", "slow_end", "gc_n", "gc_ms", "gc_longest", "trim_n", "trim_ms", "slow_gc", "slow_trim")}}
seed, now = x.seed, time.perf_counter
CHILD = """
import os, sys, time
from pixlstash.utils.image_processing.image_utils import ImageUtils
side, seconds, paths = int(sys.argv[1]), float(sys.argv[2]), sys.argv[4:]; os.nice(int(sys.argv[3]))
for p in paths[:3]: ImageUtils.load_image_bgr_reduced(p, side)
print("ready", flush=True); sys.stdin.readline(); end, n = time.perf_counter() + seconds, 0
while time.perf_counter() < end: ImageUtils.load_image_bgr_reduced(paths[n % len(paths)], side); n += 1
print(n, flush=True)
"""


def low(): os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)  # on Linux this is the calling thread alone
def middle(v): return sorted(v)[len(v) // 2]
def high(v): return sorted(v)[int(.95 * len(v))]


def why(ctx):
    import cv2, numpy as np
    import pixlstash.tasks.face_extraction_task as faces
    from PIL import Image
    from sqlalchemy import text
    from pixlstash.db_models.picture import Picture
    from pixlstash.inference.anime_face_detector import MAX_SIDE
    from pixlstash.tasks.face_extraction_task import FaceExtractionTask
    from pixlstash.tasks.image_embedding_task import ImageEmbeddingTask
    from pixlstash.tasks.quality_task import QualityTask
    from pixlstash.utils.image_processing.image_utils import ImageUtils, exif_transposed
    LOADS = ctx.case["loads"]
    with server(ctx) as (srv, client):
        db, times, own = srv.vault.db, {n: [] for n in LOADS}, cv2.getNumThreads()
        rows = db.run_immediate_read_task(lambda s: [tuple(r) for r in s.execute(text("SELECT id, file_path FROM picture ORDER BY id LIMIT 64")).all()])
        paths = [str(ImageUtils.resolve_picture_path(db.image_root, f)) for _, f in rows]; big = bytes(48 << 20)

        def whole(i): ImageUtils.load_image_bgr_reduced(paths[i % 64], MAX_SIDE)
        def decode(i): img = Image.open(paths[i % 64]); img.draft("RGB", (MAX_SIDE, MAX_SIDE)); img.load(); return img
        ready = [decode(i) for i in range(3)]
        def after(i):
            """What follows the decode in load_image_bgr_reduced."""
            arr = np.array(exif_transposed(ready[i % 3]).convert("RGB")); h, w = arr.shape[:2]; s = MAX_SIDE / max(h, w)
            cv2.cvtColor(cv2.resize(arr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR)

        def threads(count, f, init=None):
            """*count* threads load ahead of a detector that takes 6 ms a picture; 1 is develop: load, detect, load."""
            def go(end):
                n = 0
                if count == 1:
                    while now() < end: f(n); time.sleep(.006); n += 1
                    return n
                with ThreadPoolExecutor(count, initializer=init) as pool:
                    while now() < end:
                        for _ in pool.map(f, range(n, n + 16)): time.sleep(.006)
                        n += 16
                return n
            return go

        def apart(end):
            """The same loads in four processes: they take the cores, and share nothing else with a request."""
            for p in children: p.stdin.write("go\n"); p.stdin.flush()
            return sum(int(p.stdout.readline()) for p in children)

        def task(make):
            def go(end):
                n = 0
                while now() < end: t = make(); t.on_queued(); t._preload_thread.join(); n += 64
                return n
            return go

        def lowface(end):
            """Face extraction's own preload, its four threads with the lowest priority."""
            faces.ThreadPoolExecutor = functools.partial(ThreadPoolExecutor, initializer=low)
            try: return work["face"](end)
            finally: faces.ThreadPoolExecutor = ThreadPoolExecutor

        def nothing(end): time.sleep(SECONDS); return 0
        pics = [Picture(id=i, file_path=f) for i, f in rows]
        work = {"none": nothing, **{f"t{n}": threads(n, whole) for n in (1, 2, 3, 4)}, "p4": apart, "np4": apart, "n4": threads(4, whole, low), "n2": threads(2, whole, low), "nface": lowface, "cv4": threads(4, whole),
                "hash4": threads(4, lambda i: hashlib.sha256(big).digest()), "decode4": threads(4, decode), "after4": threads(4, after),
                "face": task(lambda: FaceExtractionTask(db, object(), pics)), "quality": task(lambda: QualityTask(db, pics)), "embed": task(lambda: ImageEmbeddingTask(db, None, rows))}
        out, done = {}, dict.fromkeys(LOADS, 0.)
        for i in range(12): whole(i); client.get(ctx.api + page(limit=50))
        with ctx.quiet():
            for name in (*LOADS, *reversed(LOADS)):
                stop, children = threading.Event(), []
                if name in ("p4", "np4"):
                    children = [subprocess.Popen([sys.executable, "-c", CHILD, str(MAX_SIDE), str(SECONDS), "19" if name == "np4" else "0", *paths[k:k + 12]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for k in range(4)]
                    for p in children: assert p.stdout.readline() == "ready\n"
                cv2.setNumThreads(1 if name == "cv4" else own)
                def ask():
                    while not stop.wait(.05): t = now(); r = client.get(ctx.api + page(limit=50)); times[name].append((now() - t) * 1e3); assert r.status_code == 200, r.text[:300]
                asker = threading.Thread(target=ask, daemon=True); t = now(); asker.start(); n = work[name](t + SECONDS); done[name] += n / (now() - t) / 2; stop.set(); asker.join()
                for p in children: p.communicate()
        for n in LOADS: out.update({f"ms_{n}": middle(times[n]), f"p95_{n}": high(times[n]), f"loads_{n}": done[n]})
        return {**out, "_check": 0}


class Watch:
    """Times every full garbage collection and every malloc_trim of the task runner, and looks at the threads while a request is slow."""

    def __init__(self, without):
        import pixlstash.task_runner as runner
        self.gcs, self.trims, self.other, self.looks, self.asking, self.end = [], [], [], [], None, False
        def on_gc(phase, info):
            if info["generation"] == 2: self.gcs.append([now(), None]) if phase == "start" else self.gcs[-1].__setitem__(1, now())
        self.on_gc = on_gc; gc.callbacks.append(on_gc)
        real = runner.ctypes.CDLL("libc.so.6").malloc_trim
        def trim(n): t = now(); r = real(n); self.trims.append((t, now())); return r
        if without == "nogc": runner.gc = NS(collect=lambda: 0)
        runner.ctypes = NS(CDLL=lambda name: NS(malloc_trim=None if without == "notrim" else trim))
        submit = runner.TaskRunner.submit
        def sent(self_, task): t = now(); r = submit(self_, task); self.other.append((t, now(), task.type)); return r
        runner.TaskRunner.submit = sent; self.thread = threading.Thread(target=self.look, daemon=True); self.thread.start()

    def look(self):
        """Every 20 ms: while one request lasts over 80 ms, where does each busy thread stand? A gap in the looks means that nobody could run."""
        last = now()
        while not self.end:
            time.sleep(.02); t, began = now(), self.asking; gap, last = t - last, now()
            if began is None or t - began < .08 or len(self.looks) >= 60: continue
            names, seen = {v.ident: v.name for v in threading.enumerate()}, []
            for ident, f in sys._current_frames().items():
                if ident == threading.get_ident(): continue
                top, own = f, f
                while own and "/pixlstash/" not in own.f_code.co_filename: own = own.f_back
                at = lambda v: f"{os.path.basename(v.f_code.co_filename)}:{v.f_lineno}:{v.f_code.co_name}" if v else "-"
                if top.f_code.co_name not in ("wait", "_worker", "select", "worker"): seen.append(f"{names.get(ident)}|{at(top)}|{at(own)}")
            self.looks.append([round(began, 3), round((t - began) * 1e3), round(gap * 1e3), seen])

    def close(self): self.end = True; self.thread.join(); gc.callbacks.remove(self.on_gc)


def run(ctx):
    if ctx.case["name"] == "why": return why(ctx)
    from pixlstash.tasks.drawn_face_task import DrawnFaceTask
    from pixlstash.tasks.face_extraction_task import FaceExtractionTask
    import pixlstash.tasks.drawn_face_task as drawn
    if ctx.case.get("low") and hasattr(drawn, "ThreadPoolExecutor"): drawn.ThreadPoolExecutor = functools.partial(ThreadPoolExecutor, initializer=low)
    FaceExtractionTask._PRELOAD_WORKERS = ctx.case["workers"]  # the branch takes its thread count from here; develop loads one by one
    asked, saves, real, persist = [], [], x.server, DrawnFaceTask.persist
    watch = Watch(ctx.case["without"]) if "without" in ctx.case else None

    @contextlib.contextmanager
    def watched(ctx):
        with real(ctx) as (srv, client):
            get = client.get
            def timed(*a, **k):
                t = now()
                if watch: watch.asking = t
                r = get(*a, **k); asked.append((t, now()))
                if watch: watch.asking = None
                return r
            client.get = timed; yield srv, client

    def save(session, found): t = now(); r = persist(session, found); saves.append((t, now())); return r
    x.server, DrawnFaceTask.persist = watched, staticmethod(save)
    out = x.run(ctx); saves, asked = saves[1:], asked[1:]  # the first of each is the warm-up
    ms = [(b - a) * 1e3 for a, b in asked]; beside = [any(a < d and b > c for c, d in saves) for a, b in asked]
    near = [min(saves, key=lambda v: abs(v[0] - a)) for a, b in asked if b - a > .1]; slow = [v for v in asked if v[1] - v[0] > .1]
    calm = [m for m, s in zip(ms, beside) if not s]
    if watch:
        watch.close(); zero, last = asked[0][0], asked[-1][1]
        inside = lambda v: [(a, b) for a, b, *_ in v if b and a >= zero and a <= last]
        share = lambda v: sum(max(0, min(b, d) - max(a, c)) for a, b in slow for c, d in v) / max(1e-9, sum(b - a for a, b in slow))
        full, trims = inside(watch.gcs), inside(watch.trims); r = lambda v: [[round((a - zero) * 1e3), round((b - a) * 1e3)] for a, b in v]
        out.update(gc_n=len(full), gc_ms=middle([(b - a) * 1e3 for a, b in full] or [0]), gc_longest=max([(b - a) * 1e3 for a, b in full] or [0]), trim_n=len(trims),
                   trim_ms=middle([(b - a) * 1e3 for a, b in trims] or [0]), slow_gc=share(full), slow_trim=share(trims), objects=len(gc.get_objects()),
                   trace=dict(slow=r(slow), save=r(saves), gc=r(full), trim=r(trims), sent=[[round((a - zero) * 1e3), round((b - a) * 1e3), k] for a, b, k in watch.other if a >= zero], looks=[[round((v[0] - zero) * 1e3), *v[1:]] for v in watch.looks]))
    return {**out, "requests": len(ms), "over100": sum(m > 100 for m in ms), "over100_save": sum(m > 100 and s for m, s in zip(ms, beside)), "longest": max(ms),
            "ms_outside_save": middle(calm), "p95_outside_save": high(calm), "saves_ms": middle([(d - c) * 1e3 for c, d in saves]),
            **({"slow_begin": middle([(a - c) * 1e3 for (a, b), (c, d) in zip(slow, near)]), "slow_end": middle([(b - d) * 1e3 for (a, b), (c, d) in zip(slow, near)])} if slow else {"slow_begin": 0, "slow_end": 0})}
