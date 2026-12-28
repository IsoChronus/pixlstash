"""A watch folder that already holds many pictures: when the first is seen, when all are in, and what it costs."""
import json, os, shutil, threading, time
from collections import Counter
from _areaD import digest, events, imported, last_id, open_window, photos, rows, settle, wait_for, watch_folder
from _b import server
CLAIM = "the first pictures of a large watch folder appear while the rest is still imported"
# *files*: small photos waiting in the watch folder. *page*: a second window reads its grid and its sidebar after each
# message, as the web page does. *restart*: the server then looks at the folder again as after a start. *smart*: three smart
# sets follow the library, and the run ends when they hold the new photos. *copies*: every second file is a copy of another.
# *size*: width and height of the photos (default 160 x 120). *keep*: background work that needs no model runs beside the
# import, as in a library in use, and the run ends when it has read every new photo.
FREE = ("QUALITY", "LIKENESS_PARAMETERS", "COLOUR_SHARES")
BUSY = dict(tags=10, embeddings=False, page=True, smart=True)
CASES = {
    "50 files": dict(pictures=4000, tags=10, embeddings=False, files=50, runs=10),
    "1,000 files": dict(pictures=4000, tags=10, embeddings=False, files=1000, restart=True, runs=8),
    "1,000, page open": dict(pictures=4000, tags=10, embeddings=False, files=1000, page=True, runs=8),
    "1,000, copies": dict(pictures=4000, tags=10, embeddings=False, files=1000, copies=True, runs=8),
    "5,000 files": dict(pictures=4000, tags=10, embeddings=False, files=5000, smart=True, runs=6),
    # The same work at three library sizes, with a window open and smart sets that follow.
    "2,000: 1,000 files": dict(BUSY, pictures=2000, files=1000, runs=6),
    "20,000: 1,000 files": dict(BUSY, pictures=20000, files=1000, runs=8),
    "100,000: 1,000 files": dict(BUSY, pictures=100000, files=1000, runs=10),
    # The worst shapes: just enough files for one early save, and photos so large that few are taken between two saves.
    "2,000: 250 files": dict(BUSY, pictures=2000, files=250, runs=10),
    "100,000: 250 files": dict(BUSY, pictures=100000, files=250, runs=10),
    "100,000: 150 large": dict(BUSY, pictures=100000, files=150, size=(4000, 3000), runs=8),
    "2,000, analysis": dict(pictures=2000, tags=10, embeddings=False, files=1000, keep=FREE, runs=8),
    "100,000, analysis": dict(pictures=100000, tags=10, embeddings=False, files=1000, keep=FREE, runs=8),
}
WRITES = True
# (name, saved filter, the same rule as SQL): every new photo joins the first set, none joins the others.
SMART = {100: ("Not rated", "unscored=true", "score IS NULL"), 101: ("Four stars", "min_score=4", "score >= 4"), 102: ("Favourites", "favourite=true", "favourite = 1")}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms", limit=1.10): return dict(role="guard", unit=unit, floor=floor, limit=limit)


METRICS = {
    "first_ms": C(2, 500), "total_ms": G(150, limit=1.05), "small_ms": G(50), "statements": G(1000, "stmts"),
    "events": G(60, "events"), "peak_mib": G(30, "MiB"), "read_mib": G(.5, "MiB"), "restart_read_mib": G(.5, "MiB"),
    "library_read_mib": G(.5, "MiB"), "sets_ms": G(500, limit=1.05), "analysed_ms": G(500, limit=1.05), "smart_statements": G(2000, "stmts"),
}


def seed(db, rng, case):
    watch_folder(db)
    if not case.get("smart"): return
    db.execute("UPDATE picture SET favourite = 1 WHERE id % 100 = 7")
    for i, (name, rule, sql) in SMART.items():
        db.execute("INSERT INTO pictureset(id, name, locked, smart) VALUES(?, ?, 0, ?)", (i, name, json.dumps({"filter": rule, "summary": None, "removed": []})))
        db.execute(f"INSERT INTO picturesetmember(set_id, picture_id, smart_auto) SELECT {i}, id, 1 FROM picture WHERE {sql}")


