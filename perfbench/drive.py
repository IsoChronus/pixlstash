"""Run benches: every arm once per block, in random order, each in a fresh process.

usage: drive.py [--pairs 10] [--case NAME] [--aa] [--smoke] [--out DIR] ID...
ID is a file in b/ (f326 for fork PR 326, u4846 for upstream PR 4846).
--smoke is one pair at the smallest case, to test a bench; its numbers mean nothing.
--aa adds a second copy of the base arm to every block, to show the noise of the harness.
A bench file defines CLAIM (the PR's own words), CASES {name: {fixture sizes and own settings}},
METRICS {name: {role: claim|guard, unit, need, floor}} and run(ctx) -> {metric: value, "_check": answer}.
Optional: BASE (the arm to compare with, default develop), WRITES (each run gets its own library
copy), LIBRARY=False (no library), FRONTEND=True (built pages), seed(db, rng, case), prepare(ctx).
"""
import argparse, contextlib, fcntl, hashlib, importlib.util, json, os, random, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import arms, fixture, stats

ap = argparse.ArgumentParser()
ap.add_argument("ids", nargs="+"); ap.add_argument("--pairs", type=int); ap.add_argument("--case", action="append")
ap.add_argument("--aa", action="store_true"); ap.add_argument("--smoke", action="store_true"); ap.add_argument("--out", default=os.path.join(arms.WORK, "out"))
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
os.makedirs(arms.WORK, exist_ok=True); LIVE = f"{arms.WORK}/live"  # the one path every library is opened at
lock = open(f"{arms.WORK}/lock", "w"); fcntl.flock(lock, fcntl.LOCK_EX)  # one driver at a time
FIX = ("pictures", "tags", "preds", "pairs", "faces", "sets", "projects", "embeddings", "hashes")


def load(i):
    s = importlib.util.spec_from_file_location("b_" + i, f"{HERE}/b/{i}.py"); m = importlib.util.module_from_spec(s); sys.path.insert(0, f"{HERE}/b"); s.loader.exec_module(m); return m


def cp(src, dst):
    shutil.rmtree(dst, ignore_errors=True); os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run(["cp", "-r", "--reflink=auto", src, dst], check=True)


@contextlib.contextmanager
def at(folder, copy=False):
    """Put the library of *folder* (or a copy of it) at LIVE for one run."""
    shutil.rmtree(LIVE, ignore_errors=True)
    if copy: cp(folder, LIVE)
    else: os.rename(folder, LIVE)
    try: yield
    finally:
        if not copy: os.rename(LIVE, folder)


def warm(path):
    for d, _, fs in os.walk(path):
        for f in fs:
            with open(os.path.join(d, f), "rb") as h:
                while h.read(1 << 22): pass


def child(mode, arm, lib, i, case, *more, timeout=1800):
    code = os.path.join(arms.WORK, "arms", arm)
    env = {**os.environ, "PYTHONPATH": code, "PYTHONDONTWRITEBYTECODE": "1", "PB_HOME": os.environ.get("HOME", "/")}
    r = subprocess.run([sys.executable, f"{HERE}/one.py", mode, code, lib, i, case, *more], env=env, cwd=code, text=True, capture_output=True, timeout=timeout)
    if r.returncode: raise RuntimeError(f"{i}/{case}/{arm} {mode}\n{r.stdout[-2000:]}\n{r.stderr[-6000:]}")


