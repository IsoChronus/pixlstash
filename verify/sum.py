"""sum.py FILE KEYS: per case the peak of each version, and the difference to dev in KB per repeat."""
import json, sys, statistics as st
rows = [json.loads(l) for l in open(sys.argv[1]) if l.startswith("{")]
skip = {"v", "peak", "now", "stat", "lstat", "resolve", "hash", "statements", "scans"}
by = {}
for r in rows: by.setdefault(json.dumps({k: v for k, v in r.items() if k not in skip}), {}).setdefault(r["v"], []).append(r)
for c, vs in by.items():
    print("MEM", c.replace('"', ""))
    d = st.mean(x["peak"] for x in vs["dev"]) if "dev" in vs else 0
    for v, xs in vs.items():
        p = [x["peak"] / 1e3 for x in xs]
        print("MEM", f"   {v:4} n={len(p)} KB {min(p):.1f}..{max(p):.1f} mean {st.mean(p):.1f} vs dev {st.mean(p) - d / 1e3:+.1f}", {k: sorted({x[k] for x in xs}) for k in ("stat", "lstat", "resolve", "statements", "scans", "hash") if k in xs[0]})
