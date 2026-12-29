"""Which requests open, close and a sort change send: develop, #5290, the new branch and develop again, one server, one library (b/xgrid2_reqs.mjs).
Not a proof. The order of the browsers turns from round to round. env: ROUNDS, DIAG_OUT.
"""
import os
import _web
CASES = {"2k": dict(pictures=2000, runs=1, tags=6, sets=2, embeddings=False), "20k": dict(pictures=20_000, runs=1, tags=6, sets=2, embeddings=False),
         "100k": dict(pictures=100_000, runs=1, tags=6, sets=2, embeddings=False)}
METRICS = {"rounds": dict(role="guard", unit="", floor=1)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgrid2_reqs.mjs", timeout=6900, arms=os.environ["PB_WORK"] + "/arms", rounds=int(os.environ.get("ROUNDS", "12")), out=os.environ["DIAG_OUT"])
