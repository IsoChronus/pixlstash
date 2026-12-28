"""u4609 with a small repair: the decoder is asked for the short side, so a wide photo is decoded smaller too."""
from _areaD_again import check_tests, tests_passed
from u4609 import *
import u4609 as first
METRICS = {**first.METRICS, "tests_passed": dict(role="guard", unit="n", floor=1e6)}


def prepare(ctx): first.prepare(ctx); check_tests(ctx, "tests/test_text_score_task.py", "tests/test_orientation.py")


def run(ctx): return {**first.run(ctx), "tests_passed": tests_passed(ctx)}
