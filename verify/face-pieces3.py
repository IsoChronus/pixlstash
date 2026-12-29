"""Time and memory of the face scoring for several piece sizes, against develop.
Usage: face-pieces3.py idle|busy DEV.py NEW.py [SECONDS per size] [LARGEST size]"""
import importlib.util, statistics as st, sys, threading, time, tracemalloc
import numpy as np

mode, dev_path, new_path = sys.argv[1:4]
budget = float(sys.argv[4]) if len(sys.argv) > 4 else 8
largest = int(sys.argv[5]) if len(sys.argv) > 5 else 60000
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
dev, new = load("face_dev", dev_path), load("face_new", new_path)
rng = np.random.default_rng(5)
query = [rng.normal(size=512).astype(np.float32) for _ in range(3)]
def develop(rows): return dev._score_best_faces(query, [(p, [(f, np.frombuffer(b, np.float32)) for f, b in faces]) for p, faces in rows], "max")
def pieces(n):
    def run(rows):
        new._NORM_ROWS = n
        return new._score_best_faces(query, rows, "max")
    return run
arms = {"develop": develop, "64": pieces(64), "256": pieces(256), "1024": pieces(1024), "4096": pieces(4096)}
def interval(d):
    b = np.median(np.asarray(d)[rng.integers(0, len(d), (2000, len(d)))], axis=1)
    return f"{np.median(d):8.3f} [{np.quantile(b, .025):.3f}, {np.quantile(b, .975):.3f}]"
stop = False
def spin():
    x = 0
    while not stop: x += 1
if mode == "busy": threading.Thread(target=spin, daemon=True).start()
print(mode, "ms: median per arm; then each arm minus develop (paired, 95 % interval, negative is faster); then minus 1024", flush=True)
for n in (n for n in (50, 200, 500, 2000, 5000, 20000, 60000) if n <= largest):
    vec = rng.normal(size=(n, 512)).astype(np.float32)
    rows = [(i, [(i, v.tobytes())]) for i, v in enumerate(vec)]; del vec
    want = develop(rows)
    for k, f in arms.items():
        got = f(rows)
        assert got[0] == want[0] and got[2] == want[2] and (got[1] == want[1]).all() and (got[3] == want[3]).all(), k
    out = {k: [] for k in arms}; end = time.perf_counter() + budget
    while len(out["64"]) < 8 or (time.perf_counter() < end and len(out["64"]) < 400):
        for k in rng.permutation(list(arms)):
            a = time.perf_counter(); arms[k](rows); out[k].append((time.perf_counter() - a) * 1e3)
    print(f"{n} faces, {len(out['64'])} rounds:", {k: round(st.median(v), 2) for k, v in out.items()})
    for k in arms:
        if k != "develop": print(f"   {k:>5}  - develop {interval(np.subtract(out[k], out['develop']))}   - 1024 {interval(np.subtract(out[k], out['1024'])) if k != '1024' else ''}", flush=True)
stop = True
if mode == "idle":
    for n in (n for n in (50, 200, 500, 2000, 5000, 20000) if n <= largest):
        rows = [(i, [(i, v.tobytes())]) for i, v in enumerate(rng.normal(size=(n, 512)).astype(np.float32))]
        peak = {}
        for k, f in arms.items():
            f(rows); tracemalloc.start(); f(rows); peak[k] = round(tracemalloc.get_traced_memory()[1] / 2**20, 2); tracemalloc.stop()
        print("peak MiB", n, peak, flush=True)
