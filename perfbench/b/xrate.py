"""Rating pictures: the two lists the smart score learns from come out of an index of their own.

A rating reads both lists before and after its write, and the scorer reads them for every batch of 64 pictures. The index
has to be kept, so every write that touches a rated picture is timed too, through the request or task the app uses.
"""
import os, time
from types import SimpleNamespace
from _areaD import live_lib, rows, touch
from _b import digest, extras, server
from xperson import png
CLAIM = "a rating and a batch of smart scores take less time, and no write to a rated picture takes longer"
# *rated*: "some" = the fixture's three in ten. With "none" the index stays empty and nothing can be won back; with "all"
# it holds every picture, so each write has the most to keep.
CASES = {
    "small": dict(pictures=2000, tags=10, rated="some", runs=40),
    "middle": dict(pictures=20_000, tags=10, rated="some", runs=24),
    "large": dict(pictures=100_000, tags=5, rated="some", runs=12),
    "small, nothing rated": dict(pictures=2000, tags=10, rated="none", runs=40),
    "small, all rated": dict(pictures=2000, tags=10, rated="all", runs=40),
    "middle, all rated": dict(pictures=20_000, tags=10, rated="all", runs=24),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "rate_ms": C(1.05, 1), "rate_cpu_ms": C(1.05, 1), "rate_lists_ms": C(1.05, 1), "rate100_ms": C(1.02, 2), "score64_ms": C(1.02, 2),
    "patch_ms": G(1), "undo100_ms": G(5), "wait_ms": G(10), "wait_mid_ms": G(1),
    "trash1_ms": G(1), "trash200_ms": G(5), "restore200_ms": G(5), "purge200_ms": G(10), "import20_ms": G(10),
    "embed_rated_ms": G(2), "embed_unrated_ms": G(2), "peak_mib": G(1, "MiB"), "file_mib": G(1, "MiB"),
}
TRASH, PURGES, SIZE = 11, 7, 200


