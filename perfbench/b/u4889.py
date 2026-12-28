"""Set list, project counts, two-set filter and Studio overview start from the members. Compared with #4647, which it builds on."""
from _b import Reads, extras, page, put, server
CLAIM = "set list, project counts, a grid filtered by two or more sets and the Studio overview start from the members, not from every live picture (no time given)"
BASE = "u4647"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, sets=40, runs=6),
    "large": dict(pictures=100_000, tags=5, embeddings=False, sets=40, runs=10),
    "nearly_all": dict(pictures=100_000, tags=5, embeddings=False, sets=40, runs=10, full=True),  # set 1 and project 1 hold 95 % of the library
}
C, G, K = dict(role="claim", unit="ms", need=1.2, floor=10), dict(role="guard", unit="ms", floor=10), dict(role="claim", unit="ksteps", need=1.2, floor=20)
KIND = {"set_list": C, "project_counts": C, "studio": C, "union": C, "intersection": C, "difference": C, "xor": C}
METRICS = {**KIND, **{f"{k}_ksteps": K for k in KIND}, "set_list_in_project": G, "studio_in_project": G, "studio_stills": G, "union_count": G, "union_smart": G, "union_scrapheap": G,
           "two_in_project": G, "one_set": G, "project_page": G, "summary": G}


def seed(db, rng, case):
    n, day = case["pictures"], "2024-01-01 08:00:00.000000"
    extras(db, rng, n)
    db.execute("INSERT OR IGNORE INTO picturesetmember(set_id, picture_id) SELECT 1, picture_id FROM picturesetmember WHERE set_id=2 AND picture_id % 240 = 81")  # sets 1 and 2 share some
    if case.get("full"):
        db.execute("INSERT OR IGNORE INTO picturesetmember(set_id, picture_id) SELECT 1, id FROM picture WHERE id % 20 != 0")
        db.execute("INSERT OR IGNORE INTO pictureprojectmember(picture_id, project_id) SELECT id, 1 FROM picture WHERE id % 20 != 0")
    db.execute("UPDATE pictureset SET project_id=1 + id % 5")
    db.execute("INSERT INTO picturesetprojectmember(set_id, project_id) SELECT id, 1 + id % 5 FROM pictureset")
    put(db, "studio_item", ("set_id", "kind", "created_at"), [(s, ("outfit", "location", "prop")[s % 3], day) for s in range(1, 13)])
    put(db, "scene", ("id", "name", "project_id", "created_at", "updated_at"), [(i, f"Scene {i}", 1 + i % 5, day, day) for i in range(1, 9)])
    put(db, "scene_take", ("scene_id", "picture_id", "kind", "created_at"), [(1 + p % 8, p, "take", day) for p in range(11, 411)])


def run(ctx):
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        two = lambda mode, more="": page(f"&set_ids=1&set_ids=2&set_mode={mode}{'&base_set_id=1' if mode == 'difference' else ''}{more}", sort="DATE")
        paths = {"set_list": "/picture_sets", "project_counts": "/projects?include_counts=true", "studio": "/studio/overview", **{m: two(m) for m in ("union", "intersection", "difference", "xor")}}
        for k, p in paths.items(): r.add(k, p); r.steps(k, p)
        r.add("set_list_in_project", "/picture_sets?project_id=2")
        r.add("studio_in_project", "/studio/overview?project_id=2"); r.add("studio_stills", "/studio/overview?stills_only=true")
        r.add("union_count", "/pictures/count?stack_leaders_only=true&set_ids=1&set_ids=2&set_mode=union")
        r.add("union_smart", page("&set_ids=1&set_ids=2&set_mode=union")); r.add("union_scrapheap", two("union", "&only_deleted=true"))
        r.add("two_in_project", two("union", "&project_id=1")); r.add("one_set", page("&set_id=1", sort="DATE"))
        r.add("project_page", page("&project_id=1", sort="DATE")); r.add("summary", "/projects/1/summary")
        return r.done()
