"""A person's pictures: the picture numbers are read without the face rows, whose data is 2 KB each."""
from _b import Reads, digest, extras, page, server
CLAIM = "a person's pictures are found without loading face data, on each page of the grid (no time given)"
CASES = {  # person 1 is on `one` pictures, the other 20 on about 1 % each
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=6, one=500),
    "large": dict(pictures=100_000, tags=5, embeddings=False, runs=10, one=2000),
    "worst": dict(pictures=100_000, tags=5, embeddings=False, runs=8, one=20_000),
}
WRITES = True
C, G = dict(role="claim", unit="ms", need=1.2, floor=10), dict(role="guard", unit="ms", floor=10)
METRICS = {"first": C, "scrolled": C, "ids": G, "count": G, "whole_5000": G, "small_person": G, "small_person_ksteps": dict(role="guard", unit="ksteps", floor=20),
           "in_project": G, "visitor": G, "scrapheap": G, "unassigned": G, "join_project": dict(role="guard", unit="ms", floor=100), "leave_project": dict(role="guard", unit="ms", floor=100)}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], person_one=case["one"])


def run(ctx):
    one = ctx.case["one"]
    with server(ctx) as (srv, c):
        r = Reads(ctx, c); me = "&character_id=1"
        r.add("first", page(me, sort="DATE")); r.add("scrolled", page(me, offset=one // 2, sort="DATE"))
        r.add("ids", "/pictures?fields=id&limit=200&sort=DATE" + me)
        r.add("count", "/pictures/count?stack_leaders_only=true&sort=DATE&descending=true" + me)
        r.add("whole_5000", page(me, limit=5000, sort="DATE"), n=3)
        r.add("small_person", page("&character_id=7", sort="DATE")); r.steps("small_person", page("&character_id=7", sort="DATE"))
        r.add("in_project", page(me + "&project_id=1", sort="DATE")); r.add("scrapheap", page(me + "&only_deleted=true", sort="DATE"))
        r.add("visitor", page(me, sort="DATE"), client=ctx.visitor(srv, c, "character", 1))
        r.add("unassigned", page("&character_id=UNASSIGNED", sort="DATE"))
        out = r.done()
        for name, ids in (("join_project", [2]), ("leave_project", [])):
            out[name], a = ctx.once(lambda: c.patch(ctx.api + "/characters/1", json={"project_ids": ids})); assert a.status_code == 200, a.text
            out["_check"][name] = digest(sorted(srv.vault.db.run_immediate_read_task(members)))
        return out


def members(session):
    from sqlalchemy import text
    return [tuple(r) for r in session.execute(text("SELECT picture_id, project_id FROM pictureprojectmember")).all()]
