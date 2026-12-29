"""one.py ROWS ROUNDS name=file...: time of the scan for other spellings when ONE picture is deleted.

All versions run in one process, in turn, on the same database file. Prints the median of each and, against the
first version, the median of the paired differences with a 95 % bootstrap interval, and the wins.
"""
import importlib.util, logging, os, random, statistics as st, sys, tempfile, time

from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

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
e = create_engine("sqlite:///" + os.path.join(tempfile.mkdtemp(), "x.db"))
SQLModel.metadata.create_all(e)
with e.begin() as c:
    c.execute(text("INSERT OR IGNORE INTO library (id) VALUES (1)"))
    for k in range(0, rows, 5000):
        c.execute(Picture.__table__.insert(), [dict(file_path=f"{'d' * 70}/pic{i:07d}.png", format="PNG", deleted=False) for i in range(k, k + 5000)])
rnd, took = random.Random(1), {n: [] for n in mods}
with Session(e) as s:
    for r in range(rounds + 3):
        order = list(mods)
        rnd.shuffle(order)
        for n in order:
            plan = mods[n].ScrapheapPurgePlan(removal_targets=[(None, f"{'d' * 70}/gone.png", False, None)])
            t = time.perf_counter()
            found = mods[n].other_spellings_in_session(s, plan)
            d = (time.perf_counter() - t) * 1e3
            assert found == {}
            if r >= 3:
                took[n].append(d)
base = next(iter(mods))
for n, v in took.items():
    diff = [b - x for b, x in zip(took[base], v)]
    boot = sorted(st.median(rnd.choices(diff, k=len(diff))) for _ in range(4000))
    print(f"ZZ one {rows} rows: {n:5} {st.median(v):8.2f} ms  gain over {base} {st.median(diff):7.2f} [{boot[100]:.2f}, {boot[3899]:.2f}]  wins {sum(x > 0 for x in diff)}/{len(diff)}")
