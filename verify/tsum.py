"""tsum.py FILE: CPU and wall time per case. One line of the file per run, "round" is the process pair. develop minus the version, paired by round."""
import json, statistics as st, sys
T = {2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 11: 2.20, 13: 2.16, 15: 2.13, 19: 2.09}
by = {}
for l in open(sys.argv[1]):
    if l.startswith("{"):
        r = json.loads(l)
        for m in ("cpu", "ms"): by.setdefault((json.dumps(r["case"]), m), {}).setdefault(r["v"], {}).setdefault(r["round"], []).append(r[m])
for (case, m), vs in by.items():
    med = {v: {k: st.median(x) for k, x in rs.items()} for v, rs in vs.items()}
    for v in med:
        line = f"TIME {case.replace(chr(34), '')} {m:3} {v:4} {st.median(med[v].values()):8.1f} ms"
        if v != "dev":
            d = [med["dev"][k] - med[v][k] for k in med[v]]; n = len(d); t = T.get(n - 1, 2.1)
            e = t * st.stdev(d) / n ** 0.5 if n > 1 else 0
            line += f"  better in {sum(x > 0 for x in d)}/{n}, develop minus this {st.mean(d):+.2f} [{st.mean(d) - e:+.2f}, {st.mean(d) + e:+.2f}] = {100 * st.mean(d) / st.mean(med['dev'].values()):+.1f} %"
        print(line)
