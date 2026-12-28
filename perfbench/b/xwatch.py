"""A watch folder that already holds many pictures: when the first is seen, when all are in, and what it costs."""
import os, threading, time
from collections import Counter
from _areaD import digest, events, imported, last_id, open_window, photos, rows, settle, watch_folder
from _b import server
CLAIM = "the first pictures of a large watch folder appear while the rest is still imported"
# *files*: small photos waiting in the watch folder. *page*: a second window reads its grid and its sidebar after each
# message, as the web page does. *restart*: the server then looks at the folder again as after a start.
CASES = {
    "50 files": dict(pictures=4000, tags=10, embeddings=False, files=50, runs=10),
    "1,000 files": dict(pictures=4000, tags=10, embeddings=False, files=1000, restart=True, runs=8),
    "1,000, page open": dict(pictures=4000, tags=10, embeddings=False, files=1000, page=True, runs=8),
    "5,000 files": dict(pictures=4000, tags=10, embeddings=False, files=5000, runs=6),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms", limit=1.10): return dict(role="guard", unit=unit, floor=floor, limit=limit)


METRICS = {
    "first_ms": C(2, 500), "total_ms": G(150, limit=1.05), "small_ms": G(50), "statements": G(1000, "stmts"),
    "events": G(60, "events"), "peak_mib": G(30, "MiB"), "read_mib": G(.5, "MiB"), "restart_read_mib": G(.5, "MiB"),
}


def seed(db, rng, case): watch_folder(db)


def prepare(ctx):
    """The photos are written once for each arm. Every run gets its own copy of them with the library."""
    photos(os.path.join(ctx.lib, "watched"), ctx.case["files"], 160, 120, tile=0)


def run(ctx):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    import pixlstash.tasks.watch_folder_import_task as importer
    from pixlstash.tasks.missing_watch_folder_import_finder import MissingWatchFolderImportFinder as Finder
    n, out, read, texts = ctx.case["files"], {}, [], Counter()
    opened = importer.open_within

    def open_and_note(path, folder):
        """The import reads every file it opens from its first to its last byte."""
        f = opened(path, folder); read.append(os.fstat(f.fileno()).st_size); return f

    def count(conn, cur, stmt, params, context, many): texts[" ".join(stmt.split())[:90]] += 1

    importer.open_within = open_and_note
    with server(ctx) as (srv, owner):
        ctx.notes["settle_ms"] = settle(srv)
        v, before = srv.vault, last_id(ctx)
        done, ended = threading.Event(), []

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
                if getattr(kind, "name", "") == "PICTURE_IMPORTED" and not first: first.append(data[0]); came.set()

            v.add_event_listener(told)
            t = time.perf_counter(); v._task_runner.submit(task)
            assert came.wait(300), "no picture was announced"
            r = owner.get(ctx.api + "/pictures", params={"fields": "grid", "id": first[0]}); shown = (time.perf_counter() - t) * 1e3
            assert r.status_code == 200 and [p["id"] for p in r.json()] == first, r.text[:300]
            assert done.wait(600), "the import did not end"
            return shown, (ended[0][0] - t) * 1e3, seen

        task = offered(); event.listen(Engine, "before_cursor_execute", count)
        with ctx.peak() as p:
            if ctx.case.get("page"):
                with open_window(srv, owner, ctx.api, listing="/pictures?fields=grid&sort=IMPORTED_AT&descending=true&limit=200") as w: first, total, seen = whole_import(task)
                ctx.notes.update(page_refreshes=w.refreshes, page_reads=w.reads, page_ms=round(w.ms))
            else: first, total, seen = whole_import(task)
        event.remove(Engine, "before_cursor_execute", count)
        assert [e[1:] for e in ended] == [("COMPLETED", None)], ended
        told = Counter(k for _, k, _ in seen)
        out.update({"small_ms": total} if n <= 50 else {"first_ms": first, "total_ms": total})
        out.update(events=sum(told.values()), peak_mib=p.mib, read_mib=sum(read) / 2**20)
        # The open window sends statements of its own, more of them the more often it is told.
        if not ctx.case.get("page"): out["statements"] = sum(texts.values())
        ids = sorted(i for _, k, d in seen if k == "PICTURE_IMPORTED" for i in d)
        stored = [i for (i,) in rows(ctx, f"SELECT id FROM picture WHERE id > {before} ORDER BY id")]
        assert ids == stored and len(ids) == n, (len(ids), len(stored), n)
        ctx.notes.update(first_ms=round(first, 1), told=told, top_statements=texts.most_common(12))
        if ctx.case.get("restart"):
            read.clear(); done.clear(); ended.clear(); again = offered()
            t = time.perf_counter(); v._task_runner.submit(again); assert done.wait(300) and ended[0][1:] == ("COMPLETED", None), ended
            out["restart_read_mib"], ctx.notes["restart_ms"] = sum(read) / 2**20, round((ended[0][0] - t) * 1e3)
        root = os.path.join(ctx.lib, "watched")
        check = {
            "pictures": digest(imported(ctx, before)), "count": len(imported(ctx, before)), "left_in_folder": digest(sorted(os.listdir(root))),
            "dates": digest(rows(ctx, f"SELECT original_file_name, created_at, imported_at IS NOT NULL, import_source_folder IS NOT NULL FROM picture WHERE id > {before} ORDER BY original_file_name")),
            "checked": rows(ctx, "SELECT last_checked IS NOT NULL FROM import_folder"),
            # A folder that fits in one batch is announced as before: once for each of the two messages.
            **({"messages": dict(told)} if n <= 200 else {}),
        }
    return {**out, "_check": check}
