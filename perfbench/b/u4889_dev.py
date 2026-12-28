"""#4889 together with #4647, which it builds on, compared with develop."""
import u4889 as whole
from u4889 import METRICS, seed, run  # noqa: F401
CLAIM = "both together against develop"
CASES = {k: {**whole.CASES[k], "runs": 6} for k in ("small", "large", "nearly_all")}
