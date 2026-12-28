"""usage: tim.py plain|analyze small|middle|big   Time the statements whose plan differs, with the folder set to one size."""
import json, os, re, statistics as st, sys, time
W = os.path.expanduser("~/.cache/pixlstash-work/fpi"); sys.path.insert(0, f"{W}/dev"); mode, size = sys.argv[1:3]
import logging; logging.disable(logging.CRITICAL)
import pixlstash.server
from pixlstash.database import create_configured_engine
S = json.load(open(f"{W}/seen.json")); D = json.load(open(f"{W}/diff-{mode}.json"))
def fix(v):
    if isinstance(v, dict) and "b" in v: return bytes.fromhex(v["b"])
    return re.sub(r"^(/home/me/pictures/)(small|middle|big)", r"\g<1>" + size, v) if isinstance(v, str) else v
C = {a: create_configured_engine(f"{W}/{a}/vault.db").raw_connection().cursor() for a in "AB"}; t0 = time.time()
if mode == "analyze":
    for c in C.values(): c.execute("BEGIN"); c.execute("ANALYZE")
for i in D:
    if time.time() - t0 > 80: print("CUT at", i); break
    sql, label, params = S[i]; p = {k: fix(v) for k, v in params.items()} if isinstance(params, dict) else [fix(v) for v in params]
    T = {"A": [], "B": []}; n = 0
    for r in range(4):
        for a in ("AB" if r % 2 else "BA"):
            t = time.perf_counter(); rows = C[a].execute(sql, p).fetchall(); T[a].append((time.perf_counter() - t) * 1e3); n = len(rows)
    a, b = st.median(T["A"][1:]), st.median(T["B"][1:]); short = re.sub(r"fields=grid&grid_lite=true&|stack_leaders_only=true&?|offset=0&batch_limit=200|&?file_path_prefix=[^&]*", "", label)
    print(f"{b - a:+9.1f} {a:8.1f} {b:8.1f} {n:6} {i:4} {short[:80]}{'  /**' if '**' in label else ''}", flush=True)
