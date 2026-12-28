"""Restoring some pictures from a snapshot checks only those pictures against the list of permanently deleted ones."""
import _areaD as D
CLAIM = "For each selected picture the app read every picture in the snapshot and the whole deleted list. Now it reads just the selected pictures (20 selected of 1,000: 20,000 -> 20 paths hashed; preview 123 -> 66 statements)"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, chosen=20, ledger=100),
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=6, chosen=40, ledger=5000),     # 6 runs: develop needs over a minute for one restore
    # Worst shape: nothing was ever deleted. develop then skipped the check; the PR asks once per picture.
    "nothing_deleted": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, chosen=100, ledger=0),
}
METRICS = {
    "restore": dict(role="claim", unit="ms", need=2, floor=500), "statements": dict(role="guard", unit="n", floor=20),
    "preview": dict(role="claim", unit="ms", need=1.2, floor=20), "preview_statements": dict(role="claim", unit="n", need=1.5, floor=20),
    "set_restore": dict(role="guard", unit="ms", floor=200), "set_preview": dict(role="guard", unit="ms", floor=50),
    "one_preview": dict(role="guard", unit="ms", floor=20), "all_preview": dict(role="guard", unit="ms", floor=200),
    "save_longest": dict(role="guard", unit="ms", floor=50),
}


def seed(db, rng, case):
    # A background task fills this in for 256 pictures per server start; done after the snapshot, that makes them look changed.
    db.execute("UPDATE picture SET orientation=1")


def chosen(case): return list(range(1, case["chosen"] + 1))


def prepare(ctx):
    import random, sqlite3
    case = ctx.case
    with ctx.server() as (srv, c):
        D.settle(srv); files = D.picture_files(ctx, srv); D.touch(files)
        r = c.post(ctx.api + "/snapshots", json={"label": "before"}); assert r.status_code == 201, r.text
        root = srv.vault.image_root
    db = sqlite3.connect(ctx.vault_file()); db.execute("PRAGMA foreign_keys=ON"); rnd = random.Random(7); ids = chosen(case)
    db.execute(f"UPDATE picture SET description='changed', score=5, metadata_hash=NULL WHERE id <= {ids[-1]}")
    db.execute("UPDATE picture SET score=1, metadata_hash=NULL WHERE id IN (SELECT picture_id FROM picturesetmember WHERE set_id=1)")
    import hashlib, os
    sha = lambda p: hashlib.sha256(p.encode()).hexdigest()
    if case["ledger"]:
        gone = db.execute("SELECT id, file_path, pixel_sha FROM picture WHERE id IN (3, 4, 5)").fetchall()
        put = "INSERT INTO deleted_file_log(path_sha, pixel_sha, deleted_at, file_removed) VALUES(?,?,'2026-01-01 08:00:00.000000',?)"
        db.executemany(put, [(sha(f"gone_{i}.jpg"), rnd.randbytes(32).hex(), 1) for i in range(case["ledger"])])
        # 3: deleted for good, by its path; 4: by its content; 5: removed from the library only, its file was kept.
        db.execute(put, (sha(gone[0][1]), None, 1)); db.execute(put, (sha("elsewhere.jpg"), gone[1][2], 1)); db.execute(put, (sha(gone[2][1]), gone[2][2], 0))
        db.execute("DELETE FROM picture WHERE id IN (3, 4, 5)")
    db.commit(); db.close()


def run(ctx):
    items = [{"type": "picture", "id": i} for i in chosen(ctx.case)]; the_set = [{"type": "picture_set", "id": 1}]
    with ctx.server() as (srv, c):
        ctx.notes["settle_ms"] = D.settle(srv)
        sid = c.get(ctx.api + "/snapshots").json()[0]["id"]; base = f"{ctx.api}/snapshots/{sid}/restore"
        def post(url, body):
            r = c.post(base + url, json=body); assert r.status_code == 200, r.text[:500]; return r.json()
        def get(url):
            r = c.get(base + url); assert r.status_code == 200, r.text[:500]; return r.json()
        get("/picture/1/preview")
        preview = ctx.time(lambda: post("/preview/batch", {"resources": items}), n=3, warm=1); one = ctx.time(lambda: get("/picture/2/preview"), n=3, warm=0)
        with ctx.sql() as q: seen = post("/preview/batch", {"resources": items})
        whole, everything = ctx.once(lambda: get("/preview")); set_preview, sets = ctx.once(lambda: post("/preview/batch", {"resources": the_set}))
        with D.saves(srv) as w, ctx.sql() as s: ms, report = ctx.once(lambda: post("/batch", {"resources": items, "confirm_restore_dependencies": True}))
        state = D.digest(D.rows(ctx, "SELECT id, file_path, description, score, deleted FROM picture ORDER BY id"))
        set_ms, set_report = ctx.once(lambda: post("/batch", {"resources": the_set, "confirm_restore_dependencies": True}))
        ctx.notes["report"] = report; ctx.notes["resources"] = [seen["resources"][:12], sets["resources"][:3], everything["resources"][:12]]
        ctx.notes["fields"] = [D.field_counts(x["resources"]) for x in (seen, sets, everything)]      # which columns each preview calls changed, and for how many
        for x in (seen, sets, everything): x["snapshot"].pop("created_at")      # each arm made its own snapshot, at its own time
        return {"restore": ms, "statements": s.n, "preview": preview, "preview_statements": q.n, "set_restore": set_ms, "set_preview": set_preview, "one_preview": one, "all_preview": whole, "save_longest": w.longest,
                "_check": [{k: {part: D.digest(v) if part == "resources" else v for part, v in x.items()} for k, x in (("pictures", seen), ("set", sets), ("all", everything))}, report, state, set_report, D.digest(D.rows(ctx, "SELECT id, file_path, description, score, deleted FROM picture ORDER BY id"))]}
