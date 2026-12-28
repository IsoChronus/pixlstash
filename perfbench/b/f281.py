"""Statistics panel: the tag pairs that occur together most often."""
CLAIM = "276,000 pictures: the tag pairs took 32 s, now 3 s"
CASES = {
    "small": dict(pictures=2000, tags=20, embeddings=False, faces=0, flat=0, runs=6),
    "large": dict(pictures=100_000, tags=20, embeddings=False, faces=0, flat=0, runs=10),
    # Tags spread evenly: more than 63 tags can rank, so the change counts first and then does the old work too.
    "flat": dict(pictures=30_000, tags=20, embeddings=False, faces=0, flat=300, runs=6),
}
C, G = dict(role="claim", unit="ms", need=2, floor=100), dict(role="guard", unit="ms", floor=20)
METRICS = {"pairs": C, "pairs_with_penalised": C, "pairs_both_penalised": G, "pairs_one_set": G, "whole_panel": G, "peak_mib": dict(role="guard", unit="MiB", floor=100)}


# The names in DEFAULT_SMART_SCORE_PENALIZED_TAGS (pixlstash/db_models/tag.py).
PENALISED = ("incorrect reflection", "bad anatomy", "malformed hand", "malformed teeth", "malformed eyes", "missing nipples", "malformed nipples", "waxy skin",
             "flux chin", "malformed foot", "blocky", "noise", "watermark")


def seed(db, rng, case):
    """Give the product's own penalised tags to some of the pictures, by renaming common tags."""
    if case["flat"]:
        import numpy as np
        db.execute("DELETE FROM tag")
        n = case["pictures"]; pick = np.argsort(rng.random((n, case["flat"]), dtype=np.float32), axis=1)[:, :case["tags"]]
        db.executemany("INSERT INTO tag(picture_id, tag) VALUES(?,?)", ((p + 1, f"even {j}") for p in range(n) for j in pick[p]))
    common = [r[0] for r in db.execute("SELECT tag FROM tag GROUP BY tag ORDER BY count(*) DESC, tag LIMIT 80")][8::4]
    for old, new in zip(common, PENALISED): db.execute("UPDATE tag SET tag=? WHERE tag=?", (new, old))


def run(ctx):
    out, answers = {}, {}
    with ctx.server() as (srv, c):
        from pixlstash.utils.service.picture_stats import clear_stats_cache
        def get(q):
            clear_stats_cache()
            r = c.get(ctx.api + "/pictures/stats?" + q); assert r.status_code == 200, r.text; return r.json()
        ctx.notes["keys"] = sorted(get("include=cooc"))
        for name, q in (("pairs", "include=cooc"), ("pairs_with_penalised", "include=cooc&only_penalised=one"), ("pairs_both_penalised", "include=cooc&only_penalised=both"),
                        ("pairs_one_set", "include=cooc&set_id=1"), ("whole_panel", "")):
            answers[name] = get(q)
            out[name] = ctx.time(lambda: get(q), n=3, warm=0)
        with ctx.peak() as p: get("include=cooc")
        out["peak_mib"] = p.mib
    # Pairs with the same count have no fixed order, so compare the counts.
    def counts(v): return [x["count"] for x in v] if isinstance(v, list) and v and isinstance(v[0], dict) and "count" in v[0] else v if not isinstance(v, (list, dict)) else len(v)
    out["_check"] = {k: {a: counts(b) for a, b in v.items()} for k, v in answers.items()}
    return out
