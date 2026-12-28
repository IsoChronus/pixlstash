"""f287 with a repair: the batch step only for a card; the processor prepares picture by picture, as develop does. torch's "meta" device stands for the card, so the product is told that it is one."""
from _areaF_again import check_tests, tests_passed
from f287 import *
import f287 as first
CLAIM = "With a graphics card, the processor has less to do for each picture; without one, nothing changes"
CASES = {**first.CASES, "single": {**first.CASES["single"], "tests": True}}
guard = lambda k: {**{a: b for a, b in first.METRICS[k].items() if a != "need"}, "role": "guard"}
METRICS = {**first.METRICS, "cpu": guard("cpu"), "wall": guard("wall"), "tests_passed": dict(role="guard", unit="n", floor=1e6)}
METRICS["whole"] = {**first.METRICS["whole"], "floor": 10}
def prepare(ctx):
    first.prepare(ctx)
    if ctx.case.get("tests"): check_tests(ctx, "tests/test_pixlstash_tagger_dinov3.py")
def run(ctx):
    import pixlstash.tagger_plugins.pixlstash_tagger as T
    known = T.is_accelerated; T.is_accelerated = lambda d: str(d) == "meta" or known(d)
    return {**first.run(ctx), **({"tests_passed": tests_passed(ctx)} if ctx.case.get("tests") else {})}
