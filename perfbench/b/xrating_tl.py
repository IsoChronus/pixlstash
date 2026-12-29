"""Experiment for b/xrating.py, not a measurement: which request of the sidebar starts and ends when, after a star, a heart, a smart set's star and a filed picture."""
import importlib.util, os
import _web

s = importlib.util.spec_from_file_location("xrating_real", os.path.join(os.path.dirname(os.path.abspath(__file__)), "xrating.py")); real = importlib.util.module_from_spec(s); s.loader.exec_module(real)
CLAIM = "experiment: request times of the sidebar"
FRONTEND = WRITES = True
CASES = {f"{n:,} pictures, {p} people": dict(pictures=n, people=p, **{**real.S, "runs": 1}) for n, p in ((2000, 20), (2000, 200), (100_000, 20), (100_000, 200))}
METRICS = {k: dict(role="guard", unit="ms", floor=1000) for k in ("star", "event", "answer", "first_ask", "portraits", "settled", "heart", "smart", "filed", "filed_busy")}
seed, prepare = real.seed, real.prepare


def run(ctx): return _web.web(ctx, "xrating_tl.mjs", flags=("--patch=_xrating_events",))
