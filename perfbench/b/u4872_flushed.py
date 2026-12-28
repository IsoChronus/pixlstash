"""#4872 again, with the fresh copy of the library on disk before the scan starts."""
import os
import u4872 as first
from u4872 import METRICS, seed  # noqa: F401
CLAIM = first.CLAIM
CASES = {k: dict(v) for k, v in first.CASES.items()}
WRITES = True


def run(ctx):
    os.sync(); return first.run(ctx)
