"""The drawn-face pass: four threads decode the pictures of a batch while the detector works through them in order."""
import os, threading, time
from _b import digest, page, server
CLAIM = "with a graphics card the drawn-face pass over 640 pictures takes at most 1/1.6 of the time and lets other work on the card start sooner; without one it is at least 1.2 times faster"
WRITES = True
KW = dict(tags=2, embeddings=False)
# *batch*: pictures in one task. *detector*: "wait" stands for a graphics card, 6 ms a picture; "network" has the layers of
# the real model with random weights and runs on the CPU. *cores*: the process is held to that many cores, 0 is all of them.
CASES = {
    "one": dict(**KW, name="one", pictures=29, count=21, batch=1, detector="wait", cores=0, runs=8),
    "two": dict(**KW, name="two", pictures=264, count=256, batch=64, detector="network", cores=2, runs=6),
    "cpu": dict(**KW, name="cpu", pictures=264, count=256, batch=64, detector="network", cores=0, runs=6),
    "gpu": dict(**KW, name="gpu", pictures=648, count=640, batch=64, detector="wait", cores=0, runs=7),
}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "ms_pass_gpu": C(1.6, 5000), "ms_hold_gpu": C(1.6, 500), "ms_wait_gpu": C(1.4, 500), "ms_pass_cpu": C(1.2, 5000),
    "ms_pass_two": G(1000), "ms_one": G(5), "ms_request": G(5), "ms_request_p95": G(15), "peak": G(150, "MiB"),
}
KINDS = (("jpg", 4000, 3000, dict(quality=92)), ("png", 1216, 1216, {}), ("webp", 1216, 1216, dict(quality=90)))
EACH = 8  # different files of a kind; the pictures share them, so the library stays small enough to copy for every run


