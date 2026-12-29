"""Loading the page again, four browsers in turn (develop, #5290, new, develop again), processor time (b/xgrid2_load.mjs). A trial, not a proof."""
import os
import _web
from xgrid2_pair import CASES, METRICS, prepare, seed  # noqa: F401 - the driver reads them


def run(ctx): return _web.web(ctx, "xgrid2_load.mjs", timeout=6900, arms=os.environ["PB_WORK"] + "/arms", rounds=int(os.environ.get("ROUNDS", "12")), out=os.environ["DIAG_OUT"])