def prepare(ctx):
    """The photos are written once for each arm. Every run gets its own copy of them with the library."""
    n = ctx.case["files"]; copies = ctx.case.get("copies")
    w, h = ctx.case.get("size", (160, 120))
    for p in photos(os.path.join(ctx.lib, "watched"), n // 2 if copies else n, w, h, tile=512 if w > 1000 else 0):
        if copies: shutil.copy2(p, p.replace(".jpg", "_copy.jpg"))


def ids_of(data):
    """The new pictures of a PICTURE_IMPORTED message: its data is their list, or holds it as "ids"."""
    return data["ids"] if isinstance(data, dict) else data


def run(ctx):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    import pixlstash.tasks.watch_folder_import_task as importer
    from pixlstash.tasks.missing_watch_folder_import_finder import MissingWatchFolderImportFinder as Finder
    from pixlstash.utils.image_processing.image_utils import ImageUtils
    n, out, read, texts, compared = ctx.case["files"], {}, [], Counter(), []
    new, smart = n // 2 if ctx.case.get("copies") else n, ctx.case.get("smart")
    opened, whole = importer.open_within, ImageUtils.calculate_full_hash_from_file_path

    def open_and_note(path, folder):
        """The import reads every file it opens from its first to its last byte."""
        f = opened(path, folder); read.append(os.fstat(f.fileno()).st_size); return f

    def compare_and_note(path):
        """The import reads a library file whole only through this, to compare a watched file with it."""
        compared.append(os.path.getsize(path)); return whole(path)

    def count(conn, cur, stmt, params, context, many): texts[" ".join(stmt.split())[:90]] += 1

    importer.open_within = open_and_note; ImageUtils.calculate_full_hash_from_file_path = staticmethod(compare_and_note)
    keep = ctx.case.get("keep", ())
    with server(ctx, keep) as (srv, owner):
        ctx.notes["settle_ms"] = settle(srv)
        v, before = srv.vault, last_id(ctx)
        done, ended = threading.Event(), []
        refresher, refreshes = srv.smart_set_refresher, []
        refresh = refresher._run

        def refresh_and_note(): t = time.perf_counter(); refresh(); refreshes.append(round((time.perf_counter() - t) * 1e3))

        refresher._run = refresh_and_note

        def calm(): return refresher._timer is None and not refresher._running and not refresher._rerun

        wait_for(calm)

        def finished(task, error):
            """Added last, so it runs after the library's own work for a finished task."""
            if type(task).__name__ == "WatchFolderImportTask": ended.append((time.perf_counter(), task.status.name, error)); done.set()

        v._task_runner.add_task_complete_callback(finished)

        def offered():
            """Every waiting file in one task, as after a start: seen once, then found unchanged."""
            finder = Finder(database=v.db, vault=v); finder.SETTLE_SECONDS = 0
            assert finder.find_task() is None
            task = finder.find_task(); assert task is not None and task._total_candidates == n; return task

        def whole_import(task):
            """(ms until a picture can be seen, ms until the task and its messages are done)."""
            seen, first, came = events(srv), [], threading.Event()

            def told(kind, data=None):
                if getattr(kind, "name", "") == "PICTURE_IMPORTED" and not first: first.append(ids_of(data)[0]); came.set()

            v.add_event_listener(told)
            t = time.perf_counter(); v._task_runner.submit(task)
            assert came.wait(300), "no picture was announced"
            r = owner.get(ctx.api + "/pictures", params={"fields": "grid", "id": first[0]}); shown = (time.perf_counter() - t) * 1e3
            assert r.status_code == 200 and [p["id"] for p in r.json()] == first, r.text[:300]
            assert done.wait(600), "the import did not end"
            if smart:
                wait_for(lambda: rows(ctx, f"SELECT count(*) FROM picturesetmember WHERE set_id = 100 AND picture_id > {before}") == [(new,)], limit=300, poll=.02)
                out["sets_ms"] = (time.perf_counter() - t) * 1e3; wait_for(calm)
            if keep:
                left = f"SELECT count(*) FROM picture p WHERE id > {before} AND (likeness_parameters IS NULL OR colour_shares IS NULL OR NOT EXISTS (SELECT 1 FROM quality q WHERE q.picture_id = p.id))"
                wait_for(lambda: rows(ctx, left) == [(0,)], limit=300, poll=.05); out["analysed_ms"] = (time.perf_counter() - t) * 1e3
            return shown, (ended[0][0] - t) * 1e3, seen

        task = offered(); event.listen(Engine, "before_cursor_execute", count)
        with ctx.peak() as p:
            if ctx.case.get("page"):
                with open_window(srv, owner, ctx.api, listing="/pictures?fields=grid&sort=IMPORTED_AT&descending=true&limit=200") as w: first, total, seen = whole_import(task)
                ctx.notes.update(page_refreshes=w.refreshes, page_reads=w.reads, page_ms=round(w.ms))
            else: first, total, seen = whole_import(task)
        event.remove(Engine, "before_cursor_execute", count)
        assert [e[1:] for e in ended] == [("COMPLETED", None)], ended
        by_sets = [k for _, k, d in seen if isinstance(d, dict) and d.get("source") == "smart_set"]
        told = Counter(k for _, k, _ in seen) - Counter(by_sets)
        out.update({"small_ms": total} if n <= 50 else {"first_ms": first, "total_ms": total})
        out.update(events=sum(told.values()), peak_mib=p.mib, read_mib=sum(read) / 2**20, library_read_mib=sum(compared) / 2**20)
        # The open window sends statements of its own, more of them the more often it is told.
        if not ctx.case.get("page"): out["smart_statements" if smart else "statements"] = sum(texts.values())
        ids = sorted(i for _, k, d in seen if k == "PICTURE_IMPORTED" for i in ids_of(d))
        stored = [i for (i,) in rows(ctx, f"SELECT id FROM picture WHERE id > {before} ORDER BY id")]
        assert ids == stored and len(ids) == new, (len(ids), len(stored), new)
        ctx.notes.update(first_ms=round(first, 1), told=told, top_statements=texts.most_common(12), told_by_sets=len(by_sets), refresh_ms=list(refreshes))
        if ctx.case.get("restart"):
            read.clear(); compared.clear(); done.clear(); ended.clear(); again = offered()
            t = time.perf_counter(); v._task_runner.submit(again); assert done.wait(300) and ended[0][1:] == ("COMPLETED", None), ended
            out["restart_read_mib"], ctx.notes["restart_ms"] = sum(read) / 2**20, round((ended[0][0] - t) * 1e3); ctx.notes["restart_library_mib"] = sum(compared) / 2**20
        root = os.path.join(ctx.lib, "watched")

        def same_name(found):
            """Which of a photo's two names is taken depends on the order in which the folder lists them."""
            return sorted([(r[0].replace("_copy", ""), *r[1:]) for r in found], key=str) if ctx.case.get("copies") else found

        check = {
            "pictures": digest(same_name(imported(ctx, before))), "count": len(imported(ctx, before)), "left_in_folder": digest(sorted(os.listdir(root))),
            "dates": digest(same_name(rows(ctx, f"SELECT original_file_name, created_at, imported_at IS NOT NULL, import_source_folder IS NOT NULL FROM picture WHERE id > {before} ORDER BY original_file_name"))),
            "checked": rows(ctx, "SELECT last_checked IS NOT NULL FROM import_folder"),
            **({"smart_sets": digest(rows(ctx, "SELECT m.set_id, p.original_file_name, m.smart_auto FROM picturesetmember m JOIN picture p ON p.id = m.picture_id WHERE m.set_id >= 100 ORDER BY 1, 2"))} if smart else {}),
            # A folder that fits in one batch is announced as before: once for each of the two messages.
            **({"messages": dict(told)} if n <= 200 else {}),
        }
    return {**out, "_check": check}
