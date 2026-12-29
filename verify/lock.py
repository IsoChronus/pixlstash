"""lock.py MODE name=scrap.py,ghost.py...  (the first version is the base; no server, a new database file per run)

count: statements, statement starts and rows fetched by one purge.  Every start and every row is one sqlite3_step.
quiet: time of one purge.   busy: the same beside a thread that runs pure Python in the same process.
"""
import importlib.util, logging, os, random, shutil, statistics as st, sys, tempfile, threading, time
from datetime import datetime, timezone

from sqlalchemy import event, text
from sqlmodel import Session, SQLModel

import pixlstash.db_models  # noqa: F401
from pixlstash import database
from pixlstash.db_models import Picture

logging.disable(logging.CRITICAL)
mode, mods, rnd = sys.argv[1], {}, random.Random(time.time_ns())
sys.setswitchinterval(float(os.environ.get("SWITCH", "0.005")))
for a in sys.argv[2:]:
    name, paths = a.split("=")
    pair = []
    for kind, path in zip("sg", paths.split(",")):
        spec = importlib.util.spec_from_file_location(f"{kind}_{name}", path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[f"{kind}_{name}"] = m
        spec.loader.exec_module(m)
        pair.append(m)
    pair[0].collect_ghost_candidates_in_session = pair[1].collect_ghost_candidates_in_session
    mods[name] = pair[0]
tmp = tempfile.mkdtemp()
h = lambda: "%064x" % rnd.getrandbits(256)


def fixture(library, gone):
    path = f"{tmp}/{library}-{gone}.db"
    if os.path.exists(path):
        return path
    e = database.create_configured_engine(path)
    SQLModel.metadata.create_all(e)
    shas = [h() for _ in range(189)]
    with e.begin() as c:
        c.execute(text("INSERT OR IGNORE INTO library (id) VALUES (1)"))
        for k in range(0, library, 5000):
            c.execute(Picture.__table__.insert(), [dict(file_path=f"{'d' * 70}/pic{i:07d}.png", pixel_sha=h(), format="PNG", deleted=i < gone, deleted_at=datetime(2020, 1, 1, tzinfo=timezone.utc) if i < gone else None, workflow_instance_hash=h() if i % 10 < 7 else None, workflow_structural_hash=rnd.choice(shas) if i % 10 < 7 else None, comfyui_positive_prompt=(h() * 9)[:520] if i % 10 < 7 else None) for i in range(k, min(library, k + 5000))])
    with e.connect() as c:
        c.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    e.dispose()
    return path


def purge(m, source, gone, unplugged, counts=None):
    path = f"{tmp}/run.db"
    for end in ("-wal", "-shm", ""):
        if os.path.exists(path + end):
            os.remove(path + end)
    shutil.copy(source, path)
    e = database.create_configured_engine(path)
    if counts is not None:
        def hook(dbapi, rec):
            real = getattr(dbapi, "driver_connection", dbapi)
            real.set_trace_callback(lambda sql: counts.__setitem__("starts", counts["starts"] + (not sql.startswith("--"))))  # "--": a foreign key action inside a step
            def row(cur, r):
                counts["rows"] += 1
                return r
            real.row_factory = row
        event.listen(e, "connect", hook)
        event.listen(e, "before_cursor_execute", lambda *a: counts.__setitem__("statements", counts["statements"] + 1))
    with Session(e) as s:
        database._attach_session_hooks(s)
        s.execute(text("SELECT count(*) FROM picture")).scalar()
        if counts is not None:
            counts.update(statements=0, starts=0, rows=0)
        t = time.perf_counter()
        plan, n, owned, _, _ = m.plan_and_purge_in_session(s, None, False, None)
        if unplugged:
            m.mark_files_kept_in_session(s, [m.DeletedFileLog.hash_path(x[1]) for x in plan.removal_targets], owned)
        took = (time.perf_counter() - t) * 1e3
    assert n == gone, n
    e.dispose()
    return took



if mode == "count":
    for gone, unplugged in ((1, False), (1000, False), (2000, False), (1000, True), (2000, True)):
        source = fixture(5000, gone)
        for name, m in mods.items():
            c = {}
            c.update(statements=0, starts=0, rows=0)
            purge(m, source, gone, unplugged, c)
            print(f"ZZ {gone} of 5000{' unplugged' if unplugged else ''}: {name:4} statements {c['statements']} starts {c['starts']} rows {c['rows']} steps {c['starts'] + c['rows']}", flush=True)
    sys.exit()

CASES = {"quiet": ((5000, 1, False, 40), (20000, 1, False, 40), (5000, 200, False, 30), (5000, 200, True, 30), (20000, 2000, False, 15), (20000, 2000, True, 15)),
         "one": ((2000, 1, False, 10**6),),
         "busy": ((2000, 1, False, 20), (5000, 1, False, 12), (2000, 200, False, 10), (2000, 200, True, 10))}[mode]
for library, gone, unplugged, pairs in CASES:
    source, took, stop = fixture(library, gone), {n: [] for n in mods}, threading.Event()

    def spin():
        x = 0
        while not stop.is_set():
            for _ in range(10000):
                x += 1

    if mode != "quiet":
        threading.Thread(target=spin, daemon=True).start()
    begin = time.time()
    for r in range(pairs + 1):
        order = list(mods)
        rnd.shuffle(order)
        for n in order:
            t = purge(mods[n], source, gone, unplugged)
            if r:
                took[n].append(t)
        if time.time() - begin > (600 if mode == "one" else 420):
            break
    stop.set()
    base = next(iter(took))
    for n, v in took.items():
        diff = [b - x for b, x in zip(took[base], v)]
        boot = sorted(st.median(rnd.choices(diff, k=len(diff))) for _ in range(2000))
        print(f"ZZ {mode} {gone} of {library}{' unplugged' if unplugged else ''}: {n:4} {st.median(v):9.2f} ms  gain {st.median(diff):8.2f} [{boot[50]:.2f}, {boot[1949]:.2f}]  wins {sum(x > 0 for x in diff)}/{len(diff)}", flush=True)
    if mode == "one":
        for n in list(took)[1:]:
            print("ZR", os.environ.get("SWITCH", "0.005"), n, *(f"{a:.1f}/{b:.1f}" for a, b in zip(took[base], took[n])))
