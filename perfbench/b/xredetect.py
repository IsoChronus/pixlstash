"""Detect faces again: frames are detected in small groups while the pictures load, and are not all kept until the last one is loaded."""
import os, shutil, threading, time
from types import SimpleNamespace as NS
from _b import digest, page, server
import _nets
CLAIM = "detecting faces again on 100 clips or 1,000 pictures needs a third of the memory or less, and takes no longer"
WRITES = True
KW = dict(pictures=1100, tags=2, embeddings=False)
FEW = dict(tags=2, embeddings=False, name="few", first=[1], count=10, clips=True)
# *first*, *count*: the picture ids of one request. The ids from 1001 on are only for the request that warms up.
# The "few" cases look for a loss with a small selection. There two networks do the work of the face models on the CPU, as on a computer without a graphics
# card, where going back and forth between loading and detecting could cost time. *cores*: the process is held to that many cores, 0 is all of them.
CASES = {
    "ten": dict(**KW, name="ten", first=list(range(1, 311, 10)), count=10, clips=False, runs=12),
    "stills": dict(**KW, name="stills", first=[1], count=1000, clips=False, runs=8),
    "clips": dict(**KW, name="clips", first=[1], count=100, clips=True, runs=8),
    "few": dict(**FEW, pictures=2000, cores=0, runs=10),
    "few20": dict(**FEW, pictures=20_000, cores=0, runs=10),
    "few100": dict(**FEW, pictures=100_000, cores=0, runs=10),
    "few2": dict(**FEW, pictures=2000, cores=2, runs=10),
    "few4k": dict(**FEW, pictures=2000, cores=0, size=(3840, 2160), runs=10),
}


def C(need, floor, unit="MiB"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "peak_clips": C(3, 1000), "peak_stills": C(3, 300),
    "ms_clips": G(1000), "ms_stills": G(1000), "ms_ten": G(100), "peak_ten": G(30, "MiB"),
    "peak_later": C(1.5, 100), "peak_first": G(30, "MiB"), "ms_first": G(100), "ms_later": G(100), "ms_request": G(5), "ms_request_p95": G(15),
}


