"""Reviews: a tag scan saves its suggestions beside the ones from earlier scans."""
CLAIM = "a scan reads only the old suggestions of the pictures it found, not the tag's whole history (no figures given)"
WRITES = True
CASES = {
    "short": dict(pictures=2000, tags=5, embeddings=False, faces=0, history=200, found=500, runs=6),
    "long": dict(pictures=30_000, tags=5, embeddings=False, faces=0, history=5000, found=500, runs=10),
    "huge": dict(pictures=30_000, tags=5, embeddings=False, faces=0, history=20_000, found=500, runs=6),
}
METRICS = {
    "scan": dict(role="claim", unit="ms", need=1.2, floor=20),
    "peak_mib": dict(role="claim", unit="MiB", need=1.2, floor=5),
    "rescan": dict(role="guard", unit="ms", floor=20),
}


def seed(db, rng, case):
    """The first pictures were judged in earlier scans; the last ones nobody has looked at."""
    n, h, day = case["pictures"], case["history"], "2024-06-01 08:00:00.000000"
    note = '[' + ','.join('{"picture_id": %d, "has": true}' % (i + 1) for i in range(12)) + ']'
    db.executemany("INSERT INTO tag_prediction(picture_id, tag, confidence, model_version, status, predicted_at, label_state) VALUES(?,?,?,?,?,?,?)",
                   ((p, "scanned tag", .3 + .4 * float(x), "tagger-v1", "PENDING", day, "NEG" if p <= h else "UNKNOWN") for p, x in enumerate(rng.random(n), 1)))
    db.executemany("INSERT INTO tag_suggestion(picture_id, tag, direction, source, model_version, score, reason, status, created_at, reviewed_at, neighbors) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   ((p, "scanned tag", "add", "model", "tagger-v1", .9, "The tagger is unsure: 52% confident, and it applies this tag from 50%.", "DISMISSED", day, day, note) for p in range(1, h + 1)))


def run(ctx):
    with ctx.server() as (srv, c):
        from pixlstash.services.tag_scan_service import scan_boundary
        go = lambda: scan_boundary(srv.vault, "scanned tag", limit=ctx.case["found"])
        from pixlstash.services import tag_scan_service
        tag_scan_service.effective_threshold(srv.vault, "scanned tag")
        with ctx.peak() as p: ms, first = ctx.once(go)
        again = ctx.time(go, n=3, warm=0)
        return {"scan": ms, "peak_mib": p.mib, "rescan": again, "_check": first}
