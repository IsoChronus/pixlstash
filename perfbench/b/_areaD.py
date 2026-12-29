"""Shared by the area D benches: files on disk, one folder scan, and a probe for saves that wait."""
import contextlib, hashlib, json, os, sqlite3, threading, time

now = time.perf_counter
OLD = 1_700_000_000


def digest(x): return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]


def ref_dir(db_or_lib):
    """The generated reference folder: beside the library's own picture folder, inside the copied library."""
    lib = db_or_lib if isinstance(db_or_lib, str) else live_lib(db_or_lib)
    return os.path.join(lib, "ref")


def live_lib(db):
    p = os.path.dirname(next(r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main"))
    while not os.path.exists(os.path.join(p, "server-config.json")): p = os.path.dirname(p)
    return p


def rows(ctx, sql):
    db = sqlite3.connect(f"file:{ctx.vault_file()}?mode=ro", uri=True)
    try: return db.execute(sql).fetchall()
    finally: db.close()


def as_reference_folder(db, per_dir, tags_suffix=None, desc_suffix=None, sync=0):
    """Turn every picture of the fixture into one of reference folder 1, *per_dir* pictures to a subfolder (0: all in one)."""
    root = ref_dir(db)
    db.execute("INSERT INTO reference_folder(id, folder, label, allow_delete_file, sync_descriptions, sync_tags, description_suffix, tags_suffix, status, last_scanned, pending_reimport) VALUES(1,?,?,0,?,?,?,?,'active',?,0)",
               (root, "Ref", sync, sync, desc_suffix, tags_suffix, float(OLD)))
    ids = [r[0] for r in db.execute("SELECT id FROM picture")]
    db.executemany("UPDATE picture SET reference_folder_id=1, file_path=? WHERE id=?",
                   [(os.path.join(root, f"d{p // per_dir:05}" if per_dir else "", f"bench_{p:07}.jpg"), p) for p in ids])


def touch(paths, when=OLD, data=b""):
    """Files that a scan only lists: empty, with an old date. A scan never opens a file that it already knows."""
    made = set()
    for p in paths:
        d = os.path.dirname(p)
        if d not in made: os.makedirs(d, exist_ok=True); made.add(d)
        with open(p, "wb") as h: h.write(data)
        if when: os.utime(p, (when, when))


def picture_files(ctx, srv):
    root = srv.vault.image_root
    return [q for q in (os.path.join(root, p) for (p,) in rows(ctx, "SELECT file_path FROM picture")) if q.startswith(ctx.lib)]


def scan(srv, folder=None):
    """One whole scan task, as the planner hands it out: the library's own folder, or reference folder *folder*."""
    from pixlstash.tasks.reference_folder_scan_task import ReferenceFolderScanTask
    v = srv.vault
    path = os.path.abspath(v.image_root) if folder is None else ref_dir(LIB(srv))
    r = ReferenceFolderScanTask(database=v.db, revoke_removed=v.revoke_share_links, folder_id=folder, folder_path=path, resolved_path=path)._run_task()
    assert r["status"] == "active", r
    return r


def LIB(srv):
    p = os.path.abspath(srv.vault.image_root)
    while not os.path.exists(os.path.join(p, "server-config.json")): p = os.path.dirname(p)
    return p


@contextlib.contextmanager
def saves(srv, every=.01, over=30):
    """What a small save waits while the body runs: .longest ms, and .blocked ms: the time in which a save waits over *over* ms."""
    from pixlstash.database import DBPriority
    class W: pass
    w = W(); w.spans = []; stop = threading.Event()
    def noop(_s): return None
    def loop():
        nxt = now()
        while not stop.is_set():
            q = now()
            srv.vault.db.submit_task(noop, priority=DBPriority.IMMEDIATE).add_done_callback(lambda _f, q=q: w.spans.append((q, now())))
            nxt = max(nxt + every, now()); time.sleep(max(0, nxt - now()))
    t = threading.Thread(target=loop, daemon=True); t.start(); time.sleep(.1)
    try: yield w
    finally:
        stop.set(); t.join(); time.sleep(.2)
        w.longest = max((e - q) * 1e3 for q, e in w.spans); w.blocked = 0.0; end = 0
        for q, e in sorted(s for s in w.spans if (s[1] - s[0]) * 1e3 > over):
            w.blocked += max(0, e - max(q, end)) * 1e3; end = max(end, e)


@contextlib.contextmanager
def counted(module, name):
    """Count the calls of module.name."""
    class N: n = 0
    c, real = N(), getattr(module, name)
    def f(*a, **k): c.n += 1; return real(*a, **k)
    setattr(module, name, f)
    try: yield c
    finally: setattr(module, name, real)


def library_state(ctx):
    """Everything a scan may change in the picture rows, as one hash."""
    return digest(rows(ctx, "SELECT id, file_path, deleted, tags_file, description_file, description, full_sha, pixel_sha FROM picture ORDER BY id"))


def scan_metrics(ctx, srv, folder=None, n=3, memory=False):
    """The numbers of one repeated scan in which nothing changed on disk: its time, its CPU, and what a save waits meanwhile."""
    out = {}; first = scan(srv, folder)
    c0 = time.process_time(); out["scan"] = ctx.time(lambda: scan(srv, folder), n=n, warm=0); out["scan_cpu"] = (time.process_time() - c0) * 1e3 / n
    with saves(srv) as w: last = scan(srv, folder)
    out["save_longest"], out["save_blocked"] = w.longest, w.blocked
    if memory:
        with ctx.peak() as p: scan(srv, folder)
        out["memory"] = p.mib
    out["_check"] = {"first": {k: v for k, v in first.items() if v}, "last": {k: v for k, v in last.items() if v}, "library": library_state(ctx)}
    return out


# ---- pictures, and imports of them ----

def photo(w, h, k=0, noise=6.0, tile=512):
    """A photo-like picture as an array: a gradient, soft shapes and fine sensor noise; another one for each *k*.

    The noise repeats every *tile* pixels (fast to make). A ZIP finds such repeats, so where the packed size matters use tile=0: no repeat."""
    import cv2, numpy as np
    rng = np.random.default_rng(1000 + k)
    y, x = np.mgrid[0:h:8, 0:w:8]
    g = np.stack([60 + 120 * x / w, 50 + 130 * y / h, 90 + 60 * (x + y) / (w + h)], -1).astype(np.float32)
    g += cv2.resize(rng.normal(0, 28, (24, 32, 3)).astype(np.float32), (g.shape[1], g.shape[0]), interpolation=cv2.INTER_CUBIC)
    g = cv2.resize(g, (w, h), interpolation=cv2.INTER_LINEAR)
    if tile: g += np.tile(rng.normal(0, noise, (tile, tile, 1)).astype(np.float32), (h // tile + 1, w // tile + 1, 1))[:h, :w]
    else: g += rng.normal(0, noise, (h, w, 1)).astype(np.float32)
    return np.clip(g, 0, 255).astype(np.uint8)


def write_photo(path, a, exif=True, text=None):
    """Save an array as .jpg (quality 92, camera data) or .png (camera data, and *text* as the prompt that image tools write)."""
    from PIL import Image, PngImagePlugin
    im = Image.fromarray(a); more = {}; os.makedirs(os.path.dirname(path), exist_ok=True)
    if exif:
        e = Image.Exif(); e[271], e[272], e[274], e[306] = "ExampleCam", "Model 5", 1, "2024:06:01 08:00:00"; more["exif"] = e.tobytes()
    if path.endswith((".jpg", ".jpeg")): im.save(path, quality=92, **more)
    elif path.endswith(".png"):
        if text: more["pnginfo"] = PngImagePlugin.PngInfo(); more["pnginfo"].add_text("parameters", text)
        im.save(path, compress_level=1, **more)
    else: im.save(path, **more)
    os.utime(path, (OLD, OLD)); return path


def photos(folder, n, w, h, ext="jpg", first=0, tile=512, **k):
    return [write_photo(os.path.join(folder, f"photo_{first + i:05}.{ext}"), photo(w, h, first + i, tile=tile), **k) for i in range(n)]


def events(srv):
    """Every change message the server sends to open windows from now on: a list of (time, kind, data)."""
    seen = []
    srv.vault.add_event_listener(lambda kind, data=None: seen.append((now(), getattr(kind, "name", str(kind)), data)))
    return seen


def drop_in(srv, c, paths, api="/api/v1", batch=20, poll=.02, **target):
    """Import files as the web page does (upload, then commit): .seconds from commit to completed, and the last status."""
    class R: pass
    r = R(); q = c.post(api + "/pictures/import/staging", json={"total_files": len(paths), **target}); assert q.status_code == 200, q.text
    sid = q.json()["staging_id"]; r.events = events(srv)
    for i in range(0, len(paths), batch):
        hs = [open(p, "rb") for p in paths[i:i + batch]]
        q = c.post(f"{api}/pictures/import/staging/{sid}/files", files=[("file", (os.path.basename(p), h)) for p, h in zip(paths[i:i + batch], hs)])
        for h in hs: h.close()
        assert q.status_code == 200, q.text
    r.start = now(); q = c.post(f"{api}/pictures/import/staging/{sid}/commit"); assert q.status_code == 200, q.text
    while True:
        r.status = c.get(f"{api}/pictures/import/staging/{sid}/status").json()
        if r.status["stage"] in ("completed", "failed", "cancelled"): break
        assert now() - r.start < 900, r.status
        time.sleep(poll)
    r.seconds = now() - r.start; assert r.status["stage"] == "completed", r.status
    return r


def imported(ctx, after=0):
    """The rows of the pictures that arrived after id *after*, without ids, dates and random names."""
    return rows(ctx, f"SELECT original_file_name, width, height, format, size_bytes, pixel_sha, thumbnail_width, thumbnail_height, deleted, length(coalesce(comfyui_positive_prompt,'')) FROM picture WHERE id > {after} ORDER BY original_file_name")


def last_id(ctx): return rows(ctx, "SELECT coalesce(max(id),0) FROM picture")[0][0]


SIDEBAR = ("/characters?include_counts=true", "/picture_sets", "/projects?include_counts=true", "/characters/ALL/summary",
           "/characters/UNASSIGNED/summary", "/characters/SCRAPHEAP/summary", "/projects/UNASSIGNED/summary", "/pictures/count?favourite=1")


@contextlib.contextmanager
def open_window(srv, c, api, listing=None):
    """A second open window: for each message about new pictures it reads them and the sidebar counts, as the page does.

    *listing*: the grid is sorted so that it cannot place a new picture itself, and reads this listing again.
    """
    import queue
    from fastapi.testclient import TestClient
    class W: reads = 0; ms = 0.0; refreshes = 0
    w, q = W(), queue.Queue(); c2 = TestClient(srv.api, cookies=c.cookies)
    def heard(kind, data=None):
        name = getattr(kind, "name", str(kind)); d = data if isinstance(data, dict) else {}
        if name == "PICTURE_IMPORTED" or (name == "CHANGED_PICTURES" and d.get("change_kind") == "added"): q.put(d.get("picture_ids") or [])
    srv.vault.add_event_listener(heard)
    def loop():
        while (ids := q.get()) is not None:
            time.sleep(.2); stop = False                      # the page collects messages for a moment as well
            while not q.empty():
                more = q.get()
                if more is None: stop = True; break
                ids = ids + more
            t = now(); w.refreshes += 1
            urls = [listing] if listing else ["/pictures?fields=grid&sort=IMPORTED_AT&" + "&".join(f"id={i}" for i in ids)] if ids else []
            for u in [*urls, *SIDEBAR]:
                r = c2.get(api + u); assert r.status_code == 200, (u, r.status_code, r.text[:300]); w.reads += 1
            w.ms += (now() - t) * 1e3
            if stop: return
    t = threading.Thread(target=loop, daemon=True); t.start()
    try: yield w
    finally: q.put(None); t.join(300)


# ---- watch folders ----

def watch_folder(db, delete=0):
    root = os.path.join(live_lib(db), "watched")
    db.execute("INSERT INTO import_folder(id, folder, label, delete_after_import) VALUES(1, ?, 'Watched', ?)", (root, delete))


def watched(srv): return os.path.join(LIB(srv), "watched")


def watch_finder(srv):
    from pixlstash.tasks import TaskType
    return srv.vault._planner_work_finders[TaskType.WATCH_FOLDERS]


def already_imported(srv, folder):
    """Tell the finder that every file now in *folder* was imported before and kept there."""
    f = watch_finder(srv)
    for root, _, files in os.walk(folder):
        for n in files:
            p = os.path.join(root, n); f._dispatched_stats[os.path.normcase(os.path.abspath(p))] = f._stat_signature(p)


@contextlib.contextmanager
def busy_server(srv, each=.05):
    """Background work without a model: short tasks, one after the other, as tagging hands them out."""
    from pixlstash.tasks import TaskType
    from pixlstash.tasks.base_task import BaseTask
    class StandIn(BaseTask):
        def _run_task(self): time.sleep(each); return {"changed_count": 0, "changed": []}
    face = srv.vault._planner_work_finders[TaskType.FACE_EXTRACTION]; before = face.find_task; face.find_task = lambda: StandIn("StandInTask")
    srv.vault.wake()
    try: yield
    finally: face.find_task = before


def pictures_named(ctx, name): return rows(ctx, f"SELECT id, pixel_sha, size_bytes, import_source_folder IS NOT NULL FROM picture WHERE original_file_name='{name}'")


def wait_for(fn, limit=60, poll=.05):
    """Seconds until fn() is true."""
    t = now()
    while not fn():
        if now() - t > limit: raise TimeoutError(f"not within {limit} s")
        time.sleep(poll)
    return now() - t


@contextlib.contextmanager
def long_saves(srv, each=1.0):
    """Big saves on the library's one writer, one after the other, as a rescan or a bulk edit makes them."""
    from pixlstash.database import DBPriority
    from sqlalchemy import text
    def write(s): s.execute(text("UPDATE picture SET description = description WHERE id = 1")); time.sleep(each); s.commit()
    stop = threading.Event()
    def loop():
        while not stop.is_set(): srv.vault.db.submit_task(write, priority=DBPriority.LOW).result()
    t = threading.Thread(target=loop, daemon=True); t.start(); time.sleep(.2)
    try: yield
    finally: stop.set(); t.join()


# ---- exports ----

def linked_photos(ctx, srv, ids, w=640, h=960, kinds=40, tile=512):
    """A file for each of the pictures *ids*: *kinds* different photos, linked to as many names as needed."""
    made = photos(os.path.join(ctx.lib, "src"), kinds, w, h, tile=tile)
    for p, (f,) in zip(ids, (rows(ctx, f"SELECT file_path FROM picture WHERE id={p}")[0] for p in ids)):
        t = os.path.join(srv.vault.image_root, f)
        if not os.path.exists(t): os.link(made[p % kinds], t)


def export(srv, c, api, url, body=None):
    """One export from the click to the finished ZIP: (names, checksums and sizes of the files in it, bytes of the ZIP)."""
    import zipfile
    r = c.post(api + url, json=body) if body else c.get(api + url); assert r.status_code == 200, r.text
    tid = r.json()["task_id"]
    while (s := c.get(f"{api}/pictures/export/status", params={"task_id": tid}).json())["status"] == "in_progress": time.sleep(.02)
    assert s["status"] == "completed", s
    path = srv.export_tasks[tid]["file_path"]
    with zipfile.ZipFile(path) as z: inside = [(i.filename, i.CRC, i.file_size) for i in z.infolist()]
    size = os.path.getsize(path); c.post(f"{api}/pictures/export/cancel/{tid}"); return inside, size


def field_counts(resources):
    """How many of a preview's rows name each changed field: {"score": 17, "(new)": 3}."""
    import collections
    return dict(collections.Counter(f for r in resources for f in r["changed_fields"]))


def settle(srv, limit=300):
    """Wait for the background tasks the server started before the harness took its finders off (1 to 4 of them,
    another number each run; they write to the library), then for one save. Returns the time this took, in ms."""
    r, t, calm = srv.vault._task_runner, now(), 0
    while calm < 5:
        assert now() - t < limit, ("still busy", [x.type for x in r._active_tasks.values()])
        calm = calm + 1 if r._queue.empty() and r._gpu_queue.empty() and not r._active_tasks and not r._requeued else 0
        time.sleep(.05)
    srv.vault.db.run_task(lambda _s: None)
    return (now() - t) * 1e3
