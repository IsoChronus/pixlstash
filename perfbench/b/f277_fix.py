"""f277 with a repair: several pictures at once on a graphics card or a Mac, one at a time on the processor."""
from _areaF_again import check_tests, tests_passed
from f277 import *
import f277 as first
CLAIM = "The default tagger works on several pictures at once on a graphics card; on the processor nothing changes"
CASES = {"calls": {**first.CASES["calls"], "tests": True}, "real": first.CASES["real"]}
guard = lambda k: {**{a: b for a, b in first.METRICS[k].items() if a != "need"}, "role": "guard"}
METRICS = {**first.METRICS, "calls_cpu": guard("calls_cpu"), "tag": guard("tag"), "tests_passed": dict(role="guard", unit="n", floor=1e6)}
METRICS["tag"]["floor"] = 20
def prepare(ctx):
    first.prepare(ctx)
    if ctx.case.get("tests"): check_tests(ctx, "tests/test_vram_batch_budget.py")
def run(ctx): return {**first.run(ctx), **({"tests_passed": tests_passed(ctx)} if ctx.case.get("tests") else {})}
