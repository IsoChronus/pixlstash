"""ComfyUI runs: what the queue checks of all waiting runs cost."""
from _areaF import Fake, now, ticker, trim
CLAIM = "every waiting run checked the queue every thirty seconds for itself, and each answer holds the whole queue: a batch of 200 runs asked for the same large answer 200 times; now they share one check"
LIBRARY = False
CASES = {
    "one": dict(waiting=1, nodes=40, wait=3, runs=6),        # a single run: nothing to share
    "batch20": dict(waiting=20, nodes=40, wait=30, runs=6),  # the product's own thirty seconds and one second
    "batch200": dict(waiting=200, nodes=40, wait=30, runs=6),
    "stop200": dict(waiting=200, nodes=40, wait=30, stop=True, runs=6),  # one run of the batch is stopped: every other run looks at the queue at once
    "removed": dict(waiting=2, nodes=40, wait=4, removed=True, runs=3),  # somebody else takes a prompt off the queue: the PR says it can be noticed later; the clock decides, so it hardly varies
}
METRICS = {
    "queue_requests": dict(role="claim", need=5, unit="requests", floor=5), "queue_mb": dict(role="claim", need=5, unit="MB", floor=10),
    "cpu": dict(role="claim", need=1.3, unit="ms", floor=300), "peak": dict(role="claim", need=1.3, unit="MiB", floor=20), "others_wait": dict(role="claim", need=1.3, unit="ms", floor=50),
    "history_requests": dict(role="guard", unit="requests", floor=100), "all_done": dict(role="guard", unit="ms", floor=500),
    "one_requests": dict(role="guard", unit="requests", floor=0), "one_cpu": dict(role="guard", unit="ms", floor=20), "noticed": dict(role="guard", unit="ms", floor=500),
}


def run(ctx):
    import threading, time
    from pixlstash.services import comfyui_service as S
    c = ctx.case; n, wait = c["waiting"], c["wait"]; ids = [f"example-{i:04}" for i in range(n)]; out = {}
    graph = {str(k): dict(class_type=f"ExampleNode{k}", inputs=dict(text="a prompt of ordinary length, " * 8, seed=k * 7919, model=[str(k - 1), 0], strength=.75)) for k in range(c["nodes"])}
    def queue(names): return dict(queue_running=[[0, names[0], graph, {"client_id": "example"}, ["9"]]] if names else [], queue_pending=[[i, p, graph, {"client_id": "example"}, ["9"]] for i, p in enumerate(names[1:], 1)])
    finished = {"$ID": dict(status=dict(status_str="success", completed=True, messages=[]), outputs={"9": dict(images=[dict(filename="$ID.png", subfolder="", type="output")])})}
    with Fake() as f:
        f.rule("/queue", body=queue(ids)); f.rule("/history/", body="{}")
        ends, took = {}, {}
        def follow(i, late=0.0):
            time.sleep(late); t = now()
            try: ends[ids[i]] = [x["filename"] for x in S._wait_for_comfyui_outputs(f.url, ids[i], None, timeout_s=wait)[0]]
            except S.ComfyUIRunStopped: ends[ids[i]] = "stopped"
            took[i] = now() - t
        if c.get("removed"):  # the second run starts just before the first one looks at the queue, so it goes by a look that is almost one wait old
            ts = [threading.Thread(target=follow, args=(0,)), threading.Thread(target=follow, args=(1, wait - .4))]
            t0 = now(); [t.start() for t in ts]; time.sleep(wait + 1.8); gone = now(); f.rule("/queue", body=queue(ids[:1])); ts[1].join(); out["noticed"] = (now() - gone) * 1e3
            f.rule("/history/", body=finished); ts[0].join(); out["_check"] = ends; return out
        ts = [threading.Thread(target=follow, args=(i,)) for i in range(n)]
        trim(); c0 = time.process_time()
        with ctx.peak() as p, ticker() as tick:
            t0 = now(); [t.start() for t in ts]
            if c.get("stop"): time.sleep(2); S._queue_cleared += 1; time.sleep(8)  # what stop_runs() does after it took a run off the queue
            else: time.sleep(wait + 6)  # past one look of every run
            seen = f.seen(); f.rule("/history/", body=finished); end = now(); [t.join() for t in ts]; done = (now() - end) * 1e3
        cpu = (time.process_time() - c0) * 1e3; q = seen["/queue"]
        ctx.notes.update(seen=seen, seconds=now() - t0, late_ms=tick.late)
        if n == 1: out.update(one_requests=q[0], one_cpu=cpu, all_done=done)
        else: out.update(queue_requests=q[0], queue_mb=q[1] / 1e6, cpu=cpu, peak=p.mib, others_wait=tick.longest, history_requests=seen["/history/"][0], all_done=done)
    out["_check"] = ends
    return out
