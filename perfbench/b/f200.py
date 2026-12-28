"""Tags board and tag list: how many pictures carry each tag, kept in a table by triggers. The price is paid by every write of a tag or picture."""
from _a import h, ok
from _a_write import before, first_start, forever, from_scrapheap, send_zip, settle, to_scrapheap, zip_of
CLAIM = "the Tags board and the tag list no longer count every tag on each request (the PR says: no speed numbers claimed)"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=20, groups=10, change=500, news=50, embeddings=False, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=20, groups=10, change=5000, news=300, embeddings=False, faces=0, runs=10),
    # The worst shape for the triggers: 100 tags on each picture, so a picture that is binned changes 100 counts.
    "many_tags": dict(pictures=30_000, tags=100, groups=10, change=5000, news=300, news_tags=100, embeddings=False, faces=0, runs=8),
}
C, G, W = dict(role="claim", unit="ms", need=1.5, floor=20), dict(role="guard", unit="ms", floor=20), dict(role="guard", unit="ms", floor=100)
METRICS = {
    "ungrouped": C, "all": C, "tags_endpoint": C, "map": C,
    "one_group": G, "search": G, "by_name": G, "scoped_tags": G,
    "import": W, "bulk_add": W, "bulk_remove": W, "bin": W, "restore": W, "forever": W, "first_start": dict(role="guard", unit="ms", floor=1000),
}
from f326 import seed
READS = (("map", "/tag_groups"), ("ungrouped", "/tag_groups/tags?group=none"), ("all", "/tag_groups/tags?group=all"), ("one_group", "/tag_groups/tags?group=1"),
         ("search", "/tag_groups/tags?group=all&q=ab"), ("by_name", "/tag_groups/tags?group=all&sort=name"), ("tags_endpoint", "/tags"))
UNDO = [f"DROP TRIGGER IF EXISTS trg_tag_count_{x}" for x in ("tag_insert", "tag_delete", "tag_update", "picture_bin", "picture_delete")] + ["DROP TABLE IF EXISTS tag_count"]


def run(ctx):
    import httpx
    k, out, answers = ctx.case, {}, {}
    out["first_start"] = first_start(ctx, UNDO, "0176_add_tag_count", before(ctx, "0176_add_tag_count"))
    with ctx.serve() as s:
        c, api = ctx.login(s), ctx.api
        def get(path): return ok(c.get(api + path))
        def counts(when): answers[when] = {n: h(get(p)) for n, p in READS}
        counts("before")
        for n, p in READS: out[n] = ctx.time(lambda: get(p), n=3)
        token = ok(c.post(api + "/users/me/token", json={"description": "link", "scope": "READ", "resource_type": "picture_set", "resource_id": 1}))["token"]
        with httpx.Client(base_url=s.url, timeout=600, headers={"Authorization": "Bearer " + token}) as v:
            answers["guest"] = h(ok(v.get(api + "/tags"))); out["scoped_tags"] = ctx.time(lambda: ok(v.get(api + "/tags")))
        settle(s); data = zip_of(k["news"], k.get("news_tags", 20))
        out["import"], n = send_zip(c, api, data); assert n == k["news"]
        settle(s); counts("imported")
        ids = [p for p in range(1, k["pictures"]) if p % 50][:k["change"]]
        for name, fn in (("bulk_add", lambda: ok(c.post(api + "/pictures/tags/bulk_add", json={"tag": "one more", "picture_ids": ids}))),
                         ("bulk_remove", lambda: ok(c.post(api + "/pictures/tags/bulk_remove", json={"tag": "one more", "picture_ids": ids}))),
                         ("bin", lambda: to_scrapheap(c, api, ids)), ("restore", lambda: from_scrapheap(c, api, ids)), (None, lambda: to_scrapheap(c, api, ids)),
                         ("forever", lambda: forever(c, api, ids))):
            ms = ctx.once(fn)[0]; settle(s); counts(name or "bin again")
            if name: out[name] = ms
    out["_check"] = answers
    return out
