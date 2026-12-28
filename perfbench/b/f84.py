"""The list of training runs, which the Training runs page asks for every 5 seconds: without the loss curve of each run."""
from _a import DAY, h, ok
CLAIM = "40 runs of 5,000 steps: about 8 MB of curves are no longer read; reading the list took 16.1 ms and now 2.5 ms"
LIB = dict(pictures=2000, faces=0, embeddings=False)  # the pictures have no part in this
CASES = {
    "small": dict(train=3, points=1000, runs=6, **LIB),
    "large": dict(train=40, points=5000, runs=10, **LIB),  # the PR's own size
    "bare": dict(train=40, points=0, runs=10, **LIB),  # the worst shape for the change: runs that stopped before the first step, so there is nothing to leave out
}
G = dict(role="guard", unit="ms", floor=3)
METRICS = {
    "read": dict(role="claim", unit="ms", need=3, floor=5),  # the function that the PR measured
    "page": dict(role="claim", unit="ms", need=1.2, floor=5),  # the whole request
    "page_of_set": dict(role="claim", unit="ms", need=1.2, floor=5),  # the runs of one set (half of them)
    "read_bare": G, "page_bare": G, "one_run": G, "status": G,
}


def prepare(ctx):
    import json, random
    k, r = ctx.case, random.Random(5)
    with ctx.server() as (srv, c), srv.hub.transaction() as db:
        for i in range(k["train"]):
            curve = json.dumps([dict(step=s, loss=round(.02 + r.random() * .1, 17)) for s in range(1, k["points"] + 1)])
            row = dict(uuid=f"00000000-0000-4000-8000-{i:012}", library_uuid=srv.vault.library_uuid, name=f"Run {i}", status="completed", set_id=1 + i % 2, base_model="sdxl", trigger_word=f"bench{i}",
                       resolved_profile=json.dumps({f"key_{q}": q for q in range(60)}), rendered_config="a line of the config file\n" * 80, dataset_picture_ids=json.dumps(list(range(1, 201))),
                       step=k["points"], total_steps=5000, loss_curve=curve if k["points"] else None, sample_image_paths=json.dumps([f"sample_{q}.jpg" for q in range(60)]), log_tail="a line of the log\n" * 100,
                       created_at=DAY.replace("08:", f"{i % 24:02}:"), started_at=DAY, completed_at=DAY)
            db.execute(f"INSERT INTO training_run({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))


def run(ctx):
    from pixlstash.hub import training_runs
    a, tail = ctx.api + "/training/jobs", "" if ctx.case["points"] else "_bare"
    with ctx.server() as (srv, c):
        get = lambda p="": ok(c.get(a + p)); page = get(); assert len(page) == ctx.case["train"]; one = page[0]["id"]
        out = {"read" + tail: ctx.time(lambda: training_runs.list_runs(srv.hub, srv.vault.library_uuid), 15), "page" + tail: ctx.time(get, 15),
               "page_of_set": ctx.time(lambda: get("?set_id=1"), 15), "one_run": ctx.time(lambda: get(f"/{one}"), 15), "status": ctx.time(lambda: get(f"/{one}/status"), 15)}
        if tail: out.pop("page_of_set")
        out["_check"] = [h(page), h(get("?set_id=1")), h(get(f"/{one}")), h(get(f"/{one}/status"))]
    return out
