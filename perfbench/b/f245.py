"""Changing many pictures at once: the background writers' batches and two bulk edits of a person."""
from _c import MS, WAIT, after, bulk, counted, now, rows, settled, stacks

CLAIM = "The pictures of one batch are saved together instead of one by one (a batch of five: one hash update instead of five), so ratings and edits wait less. Background jobs, adding to a set, moving to the Scrapheap."
WRITES = True
N = dict(role="claim", unit="saves", need=4, floor=3)
METRICS = {
    "embeddings_128": MS, "text_scores_64": MS, "text_scores_64_saves": N,
    # The PR's text names the orientation writer too; for turned photos it runs a query for each picture.
    "turned_photos_128": MS, "turned_photos_64_saves": N,
    "set_add": MS, "set_add_wait": WAIT, "scrapheap": MS, "scrapheap_wait": WAIT, "scrapheap_saves": N,
    "embedding_1": dict(role="guard", unit="ms", floor=2), "set_add_mib": dict(role="guard", unit="MiB", floor=20), "scrapheap_mib": dict(role="guard", unit="MiB", floor=20),
}
CASES = {
    "small": dict(pictures=2000, pick=50, runs=6),
    "large": dict(pictures=100000, pick=1000, view=5000, runs=8),  # a selection of 1,000, and a whole view of 5,000 for the set
}


def seed(db, rng, c):
    settled(db)
    stacks(db, 1201, 10)


def run(ctx):
    import numpy as np
    from sqlalchemy import text
    from pixlstash.tasks.image_embedding_task import ImageEmbeddingTask as E
    from pixlstash.tasks.orientation_task import OrientationTask as O
    from pixlstash.tasks.text_score_task import TextScoreTask as T
    from pixlstash.database import _compute_picture_metadata_hashes
    n = ctx.case["pick"]; view = ctx.case.get("view", n); top = ctx.case["pictures"]
    vec = np.ones(512, dtype=np.float32).tobytes(); out = {}
    def writer(srv, fn, rows):
        """ms that one batch keeps the library's only writer."""
        got = []
        def job(s): t = now(); r = fn(s, rows); got.append((now() - t) * 1e3); return r
        srv.vault.db.run_task(job); return got[0]
    def median(xs): return sorted(xs)[len(xs) // 2]
    with ctx.server() as (srv, c):
        # Here and not in seed(): the orientation check would take them before it is switched off.
        srv.vault.db.run_task(lambda s: (s.execute(text("UPDATE picture SET orientation=NULL WHERE id BETWEEN 1000 AND 1191")), s.commit()) and None)
        emb = lambda first, k: writer(srv, E._save_results, [(p, vec, 5.5, "00ff00ff00ff00ff") for p in range(first, first + k)])
        score = lambda first, k: [(p, .25) for p in range(first, first + k)]
        emb(900, 8)
        out["embeddings_128"] = median([emb(1 + 128 * i, 128) for i in range(3)])
        out["embedding_1"] = median([emb(500 + i, 1) for i in range(9)])
        out["text_scores_64"] = median([writer(srv, T._persist_text_scores, score(1 + 64 * i, 64)) for i in range(5)])
        with ctx.sql() as q: writer(srv, T._persist_text_scores, score(601, 64))
        out["text_scores_64_saves"] = hashes(q)
        out["turned_photos_128"] = writer(srv, O._persist_orientations, [(p, 6) for p in range(1000, 1128)])
        with ctx.sql() as q: writer(srv, O._persist_orientations, [(p, 6) for p in range(1128, 1192)])
        out["turned_photos_64_saves"] = hashes(q)
        ids = list(range(1201, 1201 + n)); far = list(range(top - view + 1, top + 1))
        out["set_add"], out["set_add_wait"], out["set_add_mib"], a = bulk(ctx, srv, c, "POST", "/picture_sets/1/members", {"picture_ids": far})
        out["scrapheap"], out["scrapheap_wait"], out["scrapheap_mib"], b = bulk(ctx, srv, c, "DELETE", "/pictures", {"picture_ids": ids})
        _, out["scrapheap_saves"], d = counted(ctx, c, "DELETE", "/pictures", {"picture_ids": list(range(701, 701 + 50))})
        for r in (b, d): r.pop("batch_id", None)
        # The hash of a deleted picture covers the time of the click, so it differs in every run: is it the right one for its row?
        gone = [*ids, *range(701, 751)]
        fresh = srv.vault.db.run_immediate_read_task(lambda s: _compute_picture_metadata_hashes(s, gone))
        kept = {p: h for p, h, dead in rows(ctx, "SELECT id, metadata_hash, deleted FROM picture") if dead}
        out["_check"] = [a, b, d, after(ctx), len(gone), all(kept[p] == fresh[p] for p in gone)]
    return out


def hashes(q): return sum(t.lstrip().startswith("UPDATE picture SET metadata_hash") for t in q.texts)
