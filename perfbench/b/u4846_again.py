"""The small cases of u4846 once more, with compiled files in both arms: is a preview really slower?"""
import _areaD_again
from u4846 import *
import u4846 as first
CASES = {k: {**first.CASES[k], "runs": 10} for k in ("small", "nothing_deleted")}
