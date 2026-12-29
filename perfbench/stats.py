"""Paired statistics, the same as in the 2026-12-22 study."""
import math, statistics as st


def interval(d):
    """Order-statistic interval of the median paired difference: (low, high, coverage %)."""
    n = len(d); d = sorted(d); k = 0
    for j in range(1, n // 2 + 1):
        if 1 - 2 * sum(math.comb(n, i) for i in range(j)) / 2**n >= .95: k = j
    return (d[k - 1], d[n - k], 100 * (1 - 2 * sum(math.comb(n, i) for i in range(k)) / 2**n)) if k else (d[0], d[-1], 100 * (1 - 2 / 2**n))


def judge(m, a, b):
    """Judge one metric (lower is better). a = base runs, b = PR runs, paired by block.

    claim: real only if the whole interval of (base - PR) is above zero, at least 90 % of
           the blocks go the same way, and the median gain reaches `need` (ratio) and `floor`.
    guard: broken if the median is worse by more than 10 % and more than `floor`, and the
           interval lies on the worse side of zero; unclear if only its worst end is that bad.
    """
    d = [x - y for x, y in zip(a, b)]; lo, hi, cov = interval(d)
    ma, mb = st.median(a), st.median(b); wins = sum(x > 0 for x in d); n = len(d)
    floor, need, limit = m.get("floor", 0), m.get("need", 1.1), m.get("limit", 1.10)
    r = dict(base=ma, pr=mb, base_range=[min(a), max(a)], pr_range=[min(b), max(b)], gain=st.median(d), interval=[lo, hi], coverage=round(cov, 1),
             wins=f"{wins}/{n}", ratio=ma / mb if mb else (1.0 if not ma else math.inf))
    if m.get("role", "guard") == "claim":
        ok = lo > 0 and wins >= math.ceil(.9 * n)
        r["verdict"] = "real" if ok and r["ratio"] >= need and r["gain"] >= floor else "small" if ok else "SLOWER" if hi < 0 and -r["gain"] > floor and mb > ma * limit else "not shown"
    else:
        worse = mb - ma > floor and mb > ma * limit
        r["verdict"] = "WORSE" if worse and hi < 0 else "unclear" if -lo > floor and -lo > ma * (limit - 1) else "fine"
    return r
