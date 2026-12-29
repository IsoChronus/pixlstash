"""Emptying the Scrapheap: the deletion records are read and written in groups."""
import hashlib, os, time
from collections import Counter
from _areaD import events, live_lib, ref_dir, rows, touch
from _b import digest, extras, put, server
CLAIM = "emptying a Scrapheap of 20,000 pictures answers sooner and holds up other saves for less time"
# *every*: one picture in so many is in the Scrapheap when it is emptied. The pictures of the "unplugged" cases are in a
# reference folder whose drive is away, so every record is corrected to "file kept" after the answer.
CASES = {
    "small": dict(pictures=4000, tags=10, embeddings=False, every=2, runs=24),
    "20,000": dict(pictures=20_000, tags=10, embeddings=False, every=2, runs=10),
    "large": dict(pictures=100_000, tags=10, embeddings=False, every=5, runs=10),
    "unplugged": dict(pictures=4000, tags=10, embeddings=False, every=2, away=True, runs=16),
    "unplugged, 20,000": dict(pictures=100_000, tags=10, embeddings=False, every=5, away=True, runs=10),
    # Only the memory of the whole request that deletes one picture or 200. 200 is exactly one group, so the most that a group holds.
    "memory, 2,000": dict(pictures=2000, tags=10, embeddings=False, every=2, memory=True, runs=16),
    "memory, 20,000": dict(pictures=20_000, tags=10, embeddings=False, every=2, memory=True, runs=10),
    "memory, 100,000": dict(pictures=100_000, tags=10, embeddings=False, every=5, memory=True, runs=10),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "empty": C(1.3, 100), "writer_wait": C(1.5, 100), "statements": C(5, 1000, "stmts"),
    "one": G(20), "batch200": G(20), "peak_mib": G(50, "MiB"), "files_done": G(100),
    "heap_one_kib": G(50, "KiB"), "heap_200_kib": G(50, "KiB"), "peak_one_kib": G(1000, "KiB"), "peak_200_kib": G(1000, "KiB"),
}
ONES, BATCHES, SIZE = 6, 3, 200


def chosen(case):
    """The pictures that are deleted forever by hand first: six single ones, then three times 200."""
    return [i for i in range(1, case["pictures"] + 1) if i % case["every"] == 1][:ONES + BATCHES * SIZE]


def seed(db, rng, case):
    """One heap picture in forty already has a "file kept" record, as after a removal that kept the file."""
    n, by_hand = case["pictures"], chosen(case)
    extras(db, rng, n)
    # A date to come, so that the retention task has nothing to do.
    db.execute("UPDATE picture SET deleted=(id % :e = 0), deleted_at=CASE WHEN id % :e = 0 THEN '2099-01-01 08:00:00.000000' END", {"e": case["every"]})
    db.executemany("UPDATE picture SET deleted=1, deleted_at='2099-01-01 08:00:00.000000' WHERE id=?", [(i,) for i in by_hand])
    if case.get("away"):
        db.execute("INSERT INTO reference_folder(id, folder, label, allow_delete_file, sync_descriptions, sync_tags, status, pending_reimport) VALUES(1, ?, 'Drive', 1, 0, 0, 'active', 0)", (ref_dir(db),))
        db.execute("UPDATE picture SET reference_folder_id=1, file_path=? || '/' || file_path", (ref_dir(db),))
    heap = db.execute("SELECT id, file_path FROM picture WHERE deleted ORDER BY id").fetchall()
    if not case.get("away"): touch([os.path.join(live_lib(db), "images", p) for _, p in heap])
    put(db, "deleted_file_log", ("path_sha", "pixel_sha", "deleted_at", "file_removed"),
        [(hashlib.sha256(p.encode()).hexdigest(), "old", "2024-01-01 08:00:00.000000", 0) for i, p in heap[::40]])


class Answered:
    """The app itself, and the moment its answer has left: the files go after that, while a TestClient still waits."""

    def __init__(self, app): self.app, self.at = app, None

    async def __call__(self, scope, receive, send):
        async def stamped(m):
            await send(m)
            if m["type"] == "http.response.body" and m.get("body"): self.at = time.perf_counter()
        await self.app(scope, receive, stamped)


