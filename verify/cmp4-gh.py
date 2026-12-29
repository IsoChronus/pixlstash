"""Differential fuzz: develop's and the branch's ledger functions on equal data."""

import importlib.util
import logging
import os
import random
import sqlite3
import sys
from datetime import datetime, timezone

from sqlalchemy import event, text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

import pixlstash.db_models  # noqa: F401
from pixlstash import database
from pixlstash.db_models import DeletedFileLog, Picture


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


base, new = _load("s_dev", "/tmp/sdev.py"), _load("s_new", "/tmp/snew.py")
base.collect_ghost_candidates_in_session = _load("g_dev", "/tmp/gdev.py").collect_ghost_candidates_in_session
new.collect_ghost_candidates_in_session = _load("g_new", "/tmp/gnew.py").collect_ghost_candidates_in_session
assert open("/tmp/sdev.py").read() != open("/tmp/snew.py").read()
logging.disable(logging.CRITICAL)


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 28, 1, 2, 3, 456789, tzinfo=tz)


base.datetime = Clock
new.datetime = Clock


def engine_():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    event.listen(
        engine,
        "connect",
        lambda c, _r: c.execute("PRAGMA foreign_keys=ON"),
    )
    SQLModel.metadata.create_all(engine)
    with engine.begin() as c:
        c.execute(text("INSERT OR IGNORE INTO library (id) VALUES (1)"))
    return engine


def dump(engine):
    with engine.connect() as c:
        return (
            c.execute(text("SELECT * FROM deleted_file_log ORDER BY id")).fetchall(),
            c.execute(
                text("SELECT id, file_path, deleted, source_picture_id FROM picture ORDER BY id")
            ).fetchall(),
            c.execute(
                text("SELECT * FROM sqlite_sequence WHERE name='deleted_file_log'")
            ).fetchall(),
        )



from dataclasses import asdict

def run(module, seed):
    rnd = random.Random(seed)
    n = rnd.choice([1, 7, 60, 999, 1000, 1001, 2000, 2600])
    base_names = [f"dir/{rnd.choice(['Bild', 'été', 'STRASSE', 'x'])}{i}.png" for i in range(max(1, n // 2))]
    def spell(p):
        f = rnd.choice([str, str, str.upper, str.lower, lambda q: q.replace("/", chr(92)), str.title])
        return f(p)
    engine = engine_()
    hashes = [f"wf{i}" for i in range(max(1, n // 3))]
    rows = []
    for i in range(n):
        dead = rnd.random() < 0.5
        rows.append(dict(
            file_path=spell(rnd.choice(base_names)) if rnd.random() < 0.97 else None,
            pixel_sha=rnd.choice([None, f"sha{i}"]), format="PNG", deleted=dead,
            deleted_at=datetime(2020, 1, 1, tzinfo=timezone.utc) if dead else None,
            workflow_instance_hash=rnd.choice([None, rnd.choice(hashes)]),
            workflow_structural_hash=rnd.choice([None, "s1", "s2"]),
            comfyui_positive_prompt=rnd.choice([None, f"prompt {i}"])))
    with Session(engine) as s:
        s.execute(Picture.__table__.insert(), rows); s.commit()
    ids = None if rnd.random() < 0.5 else [i for i in range(1, n + 1) if rnd.random() < 0.6]
    with Session(engine) as s:
        database._attach_session_hooks(s)
        planned, real = [], module.purge_rows_in_session
        def copied(session, pids, recs):
            planned.append([dict(r) for r in recs]); return real(session, pids, recs)
        module.purge_rows_in_session = copied
        plan, count, shas, skipped, ctx = module.plan_and_purge_in_session(s, ids, rnd.random() < 0.5, None)
        module.purge_rows_in_session = real
        if module is new: assert plan.log_records == []
        plan.log_records = planned
        out = (asdict(plan), count, shas, skipped, [asdict(c) for c in ctx.candidates], ctx.surviving_instance_hashes)
        left = s.in_transaction()
    d = dump(engine); engine.dispose()
    return out, d, left

big = spell_hits = cands = 0
for seed in range(int(sys.argv[1])):
    a, b = run(base, seed), run(new, seed)
    # One path can be in the plan twice, and its list then holds each spelling twice.
    # The reader takes the first that matches, so the order of first occurrences counts.
    for one in (a, b):
        one[0][0]["other_spellings"] = {k: list(dict.fromkeys(v)) for k, v in one[0][0]["other_spellings"].items()}
    assert a == b, seed
    big += a[0][1] > 1000; spell_hits += bool(a[0][0]["other_spellings"]); cands += len(a[0][4])
print("equal in", sys.argv[1], "purges; over 1,000 deleted in", big, "; other spellings in", spell_hits, "; candidates", cands)
