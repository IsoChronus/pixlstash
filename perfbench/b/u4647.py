"""Reads by a list of keys use the index of the key instead of walking every kept picture."""
from _b import Reads, digest, extras, page, server
CLAIM = "some reads by a list of keys use the key index instead of walking all kept pictures (the PR checked plans, it gives no time)"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=6),
    "large": dict(pictures=100_000, tags=5, embeddings=False, runs=10),
    # every picture is in a stack of four and one workflow made 95 % of the pictures: the key lists cover most of the library
    "keys_cover_all": dict(pictures=100_000, tags=5, embeddings=False, runs=10, full=True),
}
WRITES = True
C, G = dict(role="claim", unit="ms", need=1.2, floor=5), dict(role="guard", unit="ms", floor=10)
CLAIMS = ("grid_200", "set_view", "stack_expand", "recipe_few", "recipe_best", "pinned", "instances", "import_match", "add_to_set")
GUARDS = ("grid_5000", "recipe_all", "recipe_best_all", "credit", "likeness_groups", "likeness_groups_scrapheap", "visitor", "scrapheap")
METRICS = {**{k: C for k in CLAIMS}, **{k: G for k in GUARDS}, "grid_200_ksteps": dict(role="claim", unit="ksteps", need=1.2, floor=20)}


def seed(db, rng, case):
    n, full = case["pictures"], case.get("full")
    extras(db, rng, n, stack_every=4 if full else 40, wf0="id % 20 != 0" if full else "id % 3 = 0")
    db.executemany("INSERT INTO picturelikeness(picture_id_a, picture_id_b, likeness, metric) VALUES(?, ?, ?, 'clip')", [(p, p + 1, .97) for p in range(1, 2000, 2)] + [(p, p + 50, .97) for p in range(50, 1000, 100)])


def run(ctx):
    import sqlite3
    from pixlstash.services import import_dedup_service as dup, saved_recipe_service as looks, workflow_library_service as lib
    from pixlstash.services.stack_membership import expand_picture_ids_to_stacks as expand
    db = sqlite3.connect(ctx.vault_file()); q = lambda s: [x[0] for x in db.execute(s)]
    hashes = q("SELECT DISTINCT workflow_structural_hash FROM picture WHERE workflow_structural_hash IS NOT NULL ORDER BY 1")
    few, shas = hashes[-3:], q("SELECT pixel_sha FROM picture WHERE id % 977 = 1 ORDER BY id LIMIT 60")
    keys = db.execute("SELECT pixel_sha, size_bytes FROM picture WHERE id % 97 = 1 ORDER BY id LIMIT 200").fetchall(); db.close()
    with server(ctx) as (srv, c):
        r = Reads(ctx, c)
        def task(name, fn, *args, n=5, keep=repr):
            go = lambda: srv.vault.db.run_immediate_read_task(fn, *args)
            r.check[name] = digest(keep(go())); r.out[name] = ctx.time(go, n=n)
        r.add("grid_200", page(sort="DATE"), n=9); r.steps("grid_200", page(sort="DATE")); r.add("grid_5000", page(limit=5000, sort="DATE"), n=3)
        r.add("set_view", "/picture_sets/3", n=3); r.add("visitor", page(sort="DATE"), client=ctx.visitor(srv, c)); r.add("scrapheap", page("&only_deleted=true", sort="DATE"))
        task("stack_expand", expand, list(range(1, 201)), keep=sorted)
        task("recipe_few", lib.recipe_activity, few, keep=lambda v: sorted(map(repr, v.items()))); task("recipe_all", lib.recipe_activity, hashes, keep=lambda v: sorted(map(repr, v.items())))
        task("recipe_best", lib.best_picture_ids, few, 8); task("recipe_best_all", lib.best_picture_ids, [h for h in hashes if h.startswith("wf0")], 8, n=3)
        task("instances", lib.instance_hashes_for_variants, few, None, 300, keep=sorted); task("pinned", lib.oldest_kept_by_pixel_sha, shas, keep=lambda v: sorted(v.items()))
        task("import_match", lambda s: dup.load_match_candidates_in_session(s, [tuple(k) for k in keys], include_deleted=False), keep=lambda v: sorted(map(repr, v.items())))
        task("credit", looks.credit_groups_in_session, few, keep=lambda v: sorted(map(repr, v)))
        r.add("likeness_groups", "/pictures/likeness-groups?threshold=0.95", n=3); r.add("likeness_groups_scrapheap", "/pictures/likeness-groups?threshold=0.95&only_deleted=true", n=3)
        out = r.done(); took = []
        for k in range(3):
            ms, a = ctx.once(lambda: c.post(ctx.api + "/picture_sets/9/members", json={"picture_ids": list(range(301 + 100 * k, 401 + 100 * k))})); assert a.status_code == 200, a.text; took.append(ms)
        out["add_to_set"] = sorted(took)[1]; out["_check"]["add_to_set"] = digest(sorted(p["id"] for p in r.get("/picture_sets/9")["pictures"]))
        return out
