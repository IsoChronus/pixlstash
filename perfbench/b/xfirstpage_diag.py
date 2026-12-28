"""Diagnosis for b/xfirstpage.mjs, not a measurement: which tiles stay empty after four quick clicks, and what became of their requests."""
import importlib.util, os
import _web

s = importlib.util.spec_from_file_location("xfirstpage_real", os.path.join(os.path.dirname(os.path.abspath(__file__)), "xfirstpage.py")); real = importlib.util.module_from_spec(s); s.loader.exec_module(real)
CLAIM = "diagnosis: tiles that stay empty after quick clicks"
FRONTEND = True
CASES = {"2,000 pictures": dict(pictures=2000, runs=1, **real.S)}
METRICS = {k: dict(role="guard", unit="", floor=100) for k in ("switch_ms", "small_all_ms", "all_api", "filter_api")}
seed, prepare = real.seed, real.prepare


def run(ctx): return _web.web(ctx, "xfirstpage_diag.mjs", flags=("--patch=_xfirstpage_onereader",))
