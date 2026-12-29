"""pytest plugin: which statements of the test suite get another plan from one index.

Use: PYTHONPATH=<folder of this file> PLANCHECK_INDEX=ix_name pytest -p plancheck ...

Records every distinct statement that names the index's table, with its values.
At the end it builds an empty vault from the models three times: without the
index, with it created last (as a migration does it) and with it created first,
and compares EXPLAIN QUERY PLAN. SQLite breaks ties between equal indexes by
the order of creation, and the app never runs ANALYZE, so an empty vault plans
like a full one.
"""

import json
import os
import re
import sqlite3
import tempfile

from sqlalchemy import event
from sqlalchemy.engine import Engine

INDEX = os.environ["PLANCHECK_INDEX"]
_seen = {}
_temp = {}
_faults = []
_skip = ("create", "drop", "alter", "pragma", "explain", "begin", "commit")


def _table():
    from sqlmodel import SQLModel

    import pixlstash.db_models  # noqa: F401 - fills the metadata

    for table in SQLModel.metadata.tables.values():
        for index in table.indexes:
            if index.name == INDEX:
                return table, index
    raise SystemExit(f"plancheck: no model declares {INDEX}")


def _plain(value):
    return value if isinstance(value, (int, float, str)) else None


@event.listens_for(Engine, "before_cursor_execute")
def _note(conn, cursor, statement, parameters, context, many):
    """Record one statement; a fault in here must not reach the app under test."""
    try:
        _record(statement, parameters, many)
    except Exception as exc:  # noqa: BLE001 - shown as PLANCHECK-RECORDER at the end
        _faults.append(f"{type(exc).__name__}: {exc} :: {statement[:200]}")


def _record(statement, parameters, many):
    low = statement.lstrip().lower()
    if low.startswith("create temp"):
        name = re.search(r"table\s+(?:if not exists\s+)?(?:temp\.)?[\"']?(\w+)", low)
        _temp[name[1]] = statement
        return
    if low.startswith(_skip) or statement in _seen:
        return
    first = parameters
    if many and parameters and isinstance(parameters[0], (tuple, list, dict)):
        # Several rows in ONE statement come as one flat tuple, also with `many`.
        first = parameters[0]
    if isinstance(first, dict):
        first = {k: _plain(v) for k, v in first.items()}
    else:
        first = [_plain(v) for v in first or ()]
    _seen[statement] = first


def _vaults(folder):
    """``{name: connection}`` of the three vaults."""
    from sqlalchemy import create_engine
    from sqlalchemy.schema import CreateIndex
    from sqlmodel import SQLModel

    table, index = _table()
    base = os.path.join(folder, "base.db")
    engine = create_engine(f"sqlite:///{base}")
    SQLModel.metadata.create_all(engine)
    engine.dispose()
    own = str(CreateIndex(index).compile(engine))
    out = {}
    for name in ("without", "last", "first"):
        con = sqlite3.connect(os.path.join(folder, f"{name}.db"))
        with sqlite3.connect(base) as src:
            src.backup(con)
        con.execute(f"DROP INDEX IF EXISTS {INDEX}")
        others = con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='index' AND"
            " tbl_name=? AND sql IS NOT NULL ORDER BY rowid",
            (table.name,),
        ).fetchall()
        if name == "first":
            for other, _sql in others:
                con.execute(f'DROP INDEX "{other}"')
            con.execute(own)
            for _other, sql in others:
                con.execute(sql)
        elif name == "last":
            con.execute(own)
        con.commit()
        out[name] = con
    return table.name, out


def _plan(cons, name, sql, params):
    for _ in range(60):
        try:
            rows = cons[name].execute("EXPLAIN QUERY PLAN " + sql, params)
            return [row[3] for row in rows]
        except sqlite3.OperationalError as exc:
            text = str(exc)
            missing = re.match(r"no such function: (\w+)", text)
            if missing:
                for con in cons.values():
                    con.create_function(missing[1], -1, lambda *a: None, deterministic=True)
                continue
            missing = re.match(r"no such table: (?:temp\.)?(\w+)", text)
            if missing and missing[1].lower() in _temp:
                made = _temp[missing[1].lower()]
                # A table filled by its own SELECT: only its columns matter.
                for con in cons.values():
                    con.execute(made, [None] * made.count("?"))
                continue
            raise
    raise RuntimeError("gave up")


def _short(sql):
    sql = re.sub(r"\s+", " ", sql)
    where = sql.find("WHERE")
    return sql if len(sql) < 700 else sql[:200] + " … " + sql[where:][:500]


def pytest_sessionfinish(session):
    with tempfile.TemporaryDirectory() as folder:
        table, cons = _vaults(folder)
        word = re.compile(rf"\b{table}\b", re.IGNORECASE)
        forms, errors, changed = set(), {}, []
        same = uses = 0
        for sql, params in list(_seen.items()):
            if not word.search(sql):
                continue
            form = re.sub(r"\(\?(?:, ?\?)+\)", "(?..)", sql)
            form = re.sub(r"\b(\w*?)_\d+\b", r"\1_N", form)
            if form in forms:
                continue
            forms.add(form)
            try:
                plans = {name: _plan(cons, name, sql, params) for name in cons}
            except Exception as exc:  # noqa: BLE001 - counted and shown below
                key = str(exc)[:90]
                errors.setdefault(key, []).append(_short(sql)[:200])
                continue
            uses += any(INDEX in step for step in plans["last"] + plans["first"])
            if plans["without"] == plans["last"] == plans["first"]:
                same += 1
            else:
                changed.append((_short(sql), plans))
        for con in cons.values():
            con.close()
    lines = [
        f"PLANCHECK {INDEX} statements={len(forms)} same={same} changed={len(changed)}"
        f" use_it={uses} not_planned={sum(map(len, errors.values()))}"
        f" sqlite={sqlite3.sqlite_version}"
    ]
    lines += [f"PLANCHECK-RECORDER {fault}" for fault in dict.fromkeys(_faults)]
    for key, which in errors.items():
        lines.append(f"PLANCHECK-ERROR {len(which)}x {key} :: {which[0]}")
    for sql, plans in changed:
        lines.append(f"PLANCHECK-CHANGED {sql}")
        for name, plan in plans.items():
            lines.append(f"PLANCHECK-PLAN   {name}: {json.dumps(plan)[:600]}")
    out = os.environ.get("PLANCHECK_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
