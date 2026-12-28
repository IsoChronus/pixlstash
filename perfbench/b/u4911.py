"""Suggested faces for a person: the faces of nobody are read 2,000 at a time."""
from _b import Reads, digest, extras, put, server
CLAIM = "suggested faces read 2,000 faces at a time instead of all at once (about 200 MB plus the parsed vectors at 100,000 faces)"
CASES = {
    "small": dict(pictures=2000, tags=5, embeddings=False, runs=6),
    "large": dict(pictures=100_000, tags=5, embeddings=False, runs=10),
    # no face records its model pack (rows from an old version): the new check for the pack has to walk every one of them first
    "old_rows": dict(pictures=100_000, tags=5, embeddings=False, runs=10, old=True),
}
G = dict(role="guard", unit="ms", floor=50)
METRICS = {"suggest_peak": dict(role="claim", unit="mib", need=2, floor=50), "suggest": G, "suggest_one_seed": G, "clusters": G, "writer_longest": dict(role="guard", unit="ms", floor=50)}


def seed(db, rng, case):
    import numpy as np
    n = case["pictures"]
    extras(db, rng, n, faces=False)
    unit = lambda x: (x / np.linalg.norm(x, axis=-1, keepdims=True)).astype(np.float32)
    base = unit(rng.standard_normal(512)); pack = None if case.get("old") else "buffalo_l"
    for st in range(1, n + 1, 1000):
        ids = np.arange(st, min(st + 1000, n + 1)); v = unit(rng.standard_normal((len(ids), 512)))
        mine = (ids <= 200) | (ids % 100 == 1)  # person 1 has the first 200 pictures; one picture in a hundred looks alike and is nobody's
        v[mine] = unit(base * .75 + v[mine] * .66)
        put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
            [(int(p), 0, 0, 1 if p <= 200 else None, "[100, 120, 400, 520]", v[k].tobytes(), pack) for k, p in enumerate(ids)])


def run(ctx):
    with server(ctx) as (srv, c):
        r = Reads(ctx, c); few = lambda v: {k: v[k] for k in ("clusters", "seeded")} | {"seeded": sorted((m["picture_id"], round(m["centrality"], 5), m["probable"], m.get("face_id")) for m in (v.get("seeded") or {"members": []})["members"])}
        path = "/face-clusters?character_id=1&" + "&".join(f"seed={i}" for i in range(1, 21) if i % 50)
        r.get("/face-clusters?character_id=1")
        with ctx.peak() as p: r.get(path)  # the peak comes from the first big read: memory that an earlier one left free would hide a later one
        r.out["suggest_peak"] = p.mib
        v = r.add("suggest", path, n=3, keep=few); ctx.notes["suggested"] = sum(m["probable"] for m in v["seeded"]["members"])
        r.add("suggest_one_seed", "/face-clusters?character_id=1&seed=3", n=3, keep=few); r.add("clusters", "/face-clusters?character_id=1", n=3, keep=lambda v: v["clusters"])
        with ctx.writer_probe(srv) as w: r.get(path)
        r.out["writer_longest"] = w.longest
        return r.done()
