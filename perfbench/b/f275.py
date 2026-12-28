"""Statistics panel: at most two statistics reads at once, the others wait, so that other screens do not."""
from _a import h
from _a_stats import GRID, Panel
CLAIM = "many statistics reads at the same time blocked all other reads, so the picture grid had to wait; now two run and the rest wait their turn (no figures given; its test sends 45)"
CASES = {
    "small": dict(pictures=2000, tags=20, preds=25, embeddings=False, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=20, preds=25, embeddings=False, faces=0, runs=6),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=100), dict(role="guard", unit="ms", floor=100)
METRICS = {
    # The longest a grid read took beside 45 different reads (the PR's own burst) and beside 8 (a person who clicks through eight views).
    "grid_beside_45": C, "grid_beside_8": C, "grid_alone": dict(role="guard", unit="ms", floor=20),
    # What the limit may cost: the panel itself.
    "one_read": dict(role="guard", unit="ms", floor=20), "open_sections": G, "all_45": G,
    "newest_of_8": G,  # eight views in 1.4 s, nothing is cancelled: how long the view on screen waits for its numbers
    "cached_behind_4": G, "visitor_behind_4": G,  # numbers the server already has, and one small shared set, while four reads run
}


def run(ctx):
    import httpx, time
    out, answers = {}, {}
    with ctx.serve() as s:
        p = Panel(ctx, s)
        views = ["", "min_score=2", "min_score=3", "min_score=4", "max_score=4", "max_score=3", "project_id=1", "project_id=2"]
        for v in views: answers[v] = p.get(p.fresh(v))
        out["grid_alone"] = ctx.time(lambda: p.get(GRID))
        out["one_read"] = ctx.time(lambda: p.get(p.fresh()), n=3)
        out["open_sections"] = sorted(p.burst([p.fresh("include=" + k) for k in ("cooc", "conf", "picture")]).end() for _ in range(3))[1]
        b = p.burst([p.fresh() for _ in range(45)]); time.sleep(.05)
        out["grid_beside_45"] = max(p.grid_during(b)); out["all_45"] = b.end()
        b = p.burst([p.fresh() for _ in range(8)]); time.sleep(.05)
        out["grid_beside_8"] = max(p.grid_during(b))
        newest = []
        for _ in range(3): b = p.burst([p.fresh(v) for v in views[1:] + views[:1]], gap=.2); b.end(); newest.append(b.ms[7])
        out["newest_of_8"] = sorted(newest)[1]
        known = p.fresh(); p.get(known)
        r = p.c.post(ctx.api + "/users/me/token", json={"description": "link", "scope": "READ", "resource_type": "picture_set", "resource_id": 1}); assert r.status_code == 200, r.text
        with httpx.Client(base_url=s.url, timeout=600, headers={"Authorization": "Bearer " + r.json()["token"]}) as guest:
            def shared():
                r = guest.get(ctx.api + p.fresh()); assert r.status_code == 200, r.text; return r.json()
            answers["guest"] = shared(); assert answers["guest"]["total"] < answers[""]["total"]
            for name, fn in (("cached_behind_4", lambda: p.get(known)), ("visitor_behind_4", shared)):
                b = p.burst([p.fresh() for _ in range(4)]); time.sleep(.05); out[name] = ctx.once(fn)[0]; b.end()
    out["_check"] = {k: h(v) for k, v in answers.items()}
    return out
