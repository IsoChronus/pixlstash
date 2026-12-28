"""Tag Groups board: how many pictures carry each tag."""
CLAIM = "100,000 pictures: Ungrouped 1.1 s -> 0.64 s, All 1.8 s -> 1.1 s"
CASES = {
    "small": dict(pictures=2000, tags=20, groups=10, embeddings=False, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=20, groups=10, embeddings=False, faces=0, runs=10),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=50), dict(role="guard", unit="ms", floor=20)
METRICS = {
    "ungrouped": C, "all": C,
    "map": G, "one_group": G, "search": G, "by_name": G, "tags_endpoint": G, "scoped_tags": G, "ungrouped_ksteps": dict(role="guard", unit="ksteps", floor=50),
}


def seed(db, rng, case):
    """Ten groups; the first holds 1000 tags. One picture in fifty is in the Scrapheap."""
    tags = [r[0] for r in db.execute("SELECT DISTINCT tag FROM tag ORDER BY tag")]
    db.execute("DELETE FROM tag_group_member"); db.execute("DELETE FROM tag_group")
    db.executemany("INSERT INTO tag_group(id, name, position) VALUES(?,?,?)", [(g, f"Group {g}", g) for g in range(1, case["groups"] + 1)])
    rng.shuffle(tags)
    rows = [(t, 1 if i < 1000 else 2 + i % (case["groups"] - 1)) for i, t in enumerate(tags[:1400])]
    db.executemany("INSERT INTO tag_group_member(tag, group_id) VALUES(?,?)", rows)
    db.execute("UPDATE picture SET deleted=1 WHERE id % 50 = 0")


def run(ctx):
    out, answers = {}, {}
    with ctx.server() as (srv, c):
        def get(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, r.text; return r.json()
        for name, path in (("map", "/tag_groups"), ("ungrouped", "/tag_groups/tags?group=none"), ("all", "/tag_groups/tags?group=all"),
                           ("one_group", "/tag_groups/tags?group=1"), ("search", "/tag_groups/tags?group=all&q=ab"), ("by_name", "/tag_groups/tags?group=all&sort=name"), ("tags_endpoint", "/tags")):
            answers[name] = get(path); out[name] = ctx.time(lambda: get(path))
        v = ctx.visitor(srv, c)
        def shared():
            r = v.get(ctx.api + "/tags"); assert r.status_code == 200, r.text; return r.json()
        answers["scoped_tags"] = shared(); assert answers["scoped_tags"] and answers["scoped_tags"] != answers["tags_endpoint"]
        out["scoped_tags"] = ctx.time(shared)
        with ctx.sql() as q: get("/tag_groups/tags?group=none")
        out["ungrouped_ksteps"] = q.steps
    import hashlib, json
    out["_check"] = {k: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()[:12] for k, v in answers.items()}
    return out
