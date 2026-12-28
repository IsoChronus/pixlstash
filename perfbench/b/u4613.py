"""Import: each saved batch is announced at once, not only the whole import at its end."""
import _areaD as D
CLAIM = "A large import showed none of its pictures until the whole import had finished. That could take minutes. Each saved batch now appears in the grid at once"
WRITES = True
SIZE = dict(tags=5, faces=0, embeddings=False)
CASES = {
    "small": dict(pictures=2000, **SIZE, files=150, runs=6),
    "large": dict(pictures=100_000, **SIZE, files=500, runs=10),
    # Worst shape: the window is sorted by likeness to a person, so it reads the whole order again for every batch.
    "likeness": dict(pictures=100_000, tags=5, faces=1, files=300, person=1, runs=6),
}
METRICS = {
    "first_seen": dict(role="claim", unit="ms", need=2, floor=1000),
    "total": dict(role="guard", unit="ms", floor=1000), "total_alone": dict(role="guard", unit="ms", floor=1000),
    "window_ms": dict(role="guard", unit="ms", floor=1000), "window_reads": dict(role="guard", unit="reads", floor=30),
    "messages": dict(role="guard", unit="msgs", floor=20),
}
LIKENESS = "/pictures?fields=grid&sort=CHARACTER_LIKENESS&descending=true&reference_character_id=1&offset=0&limit=200"


def seed(db, rng, case):
    if case.get("person"):
        db.execute("INSERT INTO character(id, name) VALUES(1, 'Person 1')")
        db.execute("UPDATE face SET character_id = 1 WHERE picture_id <= 50")


def prepare(ctx): D.photos(ctx.lib + "/src", 2 * ctx.case["files"] + 10, 1600, 1200)


def run(ctx):
    import glob
    src = sorted(glob.glob(ctx.lib + "/src/*.jpg")); n = ctx.case["files"]
    listing = LIKENESS if ctx.case.get("person") else None
    with ctx.server() as (srv, c):
        D.drop_in(srv, c, src[2 * n:]); at = D.last_id(ctx)
        if listing: assert len(c.get(ctx.api + listing).json()) == 200
        with D.open_window(srv, c, ctx.api, listing) as w: r = D.drop_in(srv, c, src[:n], set_id=1)
        seen = [(t, k, d) for t, k, d in r.events if k == "PICTURE_IMPORTED" or (k == "CHANGED_PICTURES" and isinstance(d, dict) and d.get("change_kind") == "added")]
        alone = D.drop_in(srv, c, src[n:2 * n])
        ids = {i for _, _, d in seen for i in (d.get("picture_ids") if isinstance(d, dict) else d) or []}
        return {"first_seen": (seen[0][0] - r.start) * 1e3, "total": r.seconds * 1e3, "total_alone": alone.seconds * 1e3, "window_ms": w.ms,
                "window_reads": w.reads, "messages": sum(t < r.start + r.seconds + .5 for t, _, _ in r.events),
                "_check": {"rows": D.digest(D.imported(ctx, at)), "announced": len(ids), "in_set": D.rows(ctx, f"SELECT count(*) FROM picturesetmember WHERE set_id=1 AND picture_id > {at}")}}