def groups(n):
    """Pictures for each act, none in two of them. One in fifty is in the Scrapheap already, so it is left out."""
    free = [i for i in range(1, n + 1) if i % 50]
    # Spread over the whole library: neighbours would share the pages of every index.
    step = max(1, len(free) // 1900); free = free[::step] if step > 1 else free
    cut = lambda a, k: free[a:a + k]
    return dict(rate=cut(0, 100), score=cut(100, 64), rated=cut(164, 64), unrated=cut(228, 64), trash=cut(292, SIZE), purge=cut(492, PURGES * SIZE))


def seed(db, rng, case):
    n, g = case["pictures"], groups(case["pictures"])
    assert len(g["purge"]) == PURGES * SIZE, len(g["purge"])
    extras(db, rng, n)
    if case["rated"] == "none": db.execute("UPDATE picture SET score=NULL")
    if case["rated"] == "all": db.execute("UPDATE picture SET score=1 + id % 5")
    if case["rated"] != "none":
        db.executemany("UPDATE picture SET score=2 WHERE id=?", [(i,) for i in g["rate"]])
        db.executemany("UPDATE picture SET score=1 + id % 5 WHERE id=?", [(i,) for i in g["rated"]])
        # What a person throws away: half of it rated, unless everything is.
        if case["rated"] == "some": db.executemany("UPDATE picture SET score=CASE WHEN id % 2 THEN 1 + id % 5 END WHERE id=?", [(i,) for i in g["trash"] + g["purge"]])
    if case["rated"] != "all": db.executemany("UPDATE picture SET score=NULL WHERE id=?", [(i,) for i in g["unrated"]])
    gone = set(g["purge"])
    touch([os.path.join(live_lib(db), "images", p) for i, p in db.execute("SELECT id, file_path FROM picture") if i in gone])


def run(ctx):
    from pixlstash.database import DBPriority
    from pixlstash.tasks.image_embedding_task import ImageEmbeddingTask
    from pixlstash.tasks.smart_score_task import SmartScoreTask
    out, answers, g, api = {}, {}, groups(ctx.case["pictures"]), ctx.api
    mid = lambda v: sorted(v)[len(v) // 2]

    def ok(r): assert r.status_code < 300, (r.status_code, r.text[:400]); return r.json()

    with server(ctx) as (srv, c):
        def rate(ids, stars):
            a = ok(c.post(api + "/pictures/apply-scores", json={"scores": {str(i): stars for i in ids}, "only_unscored": False}))
            assert a["updated_count"] == len(ids), a
            return a

        def score():
            r = SmartScoreTask(vault=srv.vault, pictures=[SimpleNamespace(id=i) for i in g["score"]])._run_task()
            answers["scored"] = r["changed_count"]

        turn = {}
        def alternate(key, a, b):
            """Two values in turns, so that every request changes the picture."""
            turn[key] = not turn.get(key); return a if turn[key] else b

        # Between two and three stars: neither list changes, so no smart score is thrown away.
        score(); out["score64_ms"] = ctx.time(score, 41, 3)
        one = g["rate"][0]
        def rate_one(): rate([one], alternate("one", 3, 2))
        out["rate_ms"] = ctx.time(rate_one, 101, 5)
        q = time.process_time()
        for _ in range(100): rate_one()
        out["rate_cpu_ms"] = (time.process_time() - q) * 10
        out["patch_ms"] = ctx.time(lambda: ok(c.patch(f"{api}/pictures/{g['rate'][1]}", json={"score": alternate("patch", 3, 2)})), 61, 3)
        out["rate100_ms"] = ctx.time(lambda: rate(g["rate"], alternate("many", 3, 2)), 31, 2)
        undo = []
        for _ in range(12):
            rate(g["rate"], alternate("many", 3, 2))
            undo.append(ctx.once(lambda: ok(c.post(api + "/operations/undo")))[0]); alternate("many", 0, 0)  # the undo put the stars back
        ctx.notes["undo"] = [round(x, 2) for x in undo]; out["undo100_ms"] = mid(undo[1:])
        with ctx.writer_probe(srv) as w:
            for _ in range(60): rate_one()
        out["wait_ms"], out["wait_mid_ms"] = w.longest, mid(w.waits)
        with ctx.peak() as p:
            for _ in range(30): rate_one(); score()
        out["peak_mib"] = p.mib

        # The task's own save, with the embedding that is there: the row and the indexes are written all the same.
        have = {i: (bytes(e), a, h) for i, e, a, h in rows(ctx, "SELECT id, image_embedding, aesthetic_score, perceptual_hash FROM picture WHERE id IN (%s)" % ",".join(map(str, g["rated"] + g["unrated"])))}
        flip = lambda e, k: bytes([(e[0] + k) % 256]) + e[1:]  # the last bit of the first number: SQLAlchemy leaves an unchanged row alone
        for name in ("rated", "unrated"):
            k = [0]
            def save():
                k[0] += 1
                got = srv.vault.db.run_task(ImageEmbeddingTask._save_results, [(i, flip(have[i][0], k[0] % 2), have[i][1], have[i][2]) for i in g[name]], priority=DBPriority.LOW)
                assert len(got) == 64, got
            out[f"embed_{name}_ms"] = ctx.time(save, 31, 2)

        def trash(ids): ok(c.request("DELETE", api + "/pictures", json={"picture_ids": ids}))
        def restore(ids): assert ok(c.post(api + "/pictures/scrapheap/restore", json={"picture_ids": ids}))["restored_count"] == len(ids)
        took = {"trash1": [], "trash200": [], "restore200": []}
        for _ in range(TRASH * 3):
            took["trash1"].append(ctx.once(lambda: trash(g["trash"][:1]))[0]); restore(g["trash"][:1])
        for _ in range(TRASH):
            took["trash200"].append(ctx.once(lambda: trash(g["trash"]))[0]); took["restore200"].append(ctx.once(lambda: restore(g["trash"]))[0])
        for k, v in took.items(): out[k + "_ms"] = mid(v[1:])

        def purge(ids):
            trash(ids)
            token = ok(c.post(api + "/pictures/scrapheap/delete-preview", json={"ids": ids}))["confirm_token"]
            ms, a = ctx.once(lambda: ok(c.request("DELETE", api + "/pictures/scrapheap", json={"include_protected": False, "confirm_token": token, "picture_ids": ids})))
            assert a["deleted_count"] == len(ids), a
            return ms
        took["purge200"] = [purge(g["purge"][k * SIZE:(k + 1) * SIZE]) for k in range(PURGES)]; out["purge200_ms"] = mid(took["purge200"][1:])

        def bring(k):
            files = [("file", (f"up{k}-{j}.png", png(1 + k * 20 + j), "image/png")) for j in range(20)]
            def go():
                task = ok(c.post(api + "/pictures/import", files=files))["task_id"]
                while (st := ok(c.get(api + "/pictures/import/status", params={"task_id": task})))["status"] == "in_progress": time.sleep(.002)
                assert st["status"] == "completed", st
            return ctx.once(go)[0]
        took["import20"] = [bring(k) for k in range(7)]; out["import20_ms"] = mid(took["import20"][1:])

        # Last, because the first one throws away every smart score: a rating that changes a list.
        if ctx.case["rated"] != "none": answers["before"] = rows(ctx, "SELECT count(*) FROM picture WHERE smart_score IS NOT NULL")
        out["rate_lists_ms"] = ctx.time(lambda: rate([one], alternate("lists", 5, 2)), 61, 3)
        answers["after"] = rows(ctx, "SELECT count(*) FROM picture WHERE smart_score IS NOT NULL")
        score()
        ctx.notes["took"] = {k: [round(x, 2) for x in v] for k, v in took.items()}
        answers["smart"] = rows(ctx, "SELECT id, round(smart_score, 5) FROM picture WHERE id IN (%s) ORDER BY id" % ",".join(map(str, g["score"])))
        assert len(answers["smart"]) == 64 and all(s is not None for _, s in answers["smart"]), answers["smart"][:4]
        check = {**answers, "smart": digest(answers["smart"]), "rows": digest(rows(ctx, "SELECT id, score, deleted, aesthetic_score, perceptual_hash FROM picture ORDER BY id")), "count": rows(ctx, "SELECT count(*) FROM picture")}
    out["file_mib"] = rows(ctx, "SELECT page_count * page_size FROM pragma_page_count(), pragma_page_size()")[0][0] / 2**20
    return {**out, "_check": check}
