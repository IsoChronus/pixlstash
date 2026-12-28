"""Add a set, a person or a selection to a project: the memberships that exist are read once, not once per picture."""
from _b import digest, extras, put, server
CLAIM = "adding a large set or a person to a project takes the same number of statements however many pictures (12 pictures: 115 -> 16)"
CASES = {  # set 1, set 2 and person 1 have `big` pictures each
    "small": dict(pictures=2000, tags=10, faces=0, runs=6, big=100),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=8, big=800),
    "big_set": dict(pictures=100_000, tags=5, faces=0, runs=4, big=6000),
}
WRITES = True
C, G = dict(role="claim", unit="ms", need=1.5, floor=100), dict(role="guard", unit="ms", floor=100)
METRICS = {"set_add": C, "person_add": C, "pictures_add": dict(role="claim", unit="ms", need=1.2, floor=100), "set_add_statements": dict(role="claim", unit="count", need=5, floor=100), "writer_longest": dict(role="claim", unit="ms", need=1.5, floor=100),
           "add_again": G, "leave": G}


def seed(db, rng, case):
    n, big = case["pictures"], case["big"]
    extras(db, rng, n, person_one=0)
    db.execute("DELETE FROM picturesetmember WHERE set_id IN (1, 2)"); db.execute("DELETE FROM face WHERE character_id=1")
    step = n // big
    for s in (1, 2): put(db, "picturesetmember", ("set_id", "picture_id"), [(s, 1 + s + k * step) for k in range(big)])
    put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"), [(4 + k * step, 0, 5, 1, "[1, 2, 300, 400]", rng.bytes(2048), "buffalo_l") for k in range(big) if 4 + k * step <= n])


def run(ctx):
    big = ctx.case["big"]; step = ctx.case["pictures"] // big; out, size = {}, {}
    with server(ctx) as (srv, c):
        def send(path, **body):
            r = c.patch(ctx.api + path, json=body); assert r.status_code == 200, r.text[:500]; return r
        count = lambda: srv.vault.db.run_immediate_read_task(lambda s: s.connection().exec_driver_sql("SELECT count(*) FROM pictureprojectmember").scalar())
        def one(name, path, **body): a = count(); out[name], _ = ctx.once(lambda: send(path, **body)); size[name] = count() - a
        with ctx.writer_probe(srv) as w: one("set_add", "/picture_sets/1", project_ids=[2])
        out["writer_longest"] = w.longest
        if big < 5000:
            with ctx.sql() as q: send("/picture_sets/2", project_ids=[2])
            out["set_add_statements"] = q.n
            one("person_add", "/characters/1", project_ids=[3])
            one("pictures_add", "/pictures/project", picture_ids=[1 + k * step for k in range(min(big, 500))], project_id=4, mode="add")
            one("add_again", "/pictures/project", picture_ids=[1 + k * step for k in range(min(big, 500))], project_id=4, mode="add")
            one("leave", "/picture_sets/1", project_ids=[])
        ctx.notes["sizes"] = size
        check = srv.vault.db.run_immediate_read_task(lambda s: [digest([tuple(r) for r in s.connection().exec_driver_sql(q)]) for q in (
            "SELECT picture_id, project_id FROM pictureprojectmember ORDER BY 1, 2", "SELECT id, project_id, metadata_hash FROM picture WHERE metadata_hash IS NOT NULL ORDER BY id")])
        return {**out, "_check": check}
