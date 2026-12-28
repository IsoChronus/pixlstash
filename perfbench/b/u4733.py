"""Grid sorted by smart score: the page comes from an index that holds only stack leaders."""
from _b import Reads, extras, page, server
CLAIM = "first page of the grid sorted by smart score at 20,000 pictures: 4.2 -> 0.4 ms; Unassigned reads the same way; no other query can change its plan"
CASES = {
    "small": dict(pictures=2000, tags=20, embeddings=False, faces=1, runs=6, deep=1200),
    "mid": dict(pictures=20_000, tags=10, embeddings=False, faces=1, runs=8, deep=15_000),
    "large": dict(pictures=100_000, tags=10, embeddings=False, faces=1, runs=10, deep=70_000),
}
C, G, K = dict(role="claim", unit="ms", need=1.2, floor=5), dict(role="guard", unit="ms", floor=10), dict(role="guard", unit="ksteps", floor=20)
FILTERS = {
    "tag_rare": "&tag=%RARE%", "rejected_tag": "&rejected_tag=%RARE%", "favourite": "&favourite=true", "unscored": "&unscored=true", "min_score": "&min_score=5",
    "format": "&format=PNG", "recent": "&created_from=%LATE%", "source": "&import_source_folder=/home/me/in/a", "with_face": "&face_filter=with_face",
    "stacked": "&stack_state=stacked", "workflow": "&workflow=wf2", "model": "&comfyui_model=model-1.safetensors", "bucket": "&smart_score_bucket=2-3",
    "project": "&project_id=1", "person": "&character_id=2", "sets": "&set_ids=3&set_ids=5", "nothing": "&min_score=5&favourite=true&workflow=wf11&tag=%RARE%",
}
METRICS = {
    "first": C, "unassigned": C, "first_ksteps": dict(role="claim", unit="ksteps", need=1.2, floor=5),
    "ascending": G, "deep": G, "unassigned_deep": G, "whole_5000": G, "count": G, "by_date": G, "by_import": G, "by_score": G, "scrapheap": G, "visitor": G,
    **{f"f_{k}": G for k in FILTERS}, **{f"f_{k}_ksteps": K for k in FILTERS},
}


def seed(db, rng, case):
    # one stack in ten pictures, 2 % in the Scrapheap, faces on half
    extras(db, rng, case["pictures"])


def run(ctx):
    n = ctx.case["pictures"]
    import sqlite3, urllib.parse
    db = sqlite3.connect(ctx.vault_file())
    rare = urllib.parse.quote(db.execute("SELECT tag FROM tag GROUP BY tag HAVING count(*) > 2 ORDER BY count(*), tag LIMIT 1").fetchone()[0])
    late = db.execute("SELECT created_at FROM picture WHERE id=?", (int(n * .99),)).fetchone()[0][:19].replace(" ", "T"); db.close()
    from pixlstash.routes.pictures import _listing
    def variants(server, params):  # the hub of a generated library knows no workflow; this is what it answers for one that has seven variants
        ids = params.pop("workflow", None); ids = [ids] if isinstance(ids, str) else ids
        return None if ids is None else [f"{w}s{k}" for w in ids for k in range(7)]
    _listing._resolve_workflow_filter = variants
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        r.add("first", page(), n=9); r.steps("first", page())
        r.add("unassigned", page("&character_id=UNASSIGNED"), n=9)
        r.add("ascending", page(desc="false"))
        r.add("deep", page(offset=ctx.case["deep"]))
        r.add("unassigned_deep", page("&character_id=UNASSIGNED", offset=ctx.case["deep"] // 2))
        r.add("whole_5000", page(limit=5000), n=3)
        r.add("count", "/pictures/count?stack_leaders_only=true&sort=SMART_SCORE&descending=true")
        r.add("by_date", page(sort="DATE")); r.add("by_import", page(sort="IMPORTED_AT")); r.add("by_score", page(sort="SCORE"))
        r.add("scrapheap", page("&only_deleted=true"))
        r.add("visitor", page(), client=ctx.visitor(srv, c))
        for k, q in FILTERS.items():
            q = q.replace("%RARE%", rare).replace("%LATE%", late)
            r.add("f_" + k, page(q), n=3); r.steps("f_" + k, page(q))
        return r.done()
