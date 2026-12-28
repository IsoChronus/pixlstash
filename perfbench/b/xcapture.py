"""An edit of many pictures records their state before and after it for undo: only the recorded columns are read, not the whole rows."""
import _areaD_again  # noqa: F401  both trees run from compiled files
from _a import h, ok
CLAIM = "a change to many pictures (score, project, tags) is saved faster because recording it for undo no longer reads the embeddings"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=20, change=1000, embeddings=True, faces=1, runs=6),
    "large": dict(pictures=100_000, tags=20, change=5000, embeddings=True, faces=1, runs=8),
}
C, G = dict(role="claim", unit="ms", need=1.1, floor=30), dict(role="guard", unit="ms", floor=10)
METRICS = {"score_many": C, "project_many": C, "tag_add_many": C, "tag_remove_many": C, "undo_many": C,
           "score_100": G, "score_one": G}


def run(ctx):
    import os
    os.sync()  # the fresh copy of the library reaches the disk before the first timed save
    n, out, api = ctx.case["change"], {}, ctx.api
    ids = [p for p in range(1, ctx.case["pictures"]) if p % 50][:n]
    mid = lambda xs: sorted(xs)[len(xs) // 2]
    with ctx.server() as (srv, c):
        def score(some, value): return ok(c.post(f"{api}/pictures/apply-scores", json={"scores": {str(p): value for p in some}, "only_unscored": False}))
        def project(mode, pid): return ok(c.patch(f"{api}/pictures/project", json={"picture_ids": ids, "project_id": pid, "mode": mode}))
        def tag(which): return ok(c.post(f"{api}/pictures/tags/bulk_{which}", json={"tag": "one more", "picture_ids": ids}))
        def undo(): return ok(c.post(f"{api}/operations/undo"))
        score(ids, 1); score(ids[:100], 2); score(ids[:1], 3)  # first use of each path
        t = lambda fn: ctx.once(fn)[0]
        out["score_many"] = mid([t(lambda: score(ids, v)) for v in (4, 5, 2)])
        out["score_100"] = mid([t(lambda: score(ids[:100], v)) for v in (4, 5, 3, 1, 4)])
        out["score_one"] = mid([t(lambda: score(ids[:1], v)) for v in (1, 2, 3, 4, 5)])
        before = ok(c.get(f"{api}/pictures/{ids[0]}/metadata"))
        add, rem, und, prj = [], [], [], []
        for k in range(3):
            add.append(t(lambda: tag("add"))); rem.append(t(lambda: tag("remove"))); und.append(t(undo)); undo()
            prj.append(t(lambda: project("add", 1 + k)))
        out |= dict(tag_add_many=mid(add), tag_remove_many=mid(rem), undo_many=mid(und), project_many=mid(prj))
        look = ids[:15] + ids[-15:]
        rows = [ok(c.get(f"{api}/pictures/{p}/metadata")) for p in look]
        keep = ("id", "score", "project_id", "project_ids", "description", "stack_id", "deleted", "favourite")
        ops = ok(c.get(f"{api}/operations")); ops = ops if isinstance(ops, list) else ops.get("operations", [])
        out["_check"] = dict(first=before.get("score"), rows=h([{k: r.get(k) for k in keep} for r in rows]),
                             tags=h([sorted(x["tag"] for x in ok(c.get(f"{api}/pictures/{p}/tags"))["tags"]) for p in look]),
                             ops=[len(ops), h([o.get("kind") or o.get("op_type") or o.get("label") for o in ops])])
    return out
