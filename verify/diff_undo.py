import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
n = same = 0; kinds = {}
for x, y in zip(a["log"], b["log"]):
    n += 1
    if x[5] != y[5]: kinds["start differs (after an earlier difference)"] = kinds.get("start differs (after an earlier difference)", 0) + 1; continue
    if x[2:5] == y[2:5]: same += 1; continue
    d = {p: (x[3].get(p), y[3].get(p)) for p in set(x[3]) | set(y[3]) if x[3].get(p) != y[3].get(p)}
    only_r = all((v or "render").startswith("render") for t in d.values() for v in t)
    k = ("err " if x[2] != y[2] else "") + ("rows " if x[4] != y[4] else "") + ("renders only" if only_r else "FILES")
    kinds[k] = kinds.get(k, 0) + 1
    if kinds[k] <= 3: print(k, x[0], x[1], "err", x[2], y[2], "\n   dev/branch", d, "\n   pre", x[5], "\n   rows", x[4], y[4])
print("steps", n, "same", same, kinds)
