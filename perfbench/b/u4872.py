"""A near-duplicate scan rebuilds the changed groups after each batch, and all groups once at the end."""
from _b import digest, extras, server
CLAIM = "a scan for similar pictures no longer rebuilds every group after each batch (no time given)"
CASES = {
    "small": dict(pictures=2000, tags=5, embeddings=False, runs=6),
    "large": dict(pictures=100_000, tags=5, embeddings=False, runs=8),
    # one long series of 2,000 pictures that look alike, over every size and ten import folders: each batch changes the one big group
    "one_series": dict(pictures=20_000, tags=5, embeddings=False, runs=8, series=2000),
}
WRITES = True
METRICS = {"scan": dict(role="claim", unit="ms", need=1.2, floor=500), "writer_longest": dict(role="guard", unit="ms", floor=100), "scan_peak": dict(role="guard", unit="mib", floor=50)}


def seed(db, rng, case):
    n, many = case["pictures"], case.get("series", 0)
    extras(db, rng, n, stack_every=400)
    flip = lambda h, a, b: f"{int(h, 16) ^ (1 << a) ^ (1 << b):016x}"
    if many:
        first = "0f1e2d3c4b5a6978"
        db.executemany("UPDATE picture SET perceptual_hash=?, import_source_folder=? WHERE id=?", [(flip(first, p % 64, p * 7 % 64), f"/home/me/in/{p // 41 % 10}", 100 + p) for p in range(many)])
        return
    # Groups of three: one picture in fifty. A size is shared by every fortieth picture. Forty import folders of 300 pictures.
    hashes = dict(db.execute("SELECT id, perceptual_hash FROM picture WHERE id % 151 = 0"))
    db.executemany("UPDATE picture SET perceptual_hash=? WHERE id=?", [(flip(h, (p + k) % 64, (p * 5 + k) % 64), p + 40 * k) for p, h in hashes.items() for k in (1, 2) if p + 40 * k <= n])
    db.executemany("UPDATE picture SET import_source_folder=? WHERE id BETWEEN ? AND ?", [(f"/home/me/in/{k}", s, s + 299) for k, s in enumerate(range(1, n - 300, max(300, n // 40)))])


def run(ctx):
    from sqlalchemy import text
    from pixlstash.services import dedup_tier_service as tiers
    from pixlstash.tasks.dedup_scan_task import DedupScanTask
    with server(ctx) as (srv, c):
        db = srv.vault.db
        row = db.run_task(tiers.request_scan_in_session, tiers.TierPolicy(near_enabled=True), tiers.DedupScope())
        with ctx.writer_probe(srv) as w, ctx.peak() as p: ms, _ = ctx.once(DedupScanTask(db, row["scan_id"])._run_task)
        def left(s):
            g = s.execute(text("SELECT signature, tier, round(confidence, 6), member_count, cover_picture_id FROM dedupgroup WHERE resolved=0 ORDER BY 1")).all()
            return [tuple(x) for x in g], tuple(s.execute(text("SELECT status, groups_found, scanned_buckets, total_buckets, scanned_pictures FROM dedupscan")).one())
        groups, scan = db.run_immediate_read_task(left)
        ctx.notes.update(groups=len(groups), scan=scan, biggest=max((g[3] for g in groups), default=0))
        return {"scan": ms, "writer_longest": w.longest, "scan_peak": p.mib, "_check": {"groups": digest(groups), "scan": scan}}