def seed(db, rng, case):
    """Photos of 12 megapixels as JPEG and of 1.5 as PNG and WebP, in turn. Every picture has a face row, every second one only the "no face" row."""
    import _areaD
    from PIL import Image
    folder = os.path.join(next(r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main").split("/lib/")[0], "lib/images")
    os.makedirs(folder, exist_ok=True)
    for ext, w, h, how in KINDS:
        for k in range(EACH): Image.fromarray(_areaD.photo(w, h, k, 6, 0)).save(os.path.join(folder, f"drawn_{k}.{ext}"), **how)
    for i in range(1, case["pictures"] + 1):
        ext, w, h, _ = KINDS[i % 3]; name = f"drawn_{i // 3 % EACH}.{ext}"
        db.execute("UPDATE picture SET file_path=?, format=?, width=?, height=?, size_bytes=?, drawn_faces_checked=NULL WHERE id=?", (name, "JPEG" if ext == "jpg" else ext.upper(), w, h, os.path.getsize(os.path.join(folder, name)), i))
        db.execute("INSERT INTO face(picture_id, frame_index, face_index, bbox) VALUES(?,0,?,?)", (i, -1, None) if i % 2 else (i, 0, "[100, 100, 400, 400]"))
    if case["detector"] == "network": network(os.path.join(os.path.dirname(folder), "standin.onnx"))


def network(path):
    """An ONNX file with the layers of YOLOv8n (one class, fused, random weights): 3.0 million parameters, as the real detector."""
    import numpy as np, onnx
    from onnx import TensorProto as T, helper as h, numpy_helper as nh
    rng, nodes, inits, count = np.random.default_rng(0), [], [], iter(range(1, 10**6))
    def name(): return f"t{next(count)}"
    def const(a): n = name(); inits.append(nh.from_array(a, n)); return n
    def ints(*v): return const(np.array(v, np.int64))
    def op(kind, inputs, **attrs): out = name(); nodes.append(h.make_node(kind, inputs, [out], **attrs)); return out
    def cat(*parts, axis=1): return op("Concat", list(parts), axis=axis)
    def conv(x, ci, co, k=1, s=1, act=True):
        w = const((rng.standard_normal((co, ci, k, k)) * .02).astype(np.float32))
        y = op("Conv", [x, w, const(np.zeros(co, np.float32))], kernel_shape=[k, k], strides=[s, s], pads=[k // 2] * 4)
        return op("Mul", [y, op("Sigmoid", [y])]) if act else y
    def c2f(x, ci, co, n, add):
        c = co // 2; y = conv(x, ci, co); parts = [name(), name()]
        nodes.append(h.make_node("Split", [y, ints(c, c)], list(parts), axis=1))
        for _ in range(n):
            z = conv(conv(parts[-1], c, c, 3), c, c, 3); parts.append(op("Add", [z, parts[-1]]) if add else z)
        return conv(cat(*parts), (2 + n) * c, co)
    def up(x): return op("Resize", [x, "", const(np.array([1, 1, 2, 2], np.float32))], mode="nearest", coordinate_transformation_mode="asymmetric", nearest_mode="floor")
    x = c2f(conv(conv("images", 3, 16, 3, 2), 16, 32, 3, 2), 32, 32, 1, True)
    p3 = c2f(conv(x, 32, 64, 3, 2), 64, 64, 2, True); p4 = c2f(conv(p3, 64, 128, 3, 2), 128, 128, 2, True)
    pools = [conv(c2f(conv(p4, 128, 256, 3, 2), 256, 256, 1, True), 256, 128)]
    for _ in range(3): pools.append(op("MaxPool", [pools[-1]], kernel_shape=[5, 5], strides=[1, 1], pads=[2] * 4))
    p5 = conv(cat(*pools), 512, 256)
    n4 = c2f(cat(up(p5), p4), 384, 128, 1, False); n3 = c2f(cat(up(n4), p3), 192, 64, 1, False)
    m4 = c2f(cat(conv(n3, 64, 64, 3, 2), n4), 192, 128, 1, False); m5 = c2f(cat(conv(m4, 128, 128, 3, 2), p5), 384, 256, 1, False)
    flat, dist, four, bins, outs = ints(0, 0, -1), ints(0, 4, 16, -1), ints(0, 4, -1), const(np.arange(16, dtype=np.float32).reshape(1, 16, 1, 1)), []
    for feat, c in ((n3, 64), (m4, 128), (m5, 256)):
        box = conv(conv(conv(feat, c, 64, 3), 64, 64, 3), 64, 64, act=False); face = conv(conv(conv(feat, c, 64, 3), 64, 64, 3), 64, 1, act=False)
        d = op("Transpose", [op("Reshape", [op("Reshape", [box, flat]), dist])], perm=[0, 2, 1, 3])
        d = op("Conv", [op("Softmax", [d], axis=1), bins], kernel_shape=[1, 1])
        outs.append(cat(op("Reshape", [d, four]), op("Sigmoid", [op("Reshape", [face, flat])])))
    nodes.append(h.make_node("Concat", outs, ["output0"], axis=2))
    graph = h.make_graph(nodes, "standin", [h.make_tensor_value_info("images", T.FLOAT, [1, 3, "h", "w"])], [h.make_tensor_value_info("output0", T.FLOAT, [1, 5, "n"])], inits)
    m = h.make_model(graph, opset_imports=[h.make_opsetid("", 14)], ir_version=8); onnx.checker.check_model(m); onnx.save(m, path)


def run(ctx):
    case, out, now = ctx.case, {}, time.perf_counter
    if case["cores"]:
        # Every second number: neighbours are often two halves of one core. Set before the libraries start their threads.
        have = sorted(os.sched_getaffinity(0)); os.sched_setaffinity(0, set((have[::2] if len(have) >= 2 * case["cores"] else have)[:case["cores"]]))
    import numpy as np
    from sqlalchemy import text
    from pixlstash.db_models.picture import Picture
    from pixlstash.inference.anime_face_detector import AnimeFaceDetector
    from pixlstash.tasks.base_task import BaseTask, QueueType, TaskPriority
    from pixlstash.tasks.drawn_face_task import DrawnFaceTask
    from pixlstash.tasks.missing_drawn_face_finder import MissingDrawnFaceFinder
    session, detect, sizes = None, AnimeFaceDetector.detect, []
    if case["detector"] == "network":
        import onnxruntime as ort
        # ONNX Runtime places its own threads, so the limit on the cores alone does not reach it. 0 is its default, as in the product.
        o = ort.SessionOptions(); o.intra_op_num_threads = case["cores"]
        session = ort.InferenceSession(os.path.join(ctx.lib, "standin.onnx"), o, providers=["CPUExecutionProvider"])

    def stand_in(_session, img):
        """Take the time of a detector, then answer with one or two boxes whose places follow from the picture."""
        if session is None: time.sleep(.006)
        else: detect(session, img)
        h, w = img.shape[:2]; sizes.append((h, w)); v = img[::41, ::37].astype(np.int64); s = int((v * np.arange(1, v.size + 1).reshape(v.shape)).sum()); side = min(h, w) // 4
        return [[float(x), float(y), float(x + side), float(y + side), .9 - k / 10] for k in range(1 + s % 2) for x, y in [((s // (7 + k)) % (w - side), (s // (101 + k)) % (h - side))]]

    AnimeFaceDetector.session = classmethod(lambda cls, engine, cpu=False: session); AnimeFaceDetector.detect = staticmethod(stand_in)
    DrawnFaceTask.BATCH_SIZE = case["batch"]
    with server(ctx) as (srv, client):
        runner, db = srv.vault._task_runner, srv.vault.db
        done, errors, holds, waits, times, stop, real = threading.Event(), [], [], [], [], threading.Event(), DrawnFaceTask._run_task

        class Other(BaseTask):
            """Another task for the graphics card, sent when a batch has just begun. It does nothing."""
            queue_type, priority = QueueType.GPU, TaskPriority.HIGH
            def _run_task(self): waits.append((now() - self.sent) * 1e3)

        def timed(self):
            if case["name"] == "gpu": o = Other("OtherTask"); o.sent = now(); runner.submit(o)
            t = now(); r = real(self); holds.append((now() - t) * 1e3); return r

        def on_done(task, error):
            if task.type == "DrawnFaceTask": errors.extend([error] if error else []); done.set()

        def through(task): done.clear(); runner.submit(task); assert done.wait(600), "the task did not end"; assert not errors, errors

        def ask():
            while not stop.wait(.05): t = now(); r = client.get(ctx.api + page(limit=50)); times.append((now() - t) * 1e3); assert r.status_code == 200, r.text[:300]

        runner.add_task_complete_callback(on_done)
        # The last eight pictures warm up both the loader and the detector. The finder does not see them again.
        rest = db.run_immediate_read_task(lambda s: [tuple(r) for r in s.execute(text("SELECT id, file_path FROM picture WHERE id > :n"), {"n": case["count"]}).all()])
        through(DrawnFaceTask(db, object(), [Picture(id=i, file_path=f) for i, f in rest])); client.get(ctx.api + page(limit=50)); sizes.clear()
        DrawnFaceTask._run_task = timed
        finder, batches, asker = MissingDrawnFaceFinder(db, object), 0, threading.Thread(target=ask, daemon=True)
        with ctx.quiet(), ctx.peak() as p:
            if case["name"] != "one": asker.start()
            t = now()
            while (task := finder.find_task()) is not None: through(task); finder.on_task_complete(task, None); batches += 1
            took = (now() - t) * 1e3; stop.set()
            if case["name"] != "one": asker.join()
        assert len(sizes) == case["count"] and len(holds) == batches == -(-case["count"] // case["batch"]), (len(sizes), len(holds), batches)
        middle = lambda x: sorted(x)[len(x) // 2]
        if case["name"] == "one": out["ms_one"] = middle(holds)
        else: out.update({"ms_pass_" + case["name"]: took, "ms_request": middle(times), "ms_request_p95": sorted(times)[int(.95 * len(times))], "peak": p.mib})
        if case["name"] == "gpu":
            end = now() + 30
            while len(waits) < batches and now() < end: time.sleep(.05)
            assert len(waits) == batches, (len(waits), batches); out.update(ms_hold_gpu=middle(holds), ms_wait_gpu=max(waits))
        ctx.notes.update(holds=[round(x) for x in holds], waits=[round(x) for x in waits], requests=len(times), cores=len(os.sched_getaffinity(0)))
        rows = db.run_immediate_read_task(lambda s: [[tuple(map(str, r)) for r in s.execute(text(q)).all()] for q in (
            "SELECT picture_id, frame_index, face_index, bbox, detail_bbox, model_pack FROM face ORDER BY picture_id, frame_index, face_index",
            "SELECT id, drawn_faces_checked, thumbnail_width, thumbnail_height, square_crop_x, square_crop_y, square_crop_side FROM picture ORDER BY id")])
        assert all(r[1] != "None" for r in rows[1]), "a picture was not checked"
        return {**out, "_check": {"faces": len(rows[0]), "rows": digest(rows[0]), "pictures": digest(rows[1]), "sizes": digest(sizes)}}
