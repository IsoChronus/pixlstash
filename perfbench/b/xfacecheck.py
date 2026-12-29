"""While every face is of the face model in use, the check for older faces and the progress answer do not read the whole face table."""
import time
from types import SimpleNamespace as NS
from _b import digest, server
CLAIM = "the check for older faces reads an index and not the face table, in the background work and in each progress request"
# Every picture has one face with an embedding of the model in use: the state in which both read everything for nothing.
CASES = {
    "small": dict(pictures=2000, tags=10, faces=1, runs=6),
    "middle": dict(pictures=20_000, tags=10, faces=1, runs=8),
    "large": dict(pictures=100_000, tags=10, faces=1, runs=10),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    # One pass of the finder that finds nothing.
    "pass_ms": C(10, 5), "pass_read": C(10, 1, "MiB"),
    # One GET /workers/progress with no work waiting. It makes many other counts too. If progress_ms falls by less than 20 ms on
    # "large", the change is not worth a migration.
    "progress_ms": C(1.3, 20), "progress_read": C(2, 1, "MiB"),
    # What the index costs: storing the faces of 640 pictures, 32 at a time, and its place in the library file.
    "save_ms": G(20), "file_mib": G(5, "MiB"),
    # The same 640 pictures, each with the square crop the scan finds, and how long the writer is held for one batch of 32 (median).
    "save_crop_ms": G(20), "hold_crop_ms": G(1),
}
PACK, OLD, KIND = "buffalo_l", "an-older-pack", "FaceModelRefreshTask"


def read_mib():
    """MiB this process has read from files, the page cache of the system included."""
    return next(int(l.split()[1]) for l in open("/proc/self/io") if l.startswith("rchar")) / 2**20


def run(ctx):
    from pixlstash.db_models import Face
    from pixlstash.tasks.face_extraction_task import FaceExtractionTask
    from pixlstash.tasks.missing_face_model_refresh_finder import MissingFaceModelRefreshFinder
    out = {}
    with server(ctx) as (srv, client):
        db = srv.vault.db; srv.vault._insightface_model_pack = PACK
        finder = MissingFaceModelRefreshFinder(db, lambda: NS(insightface_model_pack=PACK))

        def raw(sql): return db.run_immediate_read_task(lambda s: [tuple(r) for r in s.connection().exec_driver_sql(sql)])
        def write(sql, rows=()): db.run_task(lambda s: (s.connection().exec_driver_sql(sql, rows), s.commit())[1])
        def nothing(): assert finder.find_task() is None

        def progress():
            r = client.get(ctx.api + "/workers/progress"); assert r.status_code == 200, r.text[:300]; return r.json()["workers"]

        def count(name, fn):
            """What one call reads, with its SQLite steps in the notes."""
            before = read_mib(); fn(); out[name + "_read"] = read_mib() - before
            with ctx.sql() as q: fn()
            ctx.notes[name] = dict(ksteps=q.steps, statements=q.n)

        out["file_mib"] = raw("SELECT (page_count - freelist_count) * page_size / 1048576.0 FROM pragma_page_count, pragma_freelist_count, pragma_page_size")[0][0]
        assert progress()[KIND]["remaining"] == 0
        out["pass_ms"] = ctx.time(nothing, n=9, warm=2); count("pass", nothing)
        out["progress_ms"] = ctx.time(progress, n=9, warm=2); count("progress", progress)

        # 200 pictures spread over the library get an older face, and every fourth of them a second one: each counts once.
        n = ctx.case["pictures"]; old = list(range(7, n + 1, n // 200))[:200]
        write("UPDATE face SET model_pack=? WHERE picture_id=?", [(OLD, i) for i in old])
        write("INSERT INTO face(picture_id, frame_index, face_index, bbox, features, model_pack) VALUES(?, 0, 1, '[9, 9, 90, 90]', ?, ?)", [(i, b"\x02" * 2048, OLD) for i in old[::4]])
        waiting, batches = progress()[KIND]["remaining"], []
        while (t := finder.find_task()) is not None:
            batches.append(t.params["picture_ids"])
            write("UPDATE face SET model_pack=? WHERE picture_id=?", [(PACK, i) for i in batches[-1]]); finder.on_task_complete(t, None)
        assert waiting == len(old) and sorted(i for b in batches for i in b) == old, (waiting, len(batches))
        assert progress()[KIND]["remaining"] == 0

        # Store faces again for 640 pictures that have none, as the face scan does: 20 batches, one commit each.
        ids = list(range(1, n + 1, n // 640))[:640]
        write("DELETE FROM face WHERE picture_id=?", [(i,) for i in ids])
        faces = [Face(picture_id=i, frame_index=0, face_index=0, bbox=[i % 200, 120, 400 + i % 200, 520], features=bytes([i % 251]) * 2048, model_pack=PACK) for i in ids]
        scan = NS(_db=db)

        def save():
            for k in range(0, len(faces), 32): FaceExtractionTask._flush_to_db(scan, faces[k:k + 32], []).result()
        out["save_ms"], _ = ctx.once(save)
        table = raw("SELECT picture_id, frame_index, face_index, bbox, length(features), model_pack FROM face ORDER BY picture_id, face_index")
        assert {row[0] for row in table} >= set(ids)

        def again():
            """The same pictures without a face or a crop, and new Face objects for them."""
            write("DELETE FROM face WHERE picture_id=?", [(i,) for i in ids])
            write("UPDATE picture SET square_crop_x=NULL, square_crop_y=NULL, square_crop_side=NULL, metadata_hash=NULL WHERE id=?", [(i,) for i in ids])
            return ([Face(picture_id=i, frame_index=0, face_index=0, bbox=[i % 200, 120, 400 + i % 200, 520], features=bytes([i % 251]) * 2048, model_pack=PACK) for i in ids],
                    [(i, dict(width=400, height=300, x=i % 100, y=0, side=300)) for i in ids])
        whole, held = [], []
        for _ in range(3):
            faces, crops = again(); t0 = time.perf_counter()
            for k in range(0, len(faces), 32):
                t = time.perf_counter(); FaceExtractionTask._flush_to_db(scan, faces[k:k + 32], crops[k:k + 32]).result(); held.append((time.perf_counter() - t) * 1e3)
            whole.append((time.perf_counter() - t0) * 1e3)
        out["save_crop_ms"], out["hold_crop_ms"] = sorted(whole)[1], sorted(held)[len(held) // 2]
        ctx.notes["save_crop"] = [round(w, 1) for w in whole]
        crop_rows = raw("SELECT id, thumbnail_width, thumbnail_height, square_crop_x, square_crop_y, square_crop_side, metadata_hash FROM picture WHERE square_crop_side IS NOT NULL ORDER BY id")
        assert {row[0] for row in crop_rows} >= set(ids)

        # What the first start after the update adds: the time to build the index. Only the changed arm has it.
        index = raw("SELECT sql FROM sqlite_master WHERE name='ix_face_model_pack'")
        if index:
            def rebuild(s):
                """Both on one connection: SQLite answers "already exists" on another one that has not seen the drop."""
                c = s.connection(); c.exec_driver_sql("DROP INDEX ix_face_model_pack")
                t = time.perf_counter(); c.exec_driver_sql(index[0][0]); s.commit(); return (time.perf_counter() - t) * 1e3
            ctx.notes["build_index_ms"] = round(db.run_task(rebuild), 1)
        ctx.notes["batches"] = [len(b) for b in batches]
        return {**out, "_check": {"batches": digest(batches), "waiting": waiting, "faces": digest(table), "crops": digest(crop_rows)}}
