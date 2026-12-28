"""Tags to review for one set, project or person."""
from _a import h, ok, person, stack, without
CLAIM = "a set of 10,000 pictures: about 16 s -> about 1.4 s (600,000 stored pairs of similar pictures)"
CASES = {
    "small": dict(pictures=2000, tags=10, preds=15, pairs=6, embeddings=False, faces=0, scope=1000, hub=0, runs=6),
    # Six runs: the base takes a minute per run, and the claimed gain is ten times larger than any noise.
    "large": dict(pictures=100_000, tags=10, preds=15, pairs=6, embeddings=False, faces=0, scope=10_000, hub=0, runs=6),
    # The worst shape: a small set of the first pictures of a long series. Each has 400 stored pairs with a
    # later picture outside the set. The old query never read those pairs; the new one reads them all.
    "hub": dict(pictures=30_000, tags=10, preds=15, pairs=6, embeddings=False, faces=0, scope=500, hub=400, runs=10),
}
C, G = dict(role="claim", unit="ms", need=5, floor=200), dict(role="guard", unit="ms", floor=50)
METRICS = {"set": C, "person": C, "project_5000": dict(C, need=2.5), "small_set": G, "hub_set": G, "nobody_named": G, "whole_library": G, "peak_mib": dict(role="guard", unit="MiB", floor=50)}


def seed(db, rng, case):
    """Set 1 and person 1 hold *scope* pictures; the similar pictures of a set are mostly in the same set."""
    n, s = case["pictures"], case["scope"]
    db.execute("DELETE FROM picturesetmember WHERE set_id IN (1, 2)")
    first = 1 if case["hub"] else n // 2 + 1
    block = range(first, first + s)
    db.executemany("INSERT INTO picturesetmember(set_id, picture_id) VALUES(1,?)", ((p,) for p in block))
    db.executemany("INSERT INTO picturesetmember(set_id, picture_id) VALUES(2,?)", ((p,) for p in range(n - 199, n + 1)))
    person(db, 1, block); person(db, 2, range(1, 200))
    db.execute("INSERT INTO face(picture_id, frame_index, face_index, bbox) SELECT id, 0, 0, '[1, 1, 9, 9]' FROM picture WHERE id % 7 = 0")
    stack(db, first + s // 2, s // 30)
    if case["hub"]:
        rows = ((a, int(b), .95 + .05 * float(x), "clip") for a in block for b, x in zip(s + 1 + rng.choice(n - s, case["hub"], replace=False), rng.random(case["hub"])))
    else:
        rows = ((a, a + d, .95 + .05 * float(x), "clip") for a in block for d, x in zip((1, 2, 5), rng.random(3)) if a + d <= n)
    db.executemany("INSERT OR IGNORE INTO picturelikeness(picture_id_a, picture_id_b, likeness, metric) VALUES(?,?,?,?)", rows)
    db.execute("UPDATE picture SET deleted=1 WHERE id % 50 = 0")


def run(ctx):
    out, answers = {}, {}
    big = ctx.case["pictures"] == 100_000
    with ctx.server() as (srv, c):
        # computed_at is the time of the request, so it is left out of the answer.
        def get(q): return without(ok(c.get(ctx.api + "/tag_health?" + q)), "computed_at")
        def take(name, q, n=3):
            get("set_id=2")  # opens the connection, so that the first figure holds no start-up
            ms, a = ctx.once(lambda: get(q)); answers[name] = a; out[name] = ms if n == 1 else ctx.time(lambda: get(q), n=n, warm=0)
            assert name == "nobody_named" or a["rows"]
        n = 1 if big else 3
        take("hub_set" if ctx.case["hub"] else "set", "set_id=1", n)
        if not ctx.case["hub"]:
            take("person", "character_id=1", n)
            if big: take("project_5000", "project_id=1", 1)
        take("small_set", "set_id=2"); take("nobody_named", "character_id=UNASSIGNED&set_id=2")
        from pixlstash.services.tag_health_service import compute_tag_health_rows
        ms, rows = ctx.once(lambda: srv.vault.db.run_immediate_read_task(compute_tag_health_rows))
        out["whole_library"], answers["whole_library"] = ms, without([dict(r) for r in rows], "computed_at")
        with ctx.peak() as p: get("set_id=2" if big else "set_id=1")
        if not big: out["peak_mib"] = p.mib
    ctx.notes["mismatches"] = {k: sum(r["mismatch"] for r in (v["rows"] if isinstance(v, dict) else v)) for k, v in answers.items()}
    out["_check"] = {k: h(v) for k, v in answers.items()}
    return out
