"""Shared by the area C benches: background checks, bulk writes and pauses."""
import contextlib, hashlib, json, os, socket, sqlite3, subprocess, sys, threading, time

now = time.perf_counter
DAY = "2024-01-01 08:00:00.000000"


def digest(x): return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]


def rows(ctx, sql, *a):
    db = sqlite3.connect(f"file:{ctx.vault_file()}?mode=ro", uri=True)
    try: return db.execute(sql, a).fetchall()
    finally: db.close()


def settled(db):
    """Fill in what fixture.py leaves open, so that no background finder has work of its own when the server starts."""
    db.execute("UPDATE picture SET orientation=1, workflow_hash_version='1'")


def read(srv, fn, *a):
    """One read as a background finder makes it."""
    return srv.vault.db.run_immediate_read_task(fn, *a)


def cold(ctx, srv, fn, n=3):
    """Median ms of *fn* when neither SQLite nor the operating system holds the library in memory."""
    f = ctx.vault_file(); out = []
    for _ in range(n):
        srv.vault.db._engine.dispose()
        with open(f, "rb+") as h: os.fsync(h.fileno()); os.posix_fadvise(h.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        out.append(ctx.once(fn)[0])
    ctx.notes["cold_ms"] = [round(x, 2) for x in out]
    return sorted(out)[n // 2]


def tasks_tab(srv, skip=()):
    """The Tasks tab's read of all counts: {row: [remaining, total]}. *skip*: rows whose finder may or may not have run a batch before the harness took it off."""
    return {k: [v["remaining"], v["total"]] for k, v in sorted(srv.vault._build_worker_progress_snapshot().items()) if k not in skip}


@contextlib.contextmanager
def saves(srv, every=.01):
    """Small saves in a steady stream while the body runs: .longest and .mean ms that one waited."""
    from pixlstash.database import DBPriority
    class W: pass
    w = W(); w.ms = []; stop = threading.Event()
    def noop(_s): return None
    def loop():
        nxt = now()
        while not stop.is_set():
            q = now()
            srv.vault.db.submit_task(noop, priority=DBPriority.IMMEDIATE).add_done_callback(lambda _f, q=q: w.ms.append((now() - q) * 1e3))
            nxt = max(nxt + every, now()); time.sleep(max(0, nxt - now()))
    t = threading.Thread(target=loop, daemon=True); t.start(); time.sleep(.1)
    try: yield w
    finally:
        stop.set(); t.join(); time.sleep(.2); w.longest = max(w.ms); w.mean = sum(w.ms) / len(w.ms)


def put(db, table, cols, rows):
    db.executemany(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", rows)


MS, WAIT = dict(role="claim", unit="ms", need=1.2, floor=30), dict(role="claim", unit="ms", need=1.2, floor=30)


def bulk(ctx, srv, c, method, path, body=None):
    """One request of a person while small saves go on: ms of the request, ms that the unluckiest save waited, MiB at the highest point, the answer."""
    with ctx.peak() as p, saves(srv, .02) as w:
        ms, r = ctx.once(lambda: c.request(method, ctx.api + path, json=body))
    assert r.status_code == 200, (method, path, r.status_code, r.text[:500])
    ctx.notes.setdefault("bulk", []).append([method, path, round(ms, 1), round(w.longest, 1), round(w.mean, 2), round(p.mib, 1)])
    return ms, w.longest, p.mib, r.json()


def counted(ctx, c, method, path, body=None):
    """The same request with its statements counted: (all statements, writes of metadata hashes, answer)."""
    with ctx.sql() as q: r = c.request(method, ctx.api + path, json=body)
    assert r.status_code == 200, (method, path, r.status_code, r.text[:500])
    return q.n, sum(t.lstrip().startswith("UPDATE picture SET metadata_hash") for t in q.texts), r.json()


PICTURE = "SELECT id, deleted, deleted_at IS NULL, project_id, pending_character_id, stack_id, stack_position, description, hex(text_embedding), CASE WHEN deleted THEN NULL ELSE metadata_hash END, text_score, prompt_match, perceptual_hash, orientation, layout_check_due_at IS NULL FROM picture ORDER BY id"


def after(ctx, *more):
    """What the changes left in the library, without the times."""
    return [digest(rows(ctx, q)) for q in (PICTURE, "SELECT id, picture_id, character_id FROM face ORDER BY id", "SELECT set_id, picture_id, smart_auto FROM picturesetmember ORDER BY 1, 2",
        "SELECT project_id, picture_id FROM pictureprojectmember ORDER BY 1, 2", "SELECT op_type, target_type, target_ids, target_count, summary, undoable, status FROM operation ORDER BY id", *more)]


def stacks(db, first, count, size=4):
    """Put *count* groups of *size* neighbouring pictures, from *first* on, into stacks."""
    for s in range(1, count + 1):
        db.execute("INSERT INTO picturestack(id, created_at, updated_at) VALUES(?,?,?)", (s, DAY, DAY))
        db.executemany("UPDATE picture SET stack_id=?, stack_position=? WHERE id=?", [(s, k, first + (s - 1) * size + k) for k in range(size)])


def people(db, n):
    db.executemany("INSERT INTO character(id, name) VALUES(?,?)", [(i, f"Person {i}") for i in range(1, n + 1)])


@contextlib.contextmanager
def launch(ctx, bench):
    """The server in its own process through its own Server.run() (see _c_serve.py): .url .pid .mem(key) .reset_peak(), and .ask(name, *args) calls a function of b/<bench>.py in it."""
    import httpx
    with socket.socket() as k: k.bind(("127.0.0.1", 0)); port = k.getsockname()[1]
    log = os.path.join(os.path.dirname(ctx.lib), "server.log")
    p = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_c_serve.py"), ctx.code, ctx.lib, str(port), bench],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(log, "w"), text=True, bufsize=1, env={**os.environ, "PYTHONPATH": ctx.code})
    class S: pass
    s = S(); s.url, s.pid, s.proc, s.log = f"http://127.0.0.1:{port}", p.pid, p, log; turn = threading.Lock()
    s.mem = lambda key="VmRSS": next(int(l.split()[1]) / 1024 for l in open(f"/proc/{p.pid}/status") if l.startswith(key))
    s.reset_peak = lambda: open(f"/proc/{p.pid}/clear_refs", "w").write("5")
    def ask(*what):
        with turn: p.stdin.write(json.dumps(what) + "\n"); r = json.loads(p.stdout.readline())
        assert "ok" in r, (what, r); return r["ok"]
    s.ask = ask
    try:
        end = now() + 120
        while True:
            try: httpx.get(s.url + "/version", timeout=2); break
            except httpx.HTTPError:
                if p.poll() is not None or now() > end: raise RuntimeError(open(log).read()[-3000:])
                time.sleep(.1)
        yield s
    finally:
        p.send_signal(2)
        try: p.wait(60)
        except subprocess.TimeoutExpired: p.kill(); p.wait()


# Called inside the server process, by name, through launch().ask(). Both arms wait in the same way.

def hold_writer(srv, seconds):
    """The library's one writer is busy for *seconds*, as during a large change. Returns when it is."""
    from pixlstash.database import DBPriority
    on = threading.Event()
    def busy(_s): on.set(); time.sleep(seconds)
    srv.vault.db.submit_task(busy, priority=DBPriority.IMMEDIATE); return on.wait(30)


def hold_reads(srv, seconds):
    """Reads wait for *seconds*, as while a restore puts its database in place (the product's own lock). Returns when they do."""
    on = threading.Event()
    def busy():
        with srv.vault.db.exclusive_engine_access(): on.set(); time.sleep(seconds)
    threading.Thread(target=busy, daemon=True).start(); return on.wait(30)


@contextlib.contextmanager
def others(s, path="/version", every=.01, client=None):
    """An unrelated small request, sent again and again while the body runs: .longest and .mean ms it took."""
    import httpx
    class W: pass
    w = W(); w.ms = []; stop = threading.Event(); c = client or httpx.Client(base_url=s.url, timeout=600)
    def loop():
        while not stop.is_set(): q = now(); r = c.get(path); w.ms.append((now() - q) * 1e3); assert r.status_code == 200, (path, r.status_code); time.sleep(every)
    t = threading.Thread(target=loop, daemon=True); t.start(); time.sleep(.3); w.ms.clear()
    try: yield w
    finally: time.sleep(.05); stop.set(); t.join(); w.longest = max(w.ms); w.mean = sum(w.ms) / len(w.ms)


def together(jobs, at_once):
    """Run the calls *jobs* on *at_once* threads: (ms until the last one is done, their results)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(at_once) as ex:
        t = now(); r = [f.result() for f in [ex.submit(j) for j in jobs]]
        return (now() - t) * 1e3, r


def load_models(srv):
    """The model libraries that the product loads later, with two small models with random weights: [objects before, objects after]."""
    import gc
    before = len(gc.get_objects())
    import onnxruntime, open_clip, sentence_transformers, torch, torchvision, transformers  # noqa: E401, F401
    keep = [transformers.BertModel(transformers.BertConfig(hidden_size=64, intermediate_size=128, num_hidden_layers=12, num_attention_heads=4)).eval(), torchvision.models.convnext_tiny(weights=None).eval()]
    with torch.no_grad(): keep[1](torch.zeros(1, 3, 224, 224))
    srv._bench_models = keep
    return [before, len(gc.get_objects())]


def full_pause(srv, n=5):
    """Median milliseconds of a full clean-up in the running server."""
    import gc
    out = []
    for _ in range(n): t = now(); gc.collect(); out.append((now() - t) * 1e3)
    return sorted(out)[n // 2]


PAUSES = []


def watch_gc(srv):
    """From now on note every clean-up: gc_seen() gives and clears [generation, ms]."""
    import gc
    t = [0]
    def note(phase, info):
        if phase == "start": t[0] = now()
        else: PAUSES.append([info["generation"], (now() - t[0]) * 1e3])
    gc.callbacks.append(note)


def gc_seen(srv): r = PAUSES[:]; PAUSES.clear(); return r
