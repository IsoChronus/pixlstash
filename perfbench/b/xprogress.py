"""The Tasks tab's poll counts every worker's open work in one read of the picture table, not one read per worker."""
import _areaD_again  # noqa: F401  both trees run from compiled files
from _a import h, ok
CLAIM = "the request behind the Tasks tab's progress answers faster on a large library"
CASES = {
    "small": dict(pictures=2000, tags=20, embeddings=True, faces=1, runs=8),
    "large": dict(pictures=100_000, tags=20, embeddings=True, faces=1, runs=10),
}
METRICS = {"poll": dict(role="claim", unit="ms", need=1.1, floor=20), "poll_held": dict(role="claim", unit="ms", need=1.1, floor=20)}


def run(ctx):
    out, url = {}, f"{ctx.api}/workers/progress"
    mid = lambda xs: sorted(xs)[len(xs) // 2]
    def rows(r): return {k: {f: v[f] for f in ("label", "current", "total", "remaining", "status")} for k, v in r["workers"].items()}
    with ctx.server() as (srv, c):
        poll = lambda: ok(c.get(url))
        poll(); poll()  # first use
        out["poll"] = mid([ctx.once(poll)[0] for _ in range(7)])
        first = rows(poll())
        # Pictures whose file cannot be read are held back, and each count leaves them out.
        srv.vault.db.unprocessable_images.active_suppressed_ids = lambda *a, **k: set(range(1, 301))
        poll()
        out["poll_held"] = mid([ctx.once(poll)[0] for _ in range(7)])
        held = rows(poll())
        out["_check"] = dict(workers=len(first), first=h(first), held=h(held), differs=first != held, open=sum(v["remaining"] for v in first.values()))
    return out
