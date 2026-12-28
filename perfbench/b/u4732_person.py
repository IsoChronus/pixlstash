"""Why is a person's view slower right after the large set? cold = a person before any large read, after = another person straight
after the large set, again = that person a second time. If only `after` differs, develop's extra read of the whole set had
warmed the caches that the person's view uses; if `cold` or `again` differ too, the change itself slows the person's view."""
import _areaE2, _web

CLAIM = "A person's view costs the same with and without the change, unless develop has just read the whole large set"
FRONTEND = True
CASES = {"2k": dict(pictures=2000, tags=6, sets=6, big=1460, embeddings=False, runs=2), "100k": dict(pictures=100000, tags=6, sets=6, big=73000, embeddings=False, runs=8)}
METRICS = {k: dict(floor=100) for k in ("cold_ms", "after_ms", "again_ms", "cold_server_ms", "after_server_ms", "again_server_ms", "big_ms")}


def seed(db, rng, case): _areaE2.seed(db, rng, case, people=4, big_set=case["big"])
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "u4732_person.mjs")
