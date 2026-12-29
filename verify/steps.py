"""Steps of the first opening, both versions taken in turns, one process."""
import sys, time
import numpy as np
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import pdist
print(open("/proc/cpuinfo").read().split("model name")[1].split("\n")[0], np.__version__)
r = np.random.default_rng(3)
def unit(v):
    a = np.asarray(v, dtype=np.float64)
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-8)
def key(vs):
    k = hash(0.45)
    for i, v in enumerate(vs):
        k = hash((k, i, hash(v.tobytes())))
    return k
for n, tries in ((100, 60), (500, 25), (1000, 11), (1500, 7), (3000, 5)):
    c = r.normal(size=(6, 512)); m = c[r.integers(0, 6, n)] + r.normal(size=(n, 512)) * 0.9
    vs = [row.astype(np.float32) for row in m]
    u = unit(vs)
    steps = {
      "unit": lambda: unit(vs), "key": lambda: key(vs),
      "pd_cos": lambda: pdist(u, "cosine"), "pd_sq": lambda: pdist(u, "sqeuclidean"),
      "ln_cos": lambda: fcluster(linkage(u, method="average", metric="cosine"), t=0.5, criterion="distance"),
      "ln_sq": lambda: fcluster(linkage(u, method="average", metric="sqeuclidean"), t=1.0, criterion="distance"),
    }
    got = {k: [] for k in steps}
    for t in range(tries):
        for k in (list(steps) if t % 2 else list(steps)[::-1]):
            s = time.perf_counter(); steps[k](); got[k].append((time.perf_counter() - s) * 1e3)
    print(n, "  ".join(f"{k} {np.median(v):.2f}({min(v):.2f})" for k, v in got.items()), flush=True)
