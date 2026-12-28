"""Experiment for b/xfirstpage.mjs, not a measurement: which form of the early first page loses nothing? Variants are chosen in the page (window.__fp)."""
import importlib.util, os
import _web

s = importlib.util.spec_from_file_location("xfirstpage_real", os.path.join(os.path.dirname(os.path.abspath(__file__)), "xfirstpage.py")); real = importlib.util.module_from_spec(s); s.loader.exec_module(real)
CLAIM = "experiment: forms of the early first page"
FRONTEND = True
N = {"diag": 2000, "diagm": 20_000, "diagl": 100_000}[os.path.basename(__file__)[len("xfirstpage_"):-3]]
CASES = {f"{N:,} pictures": dict(pictures=N, runs=3, **real.S)}
METRICS = {k: dict(role="guard", unit="", floor=100) for k in ("first_all",)}
seed, prepare = real.seed, real.prepare


def run(ctx):
    with open(os.path.join(ctx.code, "frontend/src/composables/useGridFetch.js")) as f: switches = "window.__fp" in f.read()
    return _web.web(ctx, "xfirstpage_diag.mjs", flags=("--patch=_xfirstpage_onereader",), timeout=1700, switches=switches)
