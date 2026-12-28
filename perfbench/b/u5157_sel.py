"""How long each request that carries a whole selection takes. Both arms run the same server code (PR 5157 changes only the pages)."""
import os
from _b import extras, server
CLAIM = "none: which whole-selection requests outlast the client's 60 seconds"
CASES = {"s5k": dict(pictures=60_000, tags=8, faces=0, runs=2, pick=5_000), "s50k": dict(pictures=60_000, tags=8, faces=0, runs=2, pick=50_000)}
WRITES = True
NAMES = ["project_add", "project_set", "project_remove", "set_add", "faces_add", "faces_remove", "score", "favourite", "tag_add", "tag_remove", "undo_tag_remove", "impossible_clear", "impossible_restore",
         "reset_descriptions", "reset_tags", "member_sets", "member_people", "member_projects", "tags_read", "tags_summary"]
METRICS = {n: dict(role="guard", unit="ms", floor=1e9) for n in NAMES}


def seed(db, rng, case): extras(db, rng, case["pictures"], people=20)


def run(ctx):
    os.sync(); out, st = {}, {}
    with server(ctx) as (srv, c):
        ids = [r[0] for r in srv.vault.db.run_immediate_read_task(lambda s: [tuple(r) for r in s.connection().exec_driver_sql(f"SELECT id FROM picture WHERE deleted=0 ORDER BY id LIMIT {ctx.case['pick']}")])]
        c.get(ctx.api + "/pictures?limit=1&fields=grid")
        def go(name, method, path, body, **kw):
            hold = {}
            def f(): hold["r"] = c.request(method, ctx.api + path, json=body, timeout=1500, **kw)
            out[name], _ = ctx.once(f); r = hold["r"]; st[name] = [r.status_code, len(r.content), r.text[:160]]; print(name, round(out[name]), st[name][:2], flush=True)
            try: return r.json()
            except Exception: return {}
        P = {"picture_ids": ids}
        go("member_sets", "POST", "/picture_sets/membership", {**P, "include_deleted": False})
        go("member_people", "POST", "/characters/membership", P)
        go("member_projects", "POST", "/projects/membership", P)
        go("tags_read", "POST", "/pictures/tags/bulk_fetch", P)
        go("tags_summary", "POST", "/pictures/tags/summary", P)
        go("project_add", "PATCH", "/pictures/project", {**P, "project_id": 4, "mode": "add"})
        go("project_set", "PATCH", "/pictures/project", {**P, "project_id": 3})
        go("project_remove", "PATCH", "/pictures/project", {**P, "project_id": 3, "mode": "remove"})
        go("set_add", "POST", "/picture_sets/3/members", P)
        go("faces_add", "POST", "/characters/2/faces", P)
        go("faces_remove", "DELETE", "/characters/2/faces", P)
        go("score", "POST", "/pictures/apply-scores", {"scores": {str(i): 4 for i in ids}, "only_unscored": False})
        go("favourite", "POST", "/pictures/favourite", {**P, "favourite": True})
        go("tag_add", "POST", "/pictures/tags/bulk_add", {**P, "tag": "a new tag"})
        go("tag_remove", "POST", "/pictures/tags/bulk_remove", {**P, "tag": "a new tag"})
        go("undo_tag_remove", "POST", "/operations/undo", {})
        got = go("impossible_clear", "POST", "/pictures/impossible-tags/clear", {**P, "filters": ["no_face", "no_humans", "object"]})
        go("impossible_restore", "POST", "/pictures/impossible-tags/restore", {"pairs": got.get("removed") or []})
        go("reset_descriptions", "POST", "/pictures/reset_description", P)
        go("reset_tags", "POST", "/pictures/reset_tags", P)
        ctx.notes["status"] = st
        return {**out, "_check": "x"}
