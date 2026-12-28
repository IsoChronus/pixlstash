"""#4733 at its new head: only a grid without any filter reads the stack-leader index. Both trees run from compiled files."""
import _areaD_again  # noqa: F401  compiles the tree of the arm before the product is loaded
import u4733 as whole, u4733_fix as rare
from _b import Reads, page, server
CLAIM = "an unfiltered grid sorted by Smart score reads its page from the index; every filtered page and Unassigned are as fast as in develop"
CASES = {k: {**v, "runs": n} for (k, v), n in zip(whole.CASES.items(), (8, 8, 10))}
C, G = whole.C, whole.G
FILTERS = {**{k: rare.RARE[k] for k in ("tag_rare", "rare_model", "rare_workflow", "rare_format", "rare_size", "source")}}
METRICS = {"first": C, "ascending": G, "deep": G, "whole_5000": G, "unassigned": G, **{k: G for k in FILTERS}, "hidden_rare": G, "hidden_common": G}
seed = rare.seed


def run(ctx):
    import sqlite3
    db = sqlite3.connect(ctx.vault_file()); q = lambda s: db.execute(s).fetchone()[0]
    tags = {"hidden_rare": q("SELECT tag FROM tag GROUP BY tag HAVING count(*) > 2 ORDER BY count(*), tag LIMIT 1"), "hidden_common": q("SELECT tag FROM tag GROUP BY tag ORDER BY count(*) DESC, tag LIMIT 1")}; db.close()
    import urllib.parse
    from pixlstash.routes.pictures import _listing
    def variants(server, params):
        ids = params.pop("workflow", None); ids = [ids] if isinstance(ids, str) else ids
        return None if ids is None else [f"{w}s{k}" for w in ids for k in range(7)]
    _listing._resolve_workflow_filter = variants
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        r.add("first", page(), n=9); r.add("deep", page(offset=ctx.case["deep"]))
        if ctx.case["pictures"] <= 2000 and not ctx.case.get("all"): return r.done()
        r.add("ascending", page(desc="false")); r.add("whole_5000", page(limit=5000), n=3); r.add("unassigned", page("&character_id=UNASSIGNED"), n=9)
        for k, f in FILTERS.items(): r.add(k, page(f.replace("%RARE%", urllib.parse.quote(tags["hidden_rare"]))), n=3)
        for k, tag in tags.items():
            a = c.patch(ctx.api + "/users/me/config", json={"hidden_tags": [tag]}); assert a.status_code == 200, a.text
            a = c.get(ctx.api + "/users/me/config").json(); assert len(a["hidden_tags"]) == 1, a["hidden_tags"]
            r.add(k, page("&apply_tag_filter=true"), n=3)
        assert r.check["hidden_common"] != r.check["first"]  # the setting hides pictures
        return r.done()
