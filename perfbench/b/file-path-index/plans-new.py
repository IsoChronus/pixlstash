"""usage: plans-new.py plain|analyze   Plans of the statements the CHANGED code sends: B (index) against A (no index),
and against what develop's code sends on A."""
import json, os, sys, time
W = os.path.expanduser("~/.cache/pixlstash-work/fpi"); sys.path.insert(0, f"{W}/new"); mode = sys.argv[1]
import logging; logging.disable(logging.CRITICAL)
import pixlstash.server
from pixlstash.database import create_configured_engine
S = json.load(open(f"{W}/seen-new.json")); OLD = {x[0] for x in json.load(open(f"{W}/seen.json"))}; fix = lambda v: bytes.fromhex(v["b"]) if isinstance(v, dict) and "b" in v else v
C = {a: create_configured_engine(f"{W}/{a}/vault.db").raw_connection().cursor() for a in "AB"}; t0 = time.time()
import re
for t in sorted({t for x in S for t in re.findall(r"_pixlstash_\w+", x[0])}):
    for c in C.values(): c.execute(f"CREATE TEMP TABLE {t} (id INTEGER PRIMARY KEY)"); c.executemany(f"INSERT INTO {t} (id) VALUES (?)", [(i,) for i in range(1, 3000)])
if mode == "analyze":
    for c in C.values(): c.execute("ANALYZE main")
    print("analyzed", round(time.time() - t0), "s", flush=True)
n = plus = plusdiff = differ = err = new_text = 0; used = []
for sql, label, params in S:
    if not sql.lstrip().upper().startswith(("SELECT", "WITH")): continue
    n += 1; p = {k: fix(v) for k, v in params.items()} if isinstance(params, dict) else [fix(v) for v in params]
    old = sql.replace("(+ picture.file_path)", "picture.file_path"); new_text += old not in OLD
    pl = lambda a, q: [r[3] for r in C[a].execute("EXPLAIN QUERY PLAN " + q, p).fetchall()]
    try: A, B, D = pl("A", sql), pl("B", sql), pl("A", old)
    except Exception as e: err += 1; print("ERR", repr(e)[:90], label[:60]); continue
    if old != sql: plus += 1; plusdiff += D != B
    if any("ix_picture_file_path_deleted" in x for x in B): used.append(label[:100])
    if A != B or D != B:
        T = {"A": [], "B": []}
        for r in range(6):
            for a in ("AB" if r % 2 else "BA"): t = time.perf_counter(); C[a].execute(old if a == "A" else sql, p).fetchall(); T[a].append((time.perf_counter() - t) * 1e3)
        print("ms dev %.1f now %.1f" % (sorted(T["A"][1:])[2], sorted(T["B"][1:])[2]), end=" ")
        differ += 1; print(label[:110], "\n   dev ", [x for x in D if x not in B], "\n   now ", [x for x in B if x not in D], flush=True)
print(mode, "| statements", n, "| not in the old recording", new_text, "| with the folder filter", plus, "of them differ", plusdiff, "| differ", differ, "| use the new index", used, "| errors", err, "|", round(time.time() - t0), "s", flush=True)
for c in C.values(): print("open transaction", c.connection.in_transaction); c.execute("ROLLBACK")