def run(ctx):
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    out, answers, texts = {}, {}, Counter()

    def count(conn, cur, stmt, params, context, many): texts[" ".join(stmt.split())[:90]] += 1

    with server(ctx) as (srv, owner):
        seen, app = events(srv), Answered(srv.api)
        c = TestClient(app, cookies=owner.cookies)

        def forever(ids):
            """Preview and delete, with the bodies the app sends: ms until the answer, ms until the files are gone, the answer."""
            r = c.post(ctx.api + "/pictures/scrapheap/delete-preview", json={"ids": ids}); assert r.status_code == 200, r.text
            body = {"include_protected": False, "confirm_token": r.json()["confirm_token"], **({"picture_ids": ids} if ids else {})}
            t = time.perf_counter()
            r = c.request("DELETE", ctx.api + "/pictures/scrapheap", json=body); end = time.perf_counter()
            assert r.status_code == 200, r.text
            a = r.json(); a["snapshots_with_deleted"] = len(a["snapshots_with_deleted"])
            return (app.at - t) * 1e3, (end - t) * 1e3, a

        by_hand = chosen(ctx.case)
        if ctx.case.get("memory"):
            # The first request of each kind only warms the process up. Then three single pictures and 200 for the Python heap, two and 200 for the process.
            def held(measure, *groups):
                got = []
                for ids in groups:
                    with measure() as p: answers.setdefault("held", []).append(forever(ids)[2])
                    time.sleep(.2); got.append(p.mib * 1024)
                return sorted(got)[len(got) // 2]
            sets = [by_hand[ONES + k * SIZE:ONES + (k + 1) * SIZE] for k in range(BATCHES)]
            forever(by_hand[:1]); forever(sets[0])
            out = {"heap_one_kib": held(ctx.pyheap, *([i] for i in by_hand[1:4])), "heap_200_kib": held(ctx.pyheap, sets[1]),
                   "peak_one_kib": held(ctx.peak, *([i] for i in by_hand[4:6])), "peak_200_kib": held(ctx.peak, sets[2])}
            assert [a["deleted_count"] for a in answers["held"]] == [1] * 3 + [SIZE, 1, 1, SIZE], answers
            return {**out, "_check": {"answers": answers, "records": digest(rows(ctx, "SELECT id, path_sha, pixel_sha, file_removed FROM deleted_file_log ORDER BY id"))}}
        took = [forever([i]) for i in by_hand[:ONES]]
        out["one"] = sorted(x[0] for x in took[1:])[(ONES - 1) // 2]; answers["one"] = [x[2] for x in took]
        took += (sets := [forever(by_hand[ONES + k * SIZE:ONES + (k + 1) * SIZE]) for k in range(BATCHES)])
        out["batch200"] = sorted(x[0] for x in sets)[BATCHES // 2]; answers["batch200"] = [x[2] for x in sets]
        assert [a["deleted_count"] for _, _, a in took] == [1] * ONES + [SIZE] * BATCHES, answers
        event.listen(Engine, "before_cursor_execute", count)
        with ctx.peak() as p, ctx.writer_probe(srv) as w: out["empty"], out["files_done"], answers["empty"] = forever(None)
        event.remove(Engine, "before_cursor_execute", count)
        assert answers["empty"]["deleted_count"] == ctx.case["pictures"] // ctx.case["every"], answers["empty"]
        out["writer_wait"], out["peak_mib"], out["statements"] = w.longest, p.mib, sum(texts.values())
        ctx.notes.update(times=[[round(y, 1) for y in x[:2]] for x in took], waits_over_100=w.over100, top_statements=texts.most_common(12), events=Counter(k for _, k, _ in seen))
        root = os.path.join(ctx.lib, "images")
        check = {
            "answers": answers, "events": digest([(k, d) for _, k, d in seen if k == "CHANGED_PICTURES"]), "files": digest(sorted(f for f in os.listdir(root) if f.endswith(".jpg"))),
            "records": digest(rows(ctx, "SELECT id, path_sha, pixel_sha, file_removed, library_id, deleted_at > '2025' FROM deleted_file_log ORDER BY id")),
            "record_counts": rows(ctx, "SELECT file_removed, count(*) FROM deleted_file_log GROUP BY 1 ORDER BY 1"),
            "pictures": digest(rows(ctx, "SELECT id, deleted, stack_id, stack_position FROM picture ORDER BY id")), "tags": rows(ctx, "SELECT count(*) FROM tag"),
        }
    return {**out, "_check": check}
