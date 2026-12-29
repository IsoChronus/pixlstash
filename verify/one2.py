"""one2.py ROWS ROUNDS name=file...: the two reads in parts, and other ways to write them.

All versions run in one process, in turn, on the same database file. Prints the median of each and, against the
first version, the median of the paired differences with a 95 % bootstrap interval, and the wins.
"""
import importlib.util, logging, os, random, statistics as st, sys, tempfile, time, tracemalloc

from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine, select

import pixlstash.db_models  # noqa: F401
from pixlstash.db_models import Picture

logging.disable(logging.CRITICAL)
rows, rounds = int(sys.argv[1]), int(sys.argv[2])
mods = {}
for a in sys.argv[3:]:
    name, path = a.split("=")
    spec = importlib.util.spec_from_file_location("svc_" + name, path)
    mods[name] = m = importlib.util.module_from_spec(spec)
    sys.modules["svc_" + name] = m
    spec.loader.exec_module(m)
new, stmt = mods["new"], select(Picture.file_path).where(Picture.file_path.is_not(None))
key = new._match_key


def core_parts(s):
    for part in s.connection().execute(stmt).scalars().partitions(1000):
        yield from part


READS = {
    "coreyield": lambda s: s.connection().execute(stmt, execution_options={"yield_per": 1000}).scalars(),
    "coreparts": core_parts,
    "ormscalar": lambda s: s.scalars(stmt, execution_options={"yield_per": 1000}),
    "orm5000": lambda s: s.exec(stmt.execution_options(yield_per=5000)),
}


def scan(read):
    def f(s, plan):
        targets = dict.fromkeys(key(p.replace("\\", "/")) for _, p, _, _ in plan.removal_targets)
        respelled = {}
        for stored in read(s):
            k = key(stored.replace("\\", "/"))
            if k in targets:
                respelled.setdefault(k, []).append(stored)
        assert not respelled
        return {}
    return f


def nested(s, plan):
    targets = dict.fromkeys(key(p.replace("\\", "/")) for _, p, _, _ in plan.removal_targets)
    respelled = {}
    for part in s.connection().execute(stmt).scalars().partitions(1000):
        for stored in part:
            k = key(stored.replace("\\", "/"))
            if k in targets:
                respelled.setdefault(k, []).append(stored)
    assert not respelled
    return {}


scans = {n: m.other_spellings_in_session for n, m in mods.items() if not n.startswith("g")}
scans.update({n: scan(r) for n, r in READS.items()}, nested=nested)
collects = {n: m.collect_ghost_candidates_in_session for n, m in mods.items() if n.startswith("g")}
e = create_engine("sqlite:///" + os.path.join(tempfile.mkdtemp(), "x.db"))
SQLModel.metadata.create_all(e)
with e.begin() as c:
    c.execute(text("INSERT OR IGNORE INTO library (id) VALUES (1)"))
    for k in range(0, rows, 5000):
        c.execute(Picture.__table__.insert(), [dict(file_path=f"{'d' * 70}/pic{i:07d}.png", format="PNG", deleted=False, pixel_sha="%064x" % i, workflow_instance_hash="%064x" % i if i % 10 < 7 else None, workflow_structural_hash="%064x" % (i % 189) if i % 10 < 7 else None, comfyui_positive_prompt="p%d " % i * 60 if i % 10 < 7 else None) for i in range(k, k + 5000)])
rnd = random.Random(1)


def compare(what, funcs, args, rounds):
    took = {n: [] for n in funcs}
    with Session(e) as s:
        for r in range(rounds + 3):
            order = list(funcs)
            rnd.shuffle(order)
            for n in order:
                t = time.perf_counter()
                funcs[n](s, args)
                if r >= 3:
                    took[n].append((time.perf_counter() - t) * 1e3)
        peak = {}
        for n in funcs:
            tracemalloc.start()
            funcs[n](s, args)
            peak[n] = tracemalloc.get_traced_memory()[1] / 2**20
            tracemalloc.stop()
    base = next(iter(took))
    for n, v in took.items():
        diff = [b - x for b, x in zip(took[base], v)]
        boot = sorted(st.median(rnd.choices(diff, k=len(diff))) for _ in range(2000))
        print(f"ZZ {what} of {rows}: {n:9} {st.median(v):8.3f} ms  gain {st.median(diff):7.3f} [{boot[50]:.3f}, {boot[1949]:.3f}]  wins {sum(x > 0 for x in diff)}/{len(diff)}  peak {peak[n]:.2f} MiB")


compare("scan", scans, new.ScrapheapPurgePlan(removal_targets=[(None, f"{'d' * 70}/gone.png", False, None)]), rounds)
for k in (1, 200, rows // 2):
    compare(f"collect {k}", collects, list(range(1, k + 1)), rounds if k > 200 else rounds * 5)
