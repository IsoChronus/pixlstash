"""How many pictures still need their ComfyUI data read: the Tasks tab counts them on every poll. The price is one more index on the picture table."""
from _a import h, ok
from _a_write import before, first_start, from_scrapheap, send_zip, settle, to_scrapheap, zip_of
CLAIM = "the count no longer goes through every picture that is not in the Scrapheap (the PR makes no claim about time)"
WRITES = True
LIB = dict(tags=5, embeddings=False, faces=0)
CASES = {
    "small": dict(pictures=2000, change=500, news=50, runs=6, **LIB),
    "large": dict(pictures=100_000, change=5000, news=300, runs=10, **LIB),  # every picture was read: nothing waits, the usual state
    "all_wait": dict(pictures=100_000, change=5000, news=300, wait=1, runs=8, **LIB),  # the worst shape: every picture waits, so the index holds them all and each write changes it
}
G, W = dict(role="guard", unit="ms", floor=10), dict(role="guard", unit="ms", floor=100)
METRICS = {
    "count": dict(role="claim", unit="ms", need=2, floor=5),
    "progress": dict(role="claim", unit="ms", need=1.1, floor=10),  # the whole poll, GET /workers/progress, which makes about 30 such counts
    "count_all_wait": G, "progress_all_wait": G,
    "import": W, "import_read": W, "bin": W, "restore": W, "first_start": dict(role="guard", unit="ms", floor=1000),
}
NAME = "0176_add_comfyui_models_missing_index"


def seed(db, rng, case): db.execute("UPDATE picture SET comfyui_models=" + ("NULL" if case.get("wait") else "coalesce(comfyui_models, '[]')"))  # the reading task writes [] for a picture without ComfyUI data


def run(ctx):
    import json, time
    from _a_models import graph
    from _a_score import look, until
    k, out = ctx.case, {}; n, tail = k["pictures"], "_all_wait" if k.get("wait") else ""
    out["first_start"] = first_start(ctx, ["DROP INDEX IF EXISTS ix_picture_comfyui_models_missing"], NAME, before(ctx, NAME))
    with ctx.server() as (srv, c):
        count = lambda: srv.vault.db.run_immediate_read_task(srv.vault._count_missing_comfyui_extraction, set())
        poll = lambda: ok(c.get(ctx.api + "/workers/progress"))["workers"]
        out["count" + tail], out["progress" + tail] = ctx.time(count, 9), ctx.time(poll, 5)
        seen = {w: (v.get("total"), v.get("missing"), v.get("remaining")) for w, v in poll().items()}; answers = dict(count=count(), poll=h(seen)); assert answers["count"] == (n if tail else 0)
    # Writes, with the task that reads the ComfyUI data running (it does not run while everything waits: those pictures have no files).
    with ctx.serve(*([] if tail else ["--keep=COMFYUI_EXTRACTION"])) as s:
        c, api, q = ctx.login(s), ctx.api, look(ctx); ids = list(range(1, k["change"] + 1))
        data = zip_of(k["news"], 0, text=json.dumps(graph(7, "here_001.safetensors", 20, "lora_001.safetensors"))); settle(s)
        t0 = time.perf_counter(); out["import"], got = send_zip(c, api, data); assert got == k["news"]
        if not tail:
            until(lambda: q("SELECT count(*) FROM picture WHERE id>? AND comfyui_models IS NOT NULL AND workflow_hash_version IS NOT NULL", n)[0][0] == got, t0, 300)
            out["import_read"] = (time.perf_counter() - t0) * 1e3
        settle(s); answers["models"] = [r[0] for r in q("SELECT DISTINCT comfyui_models FROM picture WHERE id>?", n)]
        for name, fn in (("bin", to_scrapheap), ("restore", from_scrapheap)): out[name] = ctx.once(lambda: fn(c, api, ids))[0]; settle(s); answers[name] = q("SELECT count(*) FROM picture WHERE deleted=1")[0][0]
    return dict(out, _check=answers)
