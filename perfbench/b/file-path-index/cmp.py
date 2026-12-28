"""Plan of every recorded statement on A (no index) and B (index), without and with ANALYZE; time those that differ."""
import json, os, statistics as st, sys, time
W = os.path.expanduser("~/.cache/pixlstash-work/fpi"); sys.path.insert(0, f"{W}/dev")
import logging; logging.disable(logging.CRITICAL)
import pixlstash.server
from pixlstash.database import create_configured_engine
S = json.load(open(f"{W}/seen.json")); fix = lambda v: bytes.fromhex(v["b"]) if isinstance(v, dict) and "b" in v else v
for mode in ("no statistics", "after ANALYZE"):
    E = {a: create_configured_engine(f"{W}/{a}/vault.db") for a in "AB"}; C = {a: E[a].raw_connection() for a in "AB"}
    for c in C.values():
        if mode != "no statistics": c.execute("ANALYZE") if hasattr(c, "execute") else c.cursor().execute("ANALYZE")
    diff = err = used = 0
    for sql, label, params in S:
        if not sql.lstrip().upper().startswith(("SELECT", "WITH")): continue
        p = {k: fix(v) for k, v in params.items()} if isinstance(params, dict) else [fix(v) for v in params]
        try: plan = {a: [r[3] for r in C[a].cursor().execute("EXPLAIN QUERY PLAN " + sql, p).fetchall()] for a in "AB"}
        except Exception as e: err += 1; print("ERR", repr(e)[:90], label[:60]); continue
        used += any("ix_picture_file_path_deleted" in x for x in plan["B"])
        if plan["A"] == plan["B"]: continue
        diff += 1; T = {"A": [], "B": []}
        for r in range(7):
            for a in ("AB" if r % 2 else "BA"):
                t = time.perf_counter(); C[a].cursor().execute(sql, p).fetchall(); T[a].append((time.perf_counter() - t) * 1e3)
        print(f"[{mode}] {label[:110]}\n   A {st.median(T['A'][1:]):8.2f} ms {[x for x in plan['A'] if x not in plan['B']]}\n   B {st.median(T['B'][1:]):8.2f} ms {[x for x in plan['B'] if x not in plan['A']]}")
    print(mode, "| statements", len(S), "| plans that differ", diff, "| use the new index", used, "| errors", err)
    for a in "AB": C[a].rollback(); C[a].close(); E[a].dispose()
