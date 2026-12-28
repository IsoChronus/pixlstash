"""u4635 with a small repair: the folder walk keeps the names it has read, so no folder is listed a second time."""
from _areaD_again import check_tests, tests_passed
from u4635 import *
import u4635 as first
METRICS = {**first.METRICS, "tests_passed": dict(role="guard", unit="n", floor=1e6)}


def prepare(ctx):
    first.prepare(ctx)
    if ctx.case["pictures"] <= 2000: check_tests(ctx, "tests/test_reference_folder_sidecars.py")


def run(ctx): return {**first.run(ctx), "tests_passed": tests_passed(ctx)}
