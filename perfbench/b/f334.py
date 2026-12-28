"""Tag Groups board: one listing page reads the library's tags once. Builds on fork PR 326, so 326 is the base."""
from f326 import seed  # the same library as the bench of the PR below it
CLAIM = "a page of the All list read all the tags in the library four times and the Ungrouped list twice; now once per page"
BASE = "f326"
CASES = {
    "small": dict(pictures=2000, tags=20, groups=10, embeddings=False, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=20, groups=10, embeddings=False, faces=0, runs=10),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=50), dict(role="guard", unit="ms", floor=20)
METRICS = {
    "ungrouped": C, "all": C, "all_ksteps": dict(role="claim", unit="ksteps", need=1.5, floor=50), "ungrouped_ksteps": dict(role="claim", unit="ksteps", need=1.5, floor=50),
    # The worst shape: a page past the end has no row that carries the total, so it counts once more.
    "past_end": G, "last_page": G, "one_group": G, "search": G, "search_nothing": G, "by_name": G, "map": G,
}
URLS = dict(ungrouped="group=none", all="group=all", past_end="group=all&offset=100000", last_page="group=all&offset=1900", one_group="group=1", search="group=all&q=ab", search_nothing="group=all&q=zzzz", by_name="group=all&sort=name")


def run(ctx):
    import hashlib, json
    out, answers = {}, {}
    with ctx.server() as (srv, c):
        def get(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, r.text; return r.json()
        for name, path in {**{k: "/tag_groups/tags?" + v for k, v in URLS.items()}, "map": "/tag_groups"}.items():
            answers[name] = get(path); out[name] = ctx.time(lambda: get(path))
        assert not answers["past_end"]["tags"] and answers["past_end"]["total"] == answers["all"]["total"] > 0
        for name in ("all", "ungrouped"):
            with ctx.sql() as q: get("/tag_groups/tags?" + URLS[name])
            out[name + "_ksteps"] = q.steps
    out["_check"] = {k: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()[:12] for k, v in answers.items()}
    return out
