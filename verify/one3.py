"""one3.py ROUNDS new=FILE old=FILE: the lookup of ledger rows by path, alone, with and without ANALYZE.

``old`` sorts by the id, ``new`` by the path and the id. Both run in one process, in turn, on one database file.
Half of the looked-up paths are in the ledger. Every answer is compared.
"""
import hashlib, importlib.util, logging, os, random, statistics as st, sys, tempfile, time
from datetime import datetime, timezone

from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

import pixlstash.db_models  # noqa: F401
from pixlstash.db_models import DeletedFileLog

logging.disable(logging.CRITICAL)
rounds, mods = int(sys.argv[1]), {}
for a in sys.argv[2:]:
    name, path = a.split("=")
    spec = importlib.util.spec_from_file_location("svc_" + name, path)
    mods[name] = m = importlib.util.module_from_spec(spec)
    sys.modules["svc_" + name] = m
    spec.loader.exec_module(m)
rnd = random.Random(1)
sha = lambda i: hashlib.sha256(b"%d" % i).hexdigest()
for ledger in (100, 5000, 100000):
    e = create_engine("sqlite:///" + os.path.join(tempfile.mkdtemp(), "x.db"))
    SQLModel.metadata.create_all(e)
    with e.begin() as c:
        for k in range(0, ledger, 5000):
            c.execute(DeletedFileLog.__table__.insert(), [
                dict(path_sha=sha(i), pixel_sha=sha(i + 10**9), file_removed=bool(i % 3), deleted_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
                for i in range(k, min(ledger, k + 5000))])
    for analyzed in (False, True):
        if analyzed:
            with e.begin() as c:
                c.execute(text("ANALYZE"))
            e.dispose()
        with Session(e) as s:
            for group in (1, 20, 200):
                took = {n: [] for n in mods}
                for r in range(rounds + 5):
                    paths = [sha(rnd.randrange(ledger) + (10**7 if k % 2 else 0)) for k in range(group)]
                    order, answers = list(mods), []
                    rnd.shuffle(order)
                    for n in order:
                        t = time.perf_counter()
                        got = mods[n]._ledger_rows_by_path(s, paths)
                        if r >= 5:
                            took[n].append((time.perf_counter() - t) * 1e3)
                        answers.append(got)
                    assert answers[0] == answers[1]
                diff = [b - x for b, x in zip(took["old"], took["new"])]
                boot = sorted(st.median(rnd.choices(diff, k=len(diff))) for _ in range(2000))
                print(f"ZZ ledger {ledger:6} analyzed {analyzed!s:5} group {group:3}: old {st.median(took['old']):7.3f}  new "
                      f"{st.median(took['new']):7.3f} ms  gain {st.median(diff):7.4f} [{boot[50]:.4f}, {boot[1949]:.4f}]  "
                      f"wins {sum(x > 0 for x in diff)}/{len(diff)}", flush=True)
