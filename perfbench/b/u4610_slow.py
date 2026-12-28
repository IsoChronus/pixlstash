"""u4610 on a slow drive: every fsync that Python asks for takes 24 ms, the wait that the PR text names."""
import _areaD_again
from u4610 import *
import u4610 as first
CASES = {"slow_small": {**first.CASES["small"], "files": 100}, "slow_big_photos": first.CASES["big_photos"]}


def run(ctx):
    import os, time
    real = os.fsync
    def slow(fd): time.sleep(.024); real(fd)
    os.fsync = slow
    try: return first.run(ctx)
    finally: os.fsync = real
