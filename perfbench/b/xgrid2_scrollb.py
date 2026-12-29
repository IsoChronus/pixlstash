"""Thumbnail batches per fast scroll and what one costs, develop against the new branch (b/xgrid2_scrollb.mjs). Not a proof.

One server, one library, three browsers. Every action is done in all four, one after the other, in an order that turns from round to round.
cpu = processor time of the page's main thread, all = processor time of the whole browser: other programs disturb these less than the clock.
"""
import os
import _web
CASES = {"2k": dict(pictures=2000, runs=1, tags=6, sets=2, embeddings=False), "20k": dict(pictures=20_000, runs=1, tags=6, sets=2, embeddings=False),
         "100k": dict(pictures=100_000, runs=1, tags=6, sets=2, embeddings=False)}
METRICS = {"rounds": dict(role="guard", unit="", floor=1)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
def run(ctx): return _web.web(ctx, "xgrid2_scrollb.mjs", timeout=6900, arms=os.environ["PB_WORK"] + "/arms", rounds=int(os.environ.get("ROUNDS", "3")), out=os.environ["DIAG_OUT"])
