"""Smart sets: the rule reads picture numbers, not whole rows."""
import json
from _b import Reads, digest, extras, server
CLAIM = "a rule that matches 29,400 of 30,000 pictures: 1.3-1.6 s -> 0.02-0.03 s"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=6),
    "claimed": dict(pictures=30_000, tags=10, embeddings=False, runs=8),
    "large": dict(pictures=100_000, tags=5, embeddings=False, runs=8),
}
WRITES = True
RULES = ["created_from=2020-01-01T00:00:00", "favourite=true", "min_score=4&format=PNG", "character_id=UNASSIGNED"]  # nearly all, 1 %, a few %, nobody's
C, G = dict(role="claim", unit="ms", need=5, floor=50), dict(role="guard", unit="ms", floor=10)
METRICS = {"rule_all": C, "rule_all_peak": dict(role="claim", unit="mib", need=1.2, floor=20), "rule_unassigned": dict(role="claim", unit="ms", need=1.2, floor=50), "refresh_steady": dict(role="claim", unit="ms", need=1.2, floor=50),
           "rule_rare": G, "rule_some": G, "rule_in_project": G, "refresh_first": dict(role="guard", unit="ms", floor=200), "set_view": dict(role="guard", unit="ms", floor=50), "set_count": G, "set_view_filtered": dict(role="claim", unit="ms", need=1.2, floor=50)}


def seed(db, rng, case):
    extras(db, rng, case["pictures"])
    db.executemany("INSERT INTO pictureset(id, name, locked, smart) VALUES(?, ?, 0, ?)", [(100 + i, f"Smart {i}", json.dumps({"filter": q, "removed": []})) for i, q in enumerate(RULES)])


def run(ctx):
    from pixlstash.utils.service.smart_set_refresher import refresh_smart_sets, rule_picture_ids
    with server(ctx) as (srv, c):
        r = Reads(ctx, c); out, check = {}, {}; rule_picture_ids(srv, RULES[1], [])
        with ctx.peak() as p: rule_picture_ids(srv, RULES[0], [])  # the peak comes from the first big read: memory that an earlier one left free would hide a later one
        for name, q, projects in (("rule_all", RULES[0], []), ("rule_rare", RULES[1], []), ("rule_some", RULES[2], []), ("rule_unassigned", RULES[3], []), ("rule_in_project", RULES[0], [1])):
            ids = rule_picture_ids(srv, q, projects); check[name] = [len(ids), digest(sorted(ids))]
            out[name] = ctx.time(lambda: rule_picture_ids(srv, q, projects), n=3, warm=0)
        out["rule_all_peak"] = p.mib
        out["refresh_first"], _ = ctx.once(lambda: refresh_smart_sets(srv))
        out["refresh_steady"] = ctx.time(lambda: refresh_smart_sets(srv), n=3)
        check["members"] = digest(srv.vault.db.run_immediate_read_task(members))
        r.add("set_view", "/picture_sets/101"); r.add("set_view_filtered", "/picture_sets/2?format=JPEG&created_from=2020-01-01T00:00:00", n=3)
        r.add("set_count", "/pictures/count?set_id=100")
        o = r.done(); return {**out, **{k: v for k, v in o.items() if k != "_check"}, "_check": {**check, **o["_check"]}}


def members(session):
    from sqlalchemy import text
    return [tuple(x) for x in session.execute(text("SELECT set_id, picture_id FROM picturesetmember ORDER BY 1, 2")).all()]
