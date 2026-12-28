"""A set sorted by smart score beside a running write. The app itself never asks for this view; only the API does."""
import threading, time
from _b import Reads, extras, server
CLAIM = "a set sorted by smart score no longer waits for running writes (API only)"
CASES = {
    "small": dict(pictures=2000, tags=10, faces=0, sets=4, runs=6),
    "large": dict(pictures=30_000, tags=10, faces=0, sets=4, runs=8),
}
G = dict(role="guard", unit="ms", floor=20)
METRICS = {"behind_write": dict(role="claim", unit="ms", need=1.5, floor=100), "idle": G, "idle_visitor": G, "by_date": G, "writer_longest": dict(role="guard", unit="ms", floor=50)}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], people=0)


def hold(session):
    """Stands in for a long save: one second with the write lock held."""
    from sqlalchemy import text
    session.execute(text("UPDATE project SET name=name")); time.sleep(1); session.commit()


def run(ctx):
    with server(ctx) as (srv, c):
        r = Reads(ctx, c); path = "/picture_sets/1?sort=SMART_SCORE"
        r.add("idle", path); r.add("idle_visitor", path, client=ctx.visitor(srv, c)); r.add("by_date", "/picture_sets/1?sort=DATE")
        out = r.done(); waits = []
        for _ in range(3):
            f = srv.vault.db.submit_task(hold); time.sleep(.05); waits.append(ctx.once(lambda: r.get(path))[0]); f.result()
        out["behind_write"] = sorted(waits)[1]
        with ctx.writer_probe(srv) as w: r.get(path); r.get(path)
        out["writer_longest"] = w.longest
        return out
