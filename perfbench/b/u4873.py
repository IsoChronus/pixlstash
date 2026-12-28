"""An auto-stack run over every group of equal files, without a page limit."""
from _b import digest, extras, server
CLAIM = "2,000 groups: 64.0 s -> 52.9 s; 1,000 groups: 26.2 s -> 24.0 s (single runs)"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, groups=100, runs=6),
    "thousand": dict(pictures=20_000, tags=10, embeddings=False, groups=1000, runs=5),
    "claimed": dict(pictures=100_000, tags=5, embeddings=False, groups=2000, runs=4),
}
WRITES = True
METRICS = {"run_all": dict(role="claim", unit="ms", need=1.1, floor=1000), "writer_longest": dict(role="guard", unit="ms", floor=1000), "dry_run": dict(role="guard", unit="ms", floor=100), "page_25": dict(role="guard", unit="ms", floor=100)}


def seed(db, rng, case):
    n, g = case["pictures"], case["groups"]
    extras(db, rng, n, stack_every=400)
    # Pairs of equal files: picture p and its neighbour, spread over the library, none in a stack or in the Scrapheap.
    ok = [p for p in range(1, n) if p % 50 not in (0, 49) and p % 400 not in range(4, 10)]
    step = len(ok) // (g + 30)
    db.executemany("UPDATE picture SET (pixel_sha, size_bytes)=(SELECT pixel_sha, size_bytes FROM picture WHERE id=?) WHERE id=?", [(p, p + 1) for p in ok[::max(2, step)][:g + 25]])


def prepare(ctx):
    from pixlstash.services import dedup_tier_service as tiers
    from pixlstash.tasks.dedup_scan_task import DedupScanTask
    with server(ctx) as (srv, c):
        row = srv.vault.db.run_task(tiers.request_scan_in_session, tiers.TierPolicy(), tiers.DedupScope())
        DedupScanTask(srv.vault.db, row["scan_id"])._run_task()


def run(ctx):
    from sqlalchemy import text
    with server(ctx) as (srv, c):
        def go(**body):
            r = c.post(ctx.api + "/dedup/auto-stack", json=body); assert r.status_code == 200, r.text[:500]; return r.json()
        dry = go(dry_run=True); out = {"dry_run": ctx.time(lambda: go(dry_run=True), n=3)}
        out["page_25"], page = ctx.once(lambda: go(dry_run=False, limit=25))
        with ctx.writer_probe(srv) as w: out["run_all"], rest = ctx.once(lambda: go(dry_run=False))
        out["writer_longest"] = w.longest; ctx.notes["groups"] = [dry["groups"], page["groups"], rest["groups"]]
        stacks = srv.vault.db.run_immediate_read_task(lambda s: [tuple(x) for x in s.execute(text("SELECT group_concat(id || ':' || stack_position) FROM (SELECT * FROM picture WHERE stack_id IS NOT NULL ORDER BY stack_id, id) GROUP BY stack_id")).all()])
        return {**out, "_check": {"stacks": digest(sorted(stacks)), "groups": ctx.notes["groups"]}}
