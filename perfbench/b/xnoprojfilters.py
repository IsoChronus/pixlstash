"""Not a speed case: the "no project" view answers the same as before next to every other filter."""
import _areaD_again  # noqa: F401
from _b import Reads, extras, server
CLAIM = "same answers"
CASES = {"small": dict(pictures=2000, tags=5, faces=0, runs=1)}
METRICS = {"all": dict(role="guard", unit="ms", floor=5)}


def seed(db, rng, case): extras(db, rng, case["pictures"], faces=False)


def run(ctx):
    with server(ctx) as (srv, c):
        def pick(s):
            from sqlalchemy import text
            q = lambda t: [r[0] for r in s.connection().execute(text(t)).all()]
            loose = "SELECT id FROM picture WHERE id NOT IN (SELECT picture_id FROM pictureprojectmember) AND NOT deleted"
            return (q(f"SELECT tag FROM tag WHERE picture_id IN ({loose}) GROUP BY tag ORDER BY count(*) DESC, tag LIMIT 3"), q(loose + " ORDER BY id LIMIT 3"),
                    q("SELECT picture_id FROM pictureprojectmember ORDER BY picture_id LIMIT 3"), q("SELECT count(*) FROM picture WHERE deleted"))
        tags, loose, inside, dead = srv.vault.db.run_immediate_read_task(pick)
        from urllib.parse import quote
        ids = "".join(f"&id={i}" for i in loose + inside)
        more = {"plain": "", "tag": "&tag=" + quote(tags[0]), "two_tags": "".join("&tag=" + quote(t) for t in tags[:2]), "rejected": "&rejected_tag=" + quote(tags[0]), "ids": ids, "one_inside": f"&id={inside[0]}",
                "score": "&min_score=3", "unscored": "&unscored=true", "fav": "&favourite=true", "fmt": "&format=png", "dates": "&created_from=2020-01-01T00:00:00Z", "trash": "&only_deleted=true",
                "shared": "&shared_only=true", "nobody": "&character_id=UNASSIGNED", "person": "&character_id=1", "set": "&set_id=1", "sets": "&set_ids=1&set_ids=2&set_mode=union", "inbox": "&inbox=true",
                "conf": "&tag_confidence_above=" + quote(tags[0]) + ":0.5", "faces": "&face_filter=with_face", "nostack": "&stack_state=unstacked", "bucket": "&resolution_bucket=1"}
        r = Reads(ctx, c)
        import time; t = time.perf_counter()
        for k, q in more.items():
            for sort in ("DATE", "SMART_SCORE") if k != "plain" else ("DATE", "SMART_SCORE", "SCORE", "RANDOM&sort_seed=7", "IMAGE_SIZE", "TAG_COUNT", "LIKENESS_GROUPS"):
                for lead in ("true", "false"):
                    try: v = r.get(f"/pictures/stream?fields=grid&stack_leaders_only={lead}&sort={sort}&descending=true&offset=0&batch_limit=2000&project_id=UNASSIGNED{q}")
                    except AssertionError as e: v = [str(e.args[0][1])]
                    rows = v if isinstance(v, list) else v.get("pictures", v); from _b import digest
                    if rows and isinstance(rows[0], dict): r.part[f"{k}|{sort}|{lead}"] = {"order": digest([x["id"] for x in rows]), "ids": digest(sorted(x["id"] for x in rows)), **{f: digest(sorted((x["id"], str(x.get(f))) for x in rows)) for f in rows[0]}}
                    r.check[f"{k}|{sort}|{lead}"] = digest(rows); r.size[f"{k}|{sort}|{lead}"] = len(rows) if rows != [str(400)] else "400"
            q2 = c.get(ctx.api + f"/pictures/count?project_id=UNASSIGNED{q}"); r.check["count|" + k] = digest(q2.json()); r.size["count|" + k] = str(q2.json())[:40]
        r.out["all"] = (time.perf_counter() - t) * 1000
        ctx.notes["deleted"] = dead; ctx.notes["sums"] = dict(r.check)
        return r.done()
