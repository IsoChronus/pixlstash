"""One run in one fresh process: one arm, one case, one copy of the library.

usage: one.py --empty CODE LIB          make an empty library with an owner account
       one.py --open CODE LIB [BENCH CASE]   let the arm open (and migrate) the library, then run the bench's prepare()
       one.py --run CODE LIB BENCH CASE OUT  run the bench, write its numbers
CODE is the source tree of the arm. Nothing of the product is changed on disk.
"""
import contextlib, gc, importlib.util, json, logging, os, subprocess, sys, threading, time

mode, CODE, LIB = sys.argv[1:4]
sys.path.insert(0, CODE)
HERE = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(LIB)
for k, d in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("TMPDIR", "tmp")):
    os.environ[k] = os.path.join(root, d); os.makedirs(os.environ[k], exist_ok=True)
os.environ.update(HOME=root, HF_HUB_OFFLINE="1", PYTHONHASHSEED="0")
for k in [k for k in os.environ if k.startswith("PIXLSTASH_") and k != "PIXLSTASH_FFMPEG"]: del os.environ[k]
os.environ["PIXLSTASH_TELEMETRY_DEV"] = "1"
now = time.perf_counter
USER, PW, API = "owner", "example-owner-password", "/api/v1"


def rss(key):
    return next(int(l.split()[1]) / 1024 for l in open("/proc/self/status") if l.startswith(key))


def settle(runner, limit=900):
    """Wait until no background task runs or waits. A server starts some before a bench can take the finders off, such as the
    scan of the library folder, and those go on for a while: over a minute with 100,000 pictures."""
    end, quiet = time.monotonic() + limit, 0
    while quiet < 5:
        with runner._active_task_lock: busy = len(runner._active_tasks)
        quiet = 0 if busy or runner._queue.qsize() or runner._gpu_queue.qsize() else quiet + 1
        if time.monotonic() > end: raise RuntimeError(f"background tasks did not end in {limit} s: {list(runner._active_tasks.values())}")
        time.sleep(.1)