def bench(i):
    b = load(i); base = getattr(b, "BASE", "develop"); fe = getattr(b, "FRONTEND", False); lib = getattr(b, "LIBRARY", True)
    print(f"\n##### {i}: {b.CLAIM}", flush=True)
    info = [arms.build(x, fe) for x in dict.fromkeys(("develop", base, i))]
    print("   measured: " + ", ".join(f"{x['arm']} {x['head'][:9]}" for x in info), flush=True)
    res = dict(id=i, claim=b.CLAIM, base=base, arms=info, cases={})
    names = a.case or list(b.CASES)
    for case in names[:1] if a.smoke else names:
        c = b.CASES[case]; pairs = 1 if a.smoke else a.pairs or c.get("runs", 10)
        W = f"{arms.WORK}/run/{i}-{case}"; shutil.rmtree(W, ignore_errors=True); os.makedirs(W)
        if lib:
            opts = {k: c[k] for k in FIX if k in c}
            src = open(f"{HERE}/b/{i}.py").read() if hasattr(b, "seed") else ""
            key = hashlib.sha256((json.dumps([opts, c if src else 0], sort_keys=True) + src + open(f"{HERE}/fixture.py").read()).encode()).hexdigest()[:12]
            fx = f"{arms.WORK}/fixtures/{opts.get('pictures')}-{key}"
            fixture.build(fx, LIVE, f"{arms.WORK}/arms/develop", **opts, seed=(lambda db, rng: b.seed(db, rng, c)) if hasattr(b, "seed") else None)
        for arm in (base, i):
            if lib: cp(fx, f"{W}/{arm}")
            else: os.makedirs(f"{W}/{arm}/lib")
            with at(f"{W}/{arm}"): child("--open", arm, f"{LIVE}/lib", i, case)
        order, raw = [base, i] + (["aa"] if a.aa else []), {base: [], i: [], "aa": []}
        rnd = random.Random(f"{i}{case}")
        for n in range(pairs):
            rnd.shuffle(order)
            for arm in order:
                real = base if arm == "aa" else arm
                with at(f"{W}/{real}", copy=getattr(b, "WRITES", False)):
                    warm(f"{LIVE}/lib"); t, load0 = time.monotonic(), os.getloadavg()[0]
                    child("--run", real, f"{LIVE}/lib", i, case, f"{W}/r.json")
                r = json.load(open(f"{W}/r.json")); r.update(block=n, load=load0, seconds=round(time.monotonic() - t, 1)); raw[arm].append(r)
        checks = {json.dumps(r["check"], sort_keys=True) for x in raw.values() for r in x}
        out = dict(pairs=pairs, same_answer=len(checks) == 1, metrics={}, raw={k: v for k, v in raw.items() if v}, case=c)
        if len(checks) > 1: out["answers"] = {k: list(dict.fromkeys(json.dumps(r["check"], sort_keys=True)[:600] for r in v)) for k, v in raw.items() if v}
        for m, spec in b.METRICS.items():
            if m not in raw[base][0]["m"]: continue
            x, y = [r["m"][m] for r in raw[base]], [r["m"][m] for r in raw[i]]
            j = {**{k: spec[k] for k in ("role", "unit", "need", "floor") if k in spec}, **stats.judge(spec, x, y)}
            if a.aa: z = [r["m"][m] for r in raw["aa"]]; j["aa"] = stats.judge({**spec, "role": "guard"}, x, z)
            out["metrics"][m] = j
            print(f"{case:>8} {m:<26} {j.get('role', 'guard'):<5} base {j['base']:>10.3f}  pr {j['pr']:>10.3f} {spec.get('unit', 'ms'):<5} x{j['ratio']:<7.2f} wins {j['wins']:<6} gain {j['gain']:.3f} [{j['interval'][0]:.3f}, {j['interval'][1]:.3f}]  {j['verdict']}" + (f"   (same code: x{j['aa']['ratio']:.2f} {j['aa']['verdict']})" if a.aa else ""), flush=True)
        print(f"{case:>8} same answer: {out['same_answer']}" + ("" if out["same_answer"] else f"  {out['answers']}"), flush=True)
        # Every single value, so that the judgement can be recomputed from the job log alone.
        print("RAW " + json.dumps({"id": i, "case": case, "arms": {k: [{"block": r["block"], "load": round(r["load"], 2), **r["m"]} for r in v] for k, v in raw.items() if v}}), flush=True)
        res["cases"][case] = out; shutil.rmtree(W, ignore_errors=True)
        json.dump(res, open(f"{a.out}/{i}.json", "w"), indent=1)


failed = []
for i in a.ids:
    try: bench(i)
    except Exception as e:
        failed.append(i); print(f"##### {i} FAILED: {type(e).__name__}: {e}", flush=True)
        json.dump({"id": i, "error": str(e)[-4000:]}, open(f"{a.out}/{i}.error.json", "w"))
sys.exit(f"failed: {failed}" if failed else 0)
