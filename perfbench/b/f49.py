"""Dragging the size slider of a mole in the skin detail panel: how soon the ring and the preview show the last value.

The newest picture is a photo with the test suite's drawn face, its person has one set with two moles. In the browser: the picture, Edit, Skin, the layer's
editor. Two drags: "quick" (40 steps, 25 ms each) and "slow" (12 steps, 250 ms each, so that each also asks for a preview). *_ring_ms / *_preview_ms =
from the last value of the slider to the last answer with the rings' places / to the last preview on the picture. rings / previews = answers that arrived in full, bytes = what they weighed.
Guard: one single step of the slider with the arrow key. The face finder is replaced (see _e1_skin.py); the drawing is the product's.
"""
import os

import _web

CLAIM = "A newer slider value cancels the ring and preview requests that it replaces, so the last answer comes sooner"
FRONTEND = True
WRITES = True
S = dict(pictures=300, faces=0, tags=6, sets=2, embeddings=False)
CASES = {"6 MP, this machine": dict(size=[3000, 2000], latency=0, mbit=0, runs=6, **S), "6 MP, home network": dict(size=[3000, 2000], latency=10, mbit=100, runs=6, **S),
         "24 MP, this machine": dict(size=[6000, 4000], latency=0, mbit=0, runs=6, **S), "24 MP, home network": dict(size=[6000, 4000], latency=10, mbit=100, runs=6, **S)}
METRICS = {"quick_ring_ms": dict(role="claim", unit="ms", need=1.2, floor=50), "quick_preview_ms": dict(role="claim", unit="ms", need=1.1, floor=50), "slow_ring_ms": dict(role="claim", unit="ms", need=1.2, floor=50),
           "slow_preview_ms": dict(role="claim", unit="ms", need=1.2, floor=50), "rings": dict(role="claim", unit="", need=1.5, floor=5), "previews": dict(role="claim", unit="", need=1.5, floor=2),
           "bytes": dict(role="claim", unit="B", need=1.5, floor=1e5), "server_ms": dict(role="claim", unit="ms", need=1.1, floor=100), "one_ring_ms": dict(unit="ms", floor=50), "one_preview_ms": dict(unit="ms", floor=50)}


def seed(db, rng, case):
    _web.seed(db, case, stacks_every=0); n, (w, h) = case["pictures"], case["size"]
    db.execute("UPDATE picture SET width=?, height=?, thumbnail_width=512, thumbnail_height=341 WHERE id=?", (w, h, n))
    db.execute("INSERT INTO character (id, name) VALUES (1, 'Alder')")
    db.execute("INSERT INTO face (picture_id, frame_index, face_index, character_id, bbox) VALUES (?, 0, 0, 1, '[60.0, 40.0, 360.0, 380.0]')", (n,))


def prepare(ctx):
    import sqlite3
    from PIL import Image
    from pixlstash.skin_detail import geometry as G
    from tests.utils import synthetic_face_landmarks, synthetic_face_picture
    _web.prepare(ctx, own=True); n = ctx.case["pictures"]; lm = synthetic_face_landmarks()
    face = synthetic_face_picture(G.fit_face(lm.lm68, lm.lm106, None)); photo = _web.photo(*ctx.case["size"], n); photo.paste(Image.fromarray(face[..., ::-1].copy()), (0, 0))
    db = sqlite3.connect(ctx.vault_file()); path = os.path.join(os.path.dirname(ctx.vault_file()), db.execute("SELECT file_path FROM picture WHERE id=?", (n,)).fetchone()[0]); db.close()
    os.makedirs(os.path.dirname(path), exist_ok=True); photo.save(path, quality=95)


def run(ctx): return _web.web(ctx, "f49.mjs", ("--patch=_e1_skin",))
