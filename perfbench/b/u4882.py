"""Start of the likeness check: the data of every picture is held once instead of three times."""
from _b import digest, extras, server
CLAIM = "start of the likeness check at 100,000 pictures: 665 -> 248 MB (without the rows read from the database)"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=10),
}
# "start": all of it, with the rows, as the user's machine feels it. "decode": the step the PR's figures are about.
METRICS = {"start_peak": dict(role="claim", unit="mib", need=1.2, floor=50), "decode_peak": dict(role="claim", unit="mib", need=1.35, floor=50), "start": dict(role="guard", unit="ms", floor=100), "kept": dict(role="guard", unit="mib", floor=30)}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], faces=False)


def run(ctx):
    import gc
    from pixlstash.utils.likeness.likeness_utils import LikenessUtils
    with server(ctx) as (srv, c):
        go = lambda: srv.vault.db.run_immediate_read_task(LikenessUtils.build_bulk_arrays)
        with ctx.peak() as p: v = go()
        check = {"ids": digest(v.ids.tolist()), "n": len(v.ids), "sums": [round(float(x), 3) for x in v.emb_norm[:5].sum(1)], "hash": digest([round(float(x), 5) + 0.0 for x in v.emb_norm[::997].ravel()[::7]])}
        del v; gc.collect()
        ms = ctx.time(go, n=3, warm=0)
        rows = srv.vault.db.run_immediate_read_task(LikenessUtils.fetch_bulk_candidate_data)
        with ctx.peak() as q: v = LikenessUtils._decode_bulk_rows(rows)
        def held(a):  # the array a view belongs to: what stays in memory for the whole check
            while getattr(a, "base", None) is not None and hasattr(a.base, "nbytes"): a = a.base
            return a.nbytes / 2**20
        return {"start_peak": p.mib, "decode_peak": q.mib, "start": ms, "kept": held(v.emb_norm), "_check": check}