class Ctx:
    """What a bench gets. Every helper works the same for every arm."""

    def __init__(self, case):
        self.case, self.lib, self.code, self.tmp = case, LIB, CODE, os.path.join(root, "tmp")
        self.api, self.user, self.pw = API, USER, PW
        self.notes = {}

    @contextlib.contextmanager
    def server(self, keep=()):
        """The product's Server with its owner logged in, inside this process: (server, client).

        Background finders are taken off, except the TaskType names in *keep*.
        """
        from fastapi.testclient import TestClient
        from pixlstash.server import Server
        from pixlstash.tasks import TaskType
        import pixlstash
        assert os.path.realpath(pixlstash.__file__).startswith(os.path.realpath(CODE)), pixlstash.__file__
        srv = Server(os.path.join(LIB, "server-config.json"))
        try:
            v = srv.vault
            face = v._planner_work_finders.get(TaskType.FACE_EXTRACTION)
            if face is not None and "FACE_EXTRACTION" not in keep: face.find_task = lambda: None
            kinds = tuple(k for k in v._planner_work_finders if k != TaskType.FACE_EXTRACTION and k.name not in keep)
            for k in kinds: v._planner_work_finders.pop(k, None)
            v._work_planner.detach_finders(kinds)
            client = TestClient(srv.api)
            r = client.post(API + "/login", json={"username": USER, "password": PW}); assert r.status_code == 200, r.text
            yield srv, client
        finally:
            srv.close()

    @contextlib.contextmanager
    def serve(self, *flags):
        """The same server in its own process, on a free port: an object with .url, .pid, .cpu(), .mem(key).

        Use it when the time of the whole request or of the event loop matters.
        """
        import socket
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        log = open(os.path.join(root, "server.log"), "w")
        p = subprocess.Popen([sys.executable, f"{HERE}/one.py", "--serve", CODE, LIB, str(port), *flags], stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONPATH": CODE})
        class S: pass
        s = S(); s.url, s.pid, s.port, s.proc = f"http://127.0.0.1:{port}", p.pid, port, p
        s.cpu = lambda: (lambda f: (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK"))(open(f"/proc/{p.pid}/stat").read().rsplit(")", 1)[1].split())
        s.mem = lambda key="VmRSS": next(int(l.split()[1]) / 1024 for l in open(f"/proc/{p.pid}/status") if l.startswith(key))
        s.reset_peak = lambda: open(f"/proc/{p.pid}/clear_refs", "w").write("5")
        s.log = log.name
        try:
            import httpx
            end = time.monotonic() + (1000 if "--settled" in flags else 120)
            while True:
                try: httpx.get(s.url + "/", timeout=2); break
                except httpx.HTTPError:
                    if p.poll() is not None or time.monotonic() > end: raise RuntimeError(open(log.name).read()[-3000:])
                    time.sleep(.1)
            yield s
        finally:
            p.send_signal(2)
            try: p.wait(60)
            except subprocess.TimeoutExpired: p.kill(); p.wait()

    def visitor(self, srv, owner, kind="picture_set", id=1):
        """A TestClient that opened a share link: a read-only token for one resource."""
        from fastapi.testclient import TestClient
        r = owner.post(API + "/users/me/token", json={"description": "link", "scope": "READ", "resource_type": kind, "resource_id": id}); assert r.status_code == 200, r.text
        c = TestClient(srv.api); c.headers["Authorization"] = "Bearer " + r.json()["token"]; return c

    def login(self, s):
        """An httpx client that is logged in to a serve() server."""
        import httpx
        # uvicorn closes a connection after 5 s without a request, and httpx would use it for as long: a request sent at that moment is lost.
        c = httpx.Client(base_url=s.url, timeout=600, limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=3))
        r = c.post(API + "/login", json={"username": USER, "password": PW}); assert r.status_code == 200, r.text
        return c

    def time(self, fn, n=5, warm=1):
        """Median milliseconds of *n* calls after *warm* unmeasured ones. Keeps every value in notes."""
        for _ in range(warm): fn()
        self.tidy(); out = []
        for _ in range(n): t = now(); fn(); out.append((now() - t) * 1e3)
        self.notes.setdefault("times_ms", []).append([round(x, 4) for x in out])
        return sorted(out)[len(out) // 2] if n % 2 else sum(sorted(out)[n // 2 - 1:n // 2 + 1]) / 2

    def once(self, fn):
        """(milliseconds of one call, its result)."""
        self.tidy(); t = now(); r = fn(); return (now() - t) * 1e3, r

    probing = False

    def tidy(self):
        """Collect garbage before a timing, but never while a probe runs: it stops every thread for over 100 ms, and the
        probe's request that was just sent would count it, in either arm by chance. The probes collect before they start."""
        if not self.probing: gc.collect()

    @contextlib.contextmanager
    def quiet(self):
        """For a bench with its own probe thread: garbage is collected now and not again inside."""
        gc.collect(); self.probing = True
        try: yield
        finally: self.probing = False

    @contextlib.contextmanager
    def peak(self):
        """MiB the process grew above its level at the start, at the highest point: use as `with ctx.peak() as p: ...; p.mib`."""
        class P: mib = None
        p = P(); gc.collect()
        open("/proc/self/clear_refs", "w").write("5"); base = rss("VmRSS")
        try: yield p
        finally: p.mib = max(0.0, rss("VmHWM") - base)

    @contextlib.contextmanager
    def pyheap(self):
        """Highest Python heap growth in MiB (tracemalloc; slows code down, so never time inside)."""
        import tracemalloc
        class P: mib = None
        p = P(); gc.collect(); tracemalloc.start(); base = tracemalloc.get_traced_memory()[0]; tracemalloc.reset_peak()
        try: yield p
        finally: p.mib = (tracemalloc.get_traced_memory()[1] - base) / 2**20; tracemalloc.stop()

    @contextlib.contextmanager
    def sql(self):
        """Count SQL statements and SQLite work: .n statements, .steps thousands of virtual machine steps, .texts."""
        from sqlalchemy import event
        from sqlalchemy.engine import Engine
        class C: n = 0; steps = 0; texts = []
        c = C(); c.texts = []; armed = []
        def tick(): c.steps += 1; return 0
        def before(conn, cur, stmt, params, ctx, many):
            c.n += 1; c.texts.append(stmt)
            raw = conn.connection.dbapi_connection
            if raw not in armed: raw.set_progress_handler(tick, 1000); armed.append(raw)
        event.listen(Engine, "before_cursor_execute", before)
        try: yield c
        finally:
            event.remove(Engine, "before_cursor_execute", before)
            for raw in armed:
                with contextlib.suppress(Exception): raw.set_progress_handler(None, 0)

    @contextlib.contextmanager
    def writer_probe(self, srv, every=.02):
        """How long a small save would wait for the vault's one writer: .longest ms, .over100 ms-count."""
        from pixlstash.database import DBPriority
        class W: waits = []
        w = W(); w.waits = []; stop = threading.Event()
        def noop(_s): return None
        def loop():
            nxt = now()
            while not stop.is_set():
                q = now()
                f = srv.vault.db.submit_task(noop, priority=DBPriority.IMMEDIATE)
                f.add_done_callback(lambda _f, q=q: w.waits.append((now() - q) * 1e3))
                nxt = max(nxt + every, now() - 1); time.sleep(max(0, nxt - now()))
        t = threading.Thread(target=loop, daemon=True)
        with self.quiet():
            t.start(); time.sleep(.1)
            try: yield w
            finally:
                stop.set(); t.join(); time.sleep(.2)
            w.longest = max(w.waits); w.over100 = sum(x > 100 for x in w.waits)

    @contextlib.contextmanager
    def loop_probe(self, s, path="/version", every=.02):
        """How long an unrelated small request waits while the server works: .longest ms, .over100."""
        import httpx
        class W: waits = []
        w = W(); w.waits = []; stop = threading.Event(); pool = []
        def hit(c):
            q = now(); c.get(s.url + path); w.waits.append((now() - q) * 1e3)
        def loop():
            with httpx.Client(timeout=600) as c:
                while not stop.is_set(): hit(c); time.sleep(every)
        t = threading.Thread(target=loop, daemon=True)
        with self.quiet():
            t.start(); time.sleep(.3); w.waits.clear()
            try: yield w
            finally: stop.set(); t.join()
            w.longest = max(w.waits); w.over100 = sum(x > 100 for x in w.waits)

    def vault_file(self):
        return next(os.path.join(d, "vault.db") for d, _, f in os.walk(LIB) if "vault.db" in f)

    def node(self, script, *args):
        """Run perfbench/b/<script> with vite-node or node; it prints one JSON line last. cwd is the arm's frontend folder."""
        tool = ["node"] if script.endswith(".mjs") else ["npx", "vite-node"]
        r = subprocess.run([*tool, os.path.join(HERE, "b", script), *map(str, args)], cwd=os.path.join(CODE, "frontend"), text=True, capture_output=True,
                           env={**os.environ, "HOME": os.environ.get("PB_HOME", root), "NODE_PATH": os.path.join(CODE, "frontend/node_modules"), "ARM": CODE})
        if r.returncode: raise RuntimeError(r.stdout[-1500:] + r.stderr[-3000:])
        return json.loads(r.stdout.strip().splitlines()[-1])


def bench(name):
    spec = importlib.util.spec_from_file_location("bench_" + name, f"{HERE}/b/{name}.py")
    m = importlib.util.module_from_spec(spec); sys.path.insert(1, f"{HERE}/b"); spec.loader.exec_module(m); return m


if __name__ == "__main__":
    logging.disable(logging.INFO)
    if mode == "--empty":
        import pixlstash.server as ps
        json.dump({"port": 8000, "default_device": "cpu"}, open(f"{LIB}/server-config.json", "w")); os.makedirs(f"{LIB}/images", exist_ok=True)
        with Ctx({}).server(): pass
    elif mode == "--serve":
        import uvicorn
        with Ctx({}).server(keep=[f[7:] for f in sys.argv[5:] if f.startswith("--keep=")]) as (srv, _):
            if "--settled" in sys.argv[5:]: settle(srv.vault._task_runner)
            with contextlib.suppress(KeyboardInterrupt):
                uvicorn.Server(uvicorn.Config(srv.api, host="127.0.0.1", port=int(sys.argv[4]), log_level="warning")).run()
    elif mode == "--open":
        b = bench(sys.argv[4]); ctx = Ctx(b.CASES[sys.argv[5]])
        if getattr(b, "LIBRARY", True):
            with ctx.server(): pass
        if hasattr(b, "prepare"): b.prepare(ctx)
    elif mode == "--run":
        b = bench(sys.argv[4]); ctx = Ctx(b.CASES[sys.argv[5]])
        # A run that writes starts from a fresh copy of the library; without this its first save also pays for putting that copy on disk.
        if getattr(b, "WRITES", False): os.sync()
        t = now(); c0 = time.process_time(); r = b.run(ctx)
        r = {"m": {k: v for k, v in r.items() if k != "_check"}, "check": r.get("_check"), "wall": round(now() - t, 2), "cpu": round(time.process_time() - c0, 2), "notes": ctx.notes}
        json.dump(r, open(sys.argv[6], "w"))
