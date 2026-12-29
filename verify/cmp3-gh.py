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


def scenario(seed):
    rnd = random.Random(seed + 1000)
    n = rnd.choice([1, 2, 3, 5, 12, 40, 80])
    pool = [f"p{i}.png" for i in range(rnd.choice([1, 3, n, 2 * n]))]
    before = [
        (rnd.choice(pool), rnd.choice([None, "old"]), rnd.random() < 0.5)
        for _ in range(rnd.choice([0, 1, n // 2, 2 * n]))
    ]
    pics = [
        (
            rnd.choice(pool) if rnd.random() < 0.95 else None,
            rnd.choice([None, f"sha{i}"]),
            rnd.random() < 0.85,
        )
        for i in range(n)
    ]
    return rnd, before, pics


def run(module, seed, mode):
    rnd, before, pics = scenario(seed)
    engine = engine_()
    with Session(engine) as s:
        s.add_all(
            DeletedFileLog(
                path_sha=DeletedFileLog.hash_path(p),
                pixel_sha=x,
                deleted_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
                file_removed=f,
            )
            for p, x, f in before
        )
        objs = [
            Picture(
                file_path=p,
                pixel_sha=x,
                format="PNG",
                deleted=d,
                deleted_at=datetime(2020, 1, 1, tzinfo=timezone.utc) if d else None,
            )
            for p, x, d in pics
        ]
        s.add_all(objs)
        s.commit()
        ids = [o.id for o in objs]
        for o in objs:
            if rnd.random() < 0.1:
                o.source_picture_id = rnd.choice(ids)
        s.commit()
    asked = [i for i in ids if rnd.random() < 0.9]
    if rnd.random() < 0.3 and asked:
        asked += rnd.choices(asked, k=3)
    if rnd.random() < 0.2:
        asked.append(10**9)
    recs = []
    for i in asked:
        if i > len(pics):
            continue
        p, x, _ = pics[i - 1]
        r = {
            "picture_id": i if rnd.random() < 0.98 else None,
            "path_sha": DeletedFileLog.hash_path(p) if p else None,
            "pixel_sha": x,
        }
        if mode == "odd":
            if rnd.random() < 0.7:
                r["file_removed"] = rnd.random() < 0.6
        else:
            r["file_removed"] = True
        recs.append(r)
    out = []
    seen = []
    event.listen(
        engine, "before_cursor_execute", lambda *_a: seen.append(_a[2].split()[0])
    )
    with Session(engine) as s:
        database._attach_session_hooks(s)
        if mode == "abort":
            # The guarded DELETE spares a row the re-check blessed.
            orig = module.existing_picture_ids_in_session
            module.existing_picture_ids_in_session = lambda _s, i: set(list(i)[:1])
            try:
                out.append(module.purge_rows_in_session(s, asked, list(recs)))
            finally:
                module.existing_picture_ids_in_session = orig
        else:
            out.append(module.purge_rows_in_session(s, asked, list(recs)))
    owned = out[0][1]
    out.append(dump(engine))
    # The second step, in a session of its own as the writer does it.
    bad = [r["path_sha"] for r in recs if r["path_sha"] and rnd.random() < 0.5]
    bad += [DeletedFileLog.hash_path("never-seen.png")]
    rnd.shuffle(bad)
    with Session(engine) as s:
        database._attach_session_hooks(s)
        out.append(module.mark_files_kept_in_session(s, bad, owned))
    out.append(dump(engine))
    engine.dispose()
    return out, len(seen)


print("sqlite", sqlite3.sqlite_version)
runs = 0
worse = []
for mode in ("app", "odd", "abort"):
    for seed in range(int(sys.argv[1])):
        a, na = run(base, seed, mode)
        new._LEDGER_GROUP = (200, 3, 7)[seed % 3]
        b, nb = run(new, seed, mode)
        assert a == b, (mode, seed)
        runs += 1
        if nb > na:
            worse.append((mode, seed, na, nb))
print("equal in", runs, "scenarios; more statements than develop in", len(worse), worse[:10])
