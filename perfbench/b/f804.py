"""The Models tab with missing models: each workflow graph read once, not once for each missing file."""
from _a import h, ok
from _a_models import fill, folder_id, lists, removal, same
CLAIM = "in a library with 800 recipes and 40 missing files the Models tab reads 200 graphs instead of 8,000 (no time is claimed)"
CASES = {
    "small": dict(pictures=2000, faces=0, embeddings=False, workflows=4, recipes=100, missing=5, runs=6),
    "large": dict(pictures=20_000, faces=0, embeddings=False, workflows=4, recipes=800, missing=40, runs=10),  # the PR's own library; pictures are not what this change is about
    # The worst shape for the change: each file is missing in one workflow only, so there is nothing to share, and every slot of a graph is now read instead of one name.
    "one_each": dict(pictures=20_000, faces=0, embeddings=False, workflows=200, recipes=800, missing=200, one_each=1, runs=10),
}
G = dict(role="guard", unit="ms", floor=30)
METRICS = {
    "graphs": dict(role="claim", unit="", need=4, floor=50),  # small: 125 -> 25; large: 8,000 -> 200
    "sets": dict(role="claim", unit="ms", need=1.5, floor=50),  # the request itself, GET /models/workflow-sets
    "tab": dict(role="claim", unit="ms", need=1.2, floor=50),  # all requests of the tab together
    "sets_one_each": G, "graphs_one_each": dict(role="guard", unit="", floor=20),
    "removal": G,  # the dialog before a folder with models is removed uses the same read
    "save_fix": G, "undo_fix": G,  # the route that saves a replacement, which now asks through the new function
    "templates": G,
}


def prepare(ctx):
    k = ctx.case; fill(ctx, k["workflows"], k["recipes"], k["missing"], bool(k.get("one_each")))


def run(ctx):
    from concurrent.futures import ThreadPoolExecutor
    import pixlstash.hub.workflow_card_reads as reads
    out, alone = {}, bool(ctx.case.get("one_each")); n = 3 if ctx.case["pictures"] > 5000 else 5
    with ctx.server() as (srv, c):
        a = ctx.api; sets = lambda: ok(c.get(a + "/models/workflow-sets")); real, read = reads.variant_documents, []
        def counted(*x, **k): r = real(*x, **k); read.append(len(r)); return r
        first = sets(); reads.variant_documents = counted
        assert h(sets()) == h(first); reads.variant_documents = real
        out["graphs_one_each" if alone else "graphs"] = sum(read); assert sum(read), "no graph was read"
        out["sets_one_each" if alone else "sets"] = ctx.time(sets, n)
        paths = [*lists(a), a + "/models/workflow-sets", a + "/models/base-models"]
        with ThreadPoolExecutor(8) as pool:
            tab = lambda: list(pool.map(lambda p: ok(c.get(p)), paths))
            answers = [same(x) for x in tab()]
            if not alone: out["tab"] = ctx.time(tab, n)
        out["templates"] = ctx.time(lambda: ok(c.get(a + "/models/workflow-templates")), n)
        fid = folder_id(srv); plan = removal(c, a, fid); assert plan["breaks"]["workflows"]
        out["removal"] = ctx.time(lambda: removal(c, a, fid), n)
        # Replace one missing file by a model on the shelf, and take that back.
        gone = next(m for x in first["combinations"] for m in x["missing"] if m["workflow_ids"]); w = gone["workflow_ids"][0]
        fix = lambda now: ok(c.put(f"{a}/workflows/{w}/model-fix", json=dict(was=gone["name"], now=now)))
        on, off, seen = [], [], None
        for _ in range(3):
            on.append(ctx.once(lambda: fix("here_009.safetensors"))[0]); seen = seen or h(sets())
            off.append(ctx.once(lambda: fix(None))[0])
        out["save_fix"], out["undo_fix"] = sorted(on)[1], sorted(off)[1]; assert h(sets()) == h(first)
    missing = sorted((m["name"], len(m["workflow_ids"])) for x in first["combinations"] for m in x["missing"])
    out["_check"] = dict(sets=h(first), tab=answers, plan=same(plan), after_fix=seen, missing=len(missing), fixable=sum(n for _, n in missing))
    return out
