"""Detect faces again: frames are detected 64 at a time while the pictures load, and are not all kept until the last one is loaded."""
import os, shutil, threading
from types import SimpleNamespace as NS
from _b import digest, server
CLAIM = "detecting faces again on 100 clips or 1,000 pictures needs a third of the memory or less, and takes no longer"
WRITES = True
KW = dict(pictures=1100, tags=2, embeddings=False)
# *first*, *count*: the picture ids of one request. The ids from 1001 on are only for the request that warms up.
CASES = {
    "ten": dict(**KW, name="ten", first=[1, 11, 21, 31, 41, 51, 61], count=10, clips=False, runs=8),
    "stills": dict(**KW, name="stills", first=[1], count=1000, clips=False, runs=8),
    "clips": dict(**KW, name="clips", first=[1], count=100, clips=True, runs=8),
}


def C(need, floor, unit="MiB"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "peak_clips": C(3, 1000), "peak_stills": C(3, 300),
    "ms_clips": G(1000), "ms_stills": G(1000), "ms_ten": G(100), "peak_ten": G(30, "MiB"),
}


def seed(db, rng, case):
    """Pictures of about 1 megapixel, or 1080p clips of 31 frames, of which the product looks at four. No two pictures are the same; ten clips are, ten times."""
    import cv2, numpy as np
    folder = os.path.join(next(r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main").split("/lib/")[0], "lib/images")
    os.makedirs(folder, exist_ok=True)
    w, h = (1920, 1080) if case["clips"] else (832, 1216)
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


class Detector:
    """In place of the two face models: one or two boxes, whose places follow from the frame. It takes almost no time, so the times are those of the rest."""
    det_thresh = .25

    def __init__(self): self.sizes = []

    def detect(self, img):
        import numpy as np
        h, w = img.shape[:2]; self.sizes.append((h, w))
        v = img[::41, ::37].astype(np.int64); s = int((v * np.arange(1, v.size + 1).reshape(v.shape)).sum())
        boxes = []
        for k in range(1 + s % 2):
            side = min(h, w) // 4; x, y = (s // (7 + k)) % (w - side), (s // (101 + k)) % (h - side); boxes.append((x, y, x + side, y + side, .9 - k / 10))
        b = np.array(boxes, dtype=np.float32); x, y, d = b[:, 0], b[:, 1], b[:, 2] - b[:, 0]
        points = ((.3, .4), (.7, .4), (.5, .6), (.35, .8), (.65, .8))
        return b, np.stack([np.stack([x + d * px, y + d * py], axis=1) for px, py in points], axis=1).astype(np.float32)


class Recogniser:
    input_size = (112, 112)

    def get_feat(self, crops):
        import numpy as np
        return np.stack([c[::7, ::7].astype(np.float32).ravel()[:512] / 255 for c in crops])


def run(ctx):
    from sqlalchemy import text
    from pixlstash.tasks.face_model_refresh_task import FaceModelRefreshTask
    out, case = {}, ctx.case
    det = Detector(); app = NS(det_model=det, models={"recognition": Recogniser()})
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
        for first in case["first"]:
            ids = list(range(first, first + case["count"]))
            with ctx.peak() as p: t, _ = ctx.once(lambda: again(ids))
            ms.append(t); mib.append(p.mib)
        out["ms_" + case["name"]], out["peak_" + case["name"]] = sorted(ms)[len(ms) // 2], sorted(mib)[len(mib) // 2]
        frames = case["count"] * len(case["first"]) * (4 if case["clips"] else 1)
        assert len(det.sizes) == frames and set(det.sizes) == {(1080, 1920) if case["clips"] else (512, 350)}, (len(det.sizes), set(det.sizes))
        ctx.notes.update(ms=[round(x) for x in ms], mib=[round(x, 1) for x in mib])
        rows = srv.vault.db.run_immediate_read_task(lambda s: [tuple(map(str, r)) for r in s.execute(text(
            "SELECT picture_id, frame_index, face_index, bbox, detail_bbox, hex(features), model_pack, character_id FROM face ORDER BY picture_id, frame_index, face_index")).all()])
        assert len({r[0] for r in rows}) == case["count"] * len(case["first"]) + 2 and all(r[5] != "None" for r in rows)
        return {**out, "_check": {"no engine": [bare.status_code, bare.json()["detail"]], "faces": len(rows), "rows": digest(rows), "frames": digest(det.sizes)}}
