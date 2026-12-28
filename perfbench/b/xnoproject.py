"""The grid of pictures that are in no project asks the library in one query, not first for every matching id."""
import _areaD_again  # noqa: F401  both trees run from compiled files
from _b import Reads, digest, extras, page, server
CLAIM = "opening the pictures without a project, scrolling in them and counting them is faster in a large library"
CASES = {"small": dict(pictures=2000, tags=5, faces=0, runs=10), "large": dict(pictures=100_000, tags=5, faces=0, runs=10)}
C, G = dict(role="claim", unit="ms", need=1.1, floor=5), dict(role="guard", unit="ms", floor=5)
METRICS = {"by_date": C, "by_score": C, "deep": C, "count": C, "with_tag": G, "one_project": G, "all": G}
NONE = "&project_id=UNASSIGNED"


def seed(db, rng, case): extras(db, rng, case["pictures"], faces=False)


def run(ctx):
    n = ctx.case["pictures"]
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        r.add("by_date", page(NONE, sort="DATE"), n=7); r.add("by_score", page(NONE), n=7); r.add("deep", page(NONE, sort="DATE", offset=n // 2), n=7)
        r.add("with_tag", page(NONE + "&tag=tag_1", sort="DATE"), n=5)
        r.add("one_project", page("&project_id=1", sort="DATE"), n=5); r.add("all", page("", sort="DATE"), n=5)
        url = ctx.api + "/pictures/count?stack_leaders_only=true&project_id=UNASSIGNED"
        def count(): q = c.get(url); assert q.status_code == 200, q.text; return q.json()
        out = r.done(); out["count"] = ctx.time(count, n=7); out["_check"] = {**out["_check"], "count": digest(count())}
        ctx.notes["count"] = count()
        return out
