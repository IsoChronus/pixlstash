"""Diagnosis for b/xfirstpage.mjs, not a measurement: where the time after four quick clicks goes, at four rhythms."""
import importlib.util, os
import _web

s = importlib.util.spec_from_file_location("xfirstpage_real", os.path.join(os.path.dirname(os.path.abspath(__file__)), "xfirstpage.py")); real = importlib.util.module_from_spec(s); s.loader.exec_module(real)
CLAIM = "diagnosis: quick clicks through four views"
FRONTEND = True
CASES = {"2,000 pictures": dict(pictures=2000, runs=1, **real.S), "100,000 pictures": dict(pictures=100_000, runs=1, **real.S)}
METRICS = {k: dict(role="guard", unit="", floor=100) for k in ("switch_ms", "small_all_ms", "all_api", "filter_api")}
seed, prepare = real.seed, real.prepare


def run(ctx): return _web.web(ctx, "xfirstpage_diag.mjs", flags=("--patch=_xfirstpage_onereader",))
