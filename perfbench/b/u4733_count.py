"""#4733 at its new head with one line changed: request parameters that filter nothing (fields, batch_limit) no longer count as a filter."""
from _b import repair
repair("u4733_count", [("pixlstash/db_models/picture.py", "                    or search\n", "                    or any(hasattr(cls, key) for key in search)\n")])
import u4733_again as again
from u4733_again import CASES, METRICS, run, seed  # noqa: F401
CLAIM = again.CLAIM
