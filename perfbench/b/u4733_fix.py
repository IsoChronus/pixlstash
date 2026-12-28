"""#4733 with a small repair: a tag or import folder filter keeps the old form of the Scrapheap check."""
import u4733 as whole
from _b import Reads, page, repair, server
CLAIM = "with the repair the first page keeps its gain, and a rare tag or an import folder is no slower than in develop"
repair("u4733_fix", [("pixlstash/utils/query/predicate_filter.py", """                # `=`, not `IS`: SQLite uses the stack-leader partial indexes,
                # whose WHERE says `deleted = 0`, only for that same form.
                preds.append(Picture.deleted == false())
""", """                # `=`, not `IS`: SQLite uses the stack-leader partial indexes,
                # whose WHERE says `deleted = 0`, only for that same form. A tag
                # or an import folder can keep few pictures. A walk in score
                # order then reads the whole library, so these two keep `IS`.
                few = self.tags_filter or self.import_source_folder
                preds.append(
                    Picture.deleted.is_(False) if few else Picture.deleted == false()
                )
""")])
CASES = {k: {**v, "runs": 8} for k, v in whole.CASES.items()}
C, G = whole.C, whole.G
# the rare_ ones match 40 pictures each, by filters that the repair leaves alone
RARE = {"tag_rare": "&tag=%RARE%", "source": "&import_source_folder=/home/me/in/a", "tag_common": "&tag=%COMMON%", "rare_format": "&format=GIF", "rare_model": "&comfyui_model=rare.safetensors",
        "rare_workflow": "&workflow=wf50", "rare_day": "&created_from=2031-01-01T00:00:00", "rare_size": "&resolution_bucket=16plus"}
METRICS = {"first": C, "unassigned": C, "ascending": G, "deep": G, **{k: G for k in RARE}}


def seed(db, rng, case):
    whole.seed(db, rng, case); step = case["pictures"] // 40
    db.execute("""UPDATE picture SET format='GIF', width=6000, height=6000, created_at='2031-02-01 08:00:00.000000', comfyui_models='["rare.safetensors"]',
        workflow_topology_hash='wf50', workflow_structural_hash='wf50s0' WHERE id % ? = 3""", (step,))


def run(ctx):
    import sqlite3, urllib.parse
    db = sqlite3.connect(ctx.vault_file()); q = lambda s: urllib.parse.quote(db.execute(s).fetchone()[0])
    rare = q("SELECT tag FROM tag GROUP BY tag HAVING count(*) > 2 ORDER BY count(*), tag LIMIT 1"); common = q("SELECT tag FROM tag GROUP BY tag ORDER BY count(*) DESC, tag LIMIT 1"); db.close()
    from pixlstash.routes.pictures import _listing
    def variants(server, params):
        ids = params.pop("workflow", None); ids = [ids] if isinstance(ids, str) else ids
        return None if ids is None else [f"{w}s{k}" for w in ids for k in range(7)]
    _listing._resolve_workflow_filter = variants
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        r.add("first", page(), n=9); r.add("unassigned", page("&character_id=UNASSIGNED"), n=9); r.add("ascending", page(desc="false")); r.add("deep", page(offset=ctx.case["deep"]))
        for k, f in RARE.items():
            r.add(k, page(f.replace("%RARE%", rare).replace("%COMMON%", common)), n=3)
        return r.done()
