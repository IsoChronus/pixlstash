"""Shared by the browser benches of area E2 (see _web.py for how they work)."""
import os

import _b, _web


def files(ctx, kinds=3):
    """A real file for every picture: hard links to a few photos of its shape. Not for benches with WRITES (a copy is no link)."""
    import sqlite3
    db = sqlite3.connect(ctx.vault_file()); rows = db.execute("SELECT id, file_path, width, height FROM picture").fetchall(); db.close()
    images, src = os.path.dirname(ctx.vault_file()), f"{_web.WORK}/E2-photos"; os.makedirs(src, exist_ok=True)
    for i, p, w, h in rows:
        a, b = f"{src}/{w}x{h}-{i % kinds}.jpg", os.path.join(images, p)
        if not os.path.exists(a): _web.photo(w, h, i % kinds).save(a + ".part", "JPEG", quality=88); os.rename(a + ".part", a)
        if not os.path.exists(b): os.link(a, b)


def seed(db, rng, case, stacks_every=18, people=0, big_set=0, wf=True):
    """_web.seed, workflows and models that repeat as in a real library, *people* persons with every fourth picture, and set 1 with *big_set* pictures."""
    if wf:
        db.execute("UPDATE picture SET workflow_topology_hash='wf' || (id % 40), workflow_structural_hash='wf' || (id % 40) || 's' || (id % 7), comfyui_models='[\"model-' || (id % 8) || '.safetensors\"]', comfyui_loras='[\"lora-' || (id % 5) || '.safetensors\"]' WHERE workflow_topology_hash IS NOT NULL")
    n = case["pictures"]
    if people:
        import numpy as np
        who = [p for p in range(1, n + 1) if p % 4 == 1]; r = np.random.default_rng(5); mean = r.normal(size=(people, 512)); ff = (mean[[(p // 4) % people for p in who]] + r.normal(size=(len(who), 512))).astype(np.float32); ff /= np.linalg.norm(ff, axis=1, keepdims=True)
        _b.put(db, "character", ("id", "name"), [(i, f"Person {i}") for i in range(1, people + 1)])
        _b.put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
               [(p, 0, 0, 1 + (p // 4) % people, "[100, 120, 400, 520]", f.tobytes(), "buffalo_l") for p, f in zip(who, ff)])
    if big_set:
        db.execute("DELETE FROM picturesetmember WHERE set_id=1"); db.executemany("INSERT INTO picturesetmember(set_id, picture_id) VALUES(1, ?)", [(p,) for p in range(1, big_set + 1)])
    _web.seed(db, case, stacks_every)


def query(size):
    """The direction of the search text's embedding."""
    import numpy as np
    v = np.random.default_rng(7).normal(size=size); return (v / np.linalg.norm(v)).astype(np.float32)


def found(db, every, n):
    """One picture in *every* matches a text search, each with its own score of 0.5 to 0.9; the others have no embedding."""
    import numpy as np
    q, r, rows = query(384), np.random.default_rng(8), []
    for p in range(1, n + 1, every):
        x = r.normal(size=384); x -= (x @ q) * q; x /= np.linalg.norm(x); s = .5 + .4 * ((p * 7919) % 1009) / 1009
        rows.append(((s * q + (1 - s * s) ** .5 * x).astype(np.float32).tobytes(), p))
    db.executemany("UPDATE picture SET text_embedding=? WHERE id=?", rows)