def seed(db, rng, case):
    """Pictures of about 1 megapixel, or 1080p clips of 31 frames, of which the product looks at four. No two pictures are the same; ten clips are, ten times."""
    import cv2, numpy as np
    folder = os.path.join(next(r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main").split("/lib/")[0], "lib/images")
    os.makedirs(folder, exist_ok=True)
    w, h = case.get("size") or ((1920, 1080) if case["clips"] else (832, 1216))
    noise = lambda cell: cv2.resize(rng.integers(0, 256, (h // cell + 2, w // cell + 2, 3), dtype=np.uint8), (w, h), interpolation=cv2.INTER_CUBIC)
    base = cv2.addWeighted(noise(160), .85, noise(8), .15, 0)
    last = max(case["first"]) + case["count"] - 1
    for i in [*range(1, last + 1), 1001, 1002]:
        name = f"media_{i:04}.{'mp4' if case['clips'] else 'jpg'}"; path = os.path.join(folder, name)
        if not case["clips"]:
            assert cv2.imwrite(path, np.roll(base, (i * 7, i * 13), (0, 1)), [cv2.IMWRITE_JPEG_QUALITY, 88])
        elif 10 < i <= last:
            shutil.copyfile(os.path.join(folder, f"media_{(i - 1) % 10 + 1:04}.mp4"), path)
        else:
            out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 24, (w, h)); assert out.isOpened()
            for f in range(31): out.write(np.roll(base, (i * 7 + f * 4, i * 53 + f * 6), (0, 1)))
            out.release()
        db.execute("UPDATE picture SET file_path=?, original_file_name=?, format=?, width=?, height=?, size_bytes=? WHERE id=?", (name, name, "MP4" if case["clips"] else "JPEG", w, h, os.path.getsize(path), i))
    if case["name"] == "few": _nets.detector(os.path.join(os.path.dirname(folder), "detector.onnx")); _nets.recogniser(os.path.join(os.path.dirname(folder), "recogniser.onnx"))


class Detector:
    """In place of the two face models: one or two boxes, whose places follow from the frame. It takes almost no time, so the times are those of the rest, unless *work* runs a network."""
    det_thresh, work = .25, None

    def __init__(self): self.sizes = []

    def detect(self, img):
        import numpy as np
        if self.work: self.work([img], 256)
        h, w = img.shape[:2]; self.sizes.append((h, w))
        v = img[::41, ::37].astype(np.int64); s = int((v * np.arange(1, v.size + 1).reshape(v.shape)).sum())
        boxes = []
        for k in range(1 + s % 2):
            side = min(h, w) // 4; x, y = (s // (7 + k)) % (w - side), (s // (101 + k)) % (h - side); boxes.append((x, y, x + side, y + side, .9 - k / 10))
        b = np.array(boxes, dtype=np.float32); x, y, d = b[:, 0], b[:, 1], b[:, 2] - b[:, 0]
        points = ((.3, .4), (.7, .4), (.5, .6), (.35, .8), (.65, .8))
        return b, np.stack([np.stack([x + d * px, y + d * py], axis=1) for px, py in points], axis=1).astype(np.float32)


class Recogniser:
    input_size, work = (112, 112), None

    def get_feat(self, crops):
        import numpy as np
        if self.work: self.work(crops, 112)
        return np.stack([c[::7, ::7].astype(np.float32).ravel()[:512] / 255 for c in crops])


def network(path, cores):
    """The model at *path*, called as the product calls its face models: pictures made to fit, then one run for all of them."""
    import cv2, onnxruntime as ort
    # ONNX Runtime places its own threads, so the limit on the cores alone does not reach it. 0 is its default, as in the product.
    o = ort.SessionOptions(); o.intra_op_num_threads = cores
    session = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])
    return lambda images, side: session.run(None, {"x": cv2.dnn.blobFromImages([cv2.resize(i, (side, side)) for i in images], 1 / 128, (side, side), (127.5,) * 3, swapRB=True)})


def few(ctx, client, again, ids, nets):
    """The first use, when the memory of the models still has to grow, then later ones, then one with somebody looking at the grid."""
    def one():
        with ctx.peak() as p: t, _ = ctx.once(lambda: again(ids))
        return t, p.mib
    for model, work in nets: model.work = work
    first, later, times, stop, now = one(), [one() for _ in range(3)], [], threading.Event(), time.perf_counter
    def ask():
        while not stop.wait(.05): t = now(); r = client.get(ctx.api + page(limit=50)); times.append((now() - t) * 1e3); assert r.status_code == 200, r.text[:300]
    client.get(ctx.api + page(limit=50)); asker = threading.Thread(target=ask, daemon=True)
    with ctx.quiet():
        asker.start(); again(ids); stop.set(); asker.join()
    assert len(times) >= 10, len(times)
    ctx.notes.update(first=first, later=later, requests=len(times), cores=len(os.sched_getaffinity(0)))
    ms, mib = map(sorted, zip(*later)); times.sort()
    return dict(ms_first=first[0], peak_first=first[1], ms_later=ms[1], peak_later=mib[1], ms_request=times[len(times) // 2], ms_request_p95=times[int(.95 * len(times))])


def run(ctx):
    if ctx.case.get("cores"):
        # Every second number: neighbours are often two halves of one core. Set before the libraries start their threads.
        have, n = sorted(os.sched_getaffinity(0)), ctx.case["cores"]; os.sched_setaffinity(0, set((have[::2] if len(have) >= 2 * n else have)[:n]))
    from sqlalchemy import text
    from pixlstash.tasks.face_model_refresh_task import FaceModelRefreshTask
    out, case = {}, ctx.case
    det, rec = Detector(), Recogniser(); app = NS(det_model=det, models={"recognition": rec})
    FaceModelRefreshTask._init_insightface_app = lambda self: setattr(self, "_insightface_app", app)
    with server(ctx) as (srv, client):
        done, ended = threading.Event(), []
        def on_done(task, error):
            if task.type == "FaceModelRefreshTask": ended.append((task.id, task.status.name, error, task.result)); done.set()
        srv.vault._task_runner.add_task_complete_callback(on_done)

        def again(ids):
            """What "Detect faces again" sends, until the task has ended and its faces are saved."""
            done.clear(); ended.clear()
            r = client.post(f"{ctx.api}/pictures/detect", json={"picture_ids": ids, "target": "faces"}); assert r.status_code == 200, r.text[:500]
            assert done.wait(600), "the task did not end"
            (task_id, status, error, result), = ended
            assert (task_id, status, error, result["picture_ids"]) == (r.json()["task_id"], "COMPLETED", None, sorted(ids)), str(ended)[:500]

        # The bench's server builds no inference engine, and without one the request is refused, on develop as well. The task only asks it for the name of the model pack.
        bare = client.post(f"{ctx.api}/pictures/detect", json={"picture_ids": [1001], "target": "faces"}); assert bare.status_code == 503, bare.text[:500]
        srv.vault._engine = NS(close=lambda: None, aggressive_unload=lambda: None)
        again([1001]); again([1002]); det.sizes.clear()  # these also load OpenCV's video part and the alignment code
        ms, mib = [], []
        if case["name"] == "few":
            out = few(ctx, client, again, list(range(1, 1 + case["count"])), [(m, network(os.path.join(ctx.lib, f), case["cores"])) for m, f in ((det, "detector.onnx"), (rec, "recogniser.onnx"))])
        else:
            for first in case["first"]:
                ids = list(range(first, first + case["count"]))
                with ctx.peak() as p: t, _ = ctx.once(lambda: again(ids))
                ms.append(t); mib.append(p.mib)
            out["ms_" + case["name"]], out["peak_" + case["name"]] = sorted(ms)[len(ms) // 2], sorted(mib)[len(mib) // 2]
            ctx.notes.update(ms=[round(x) for x in ms], mib=[round(x, 1) for x in mib])
        frames = case["count"] * len(case["first"]) * (4 if case["clips"] else 1) * (5 if case["name"] == "few" else 1)
        assert len(det.sizes) == frames and set(det.sizes) == {case.get("size", (1920, 1080))[::-1] if case["clips"] else (512, 350)}, (len(det.sizes), set(det.sizes))
        rows = srv.vault.db.run_immediate_read_task(lambda s: [tuple(map(str, r)) for r in s.execute(text(
            "SELECT picture_id, frame_index, face_index, bbox, detail_bbox, hex(features), model_pack, character_id FROM face ORDER BY picture_id, frame_index, face_index")).all()])
        assert len({r[0] for r in rows}) == case["count"] * len(case["first"]) + 2 and all(r[5] != "None" for r in rows)
        return {**out, "_check": {"no engine": [bare.status_code, bare.json()["detail"]], "faces": len(rows), "rows": digest(rows), "frames": digest(det.sizes)}}
