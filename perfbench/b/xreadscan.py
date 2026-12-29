"""The same requests as xreadwait, sent while the scan of the library folder reads the known pictures.

That scan runs after every start, after an import into the library folder and every five minutes. It reads every picture row in one queued
task, and a request that has to save something waits behind it in either version. This bench shows whether a request waits longer there."""
import sys
import time
from _b import digest, extras, server
from one import settle
from xperson import png, together
CLAIM = "a drop does not wait for the scan of the library folder, and no other request waits longer"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=8),
    "middle": dict(pictures=20_000, tags=10, embeddings=False, runs=8),
    "large": dict(pictures=100_000, tags=10, embeddings=False, runs=10),
}
WRITES = True


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


ACTS = ("drop", "create", "add", "attach", "filter")
# scan_*: median of three tries, scan_max_*: the longest of them. All five requests are sent at once, as soon as the scan's read runs.
METRICS = {
    "scan_drop": dict(role="claim", unit="ms", need=1.2, floor=5), **{f"scan_{a}": G(5) for a in ACTS[1:]}, **{f"scan_max_{a}": G(5) for a in ACTS},
}


def seed(db, rng, case):
    extras(db, rng, case["pictures"])


def reading():
    """Whether some thread is inside the scan's read of the known pictures now."""
    for f in sys._current_frames().values():
        while f is not None:
            if f.f_code.co_name == "fetch_existing": return True
            f = f.f_back
    return False


def run(ctx):
    from pixlstash.tasks import TaskType
    out, check, api = {}, {}, ctx.api
    with server(ctx, keep=("REFERENCE_FOLDER_SCAN",)) as (srv, c):
        v = srv.vault; finder, runner = v._planner_work_finders[TaskType.REFERENCE_FOLDER_SCAN], v._task_runner
        def ok(r): assert r.status_code == 200, (r.request.url, r.status_code, r.text[:400]); return r.json()
        free = iter([i for i in range(1, 2001) if (i - 5) % 40 > 5 and i % 50])
        settle(runner)
        task = ok(c.post(f"{api}/pictures/import", files=[("file", ("one.png", png(1), "image/png"))]))["task_id"]
        while (st := ok(c.get(f"{api}/pictures/import/status", params={"task_id": task})))["status"] == "in_progress": time.sleep(.05)
        assert st["status"] == "completed", st
        source = max(x["id"] for x in ok(c.get(f"{api}/pictures", params={"sort": "IMPORTED_AT", "descending": "true", "limit": 5, "fields": "grid"})))
        stack, n, drops = ok(c.post(f"{api}/stacks", json={"picture_ids": [next(free), next(free)]}))["id"], [0], []

        def drop(): drops.append(ok(c.post(f"{api}/pictures/import/staging", json={"set_id": 1, "character_id": 1, "project_id": 1}))["staging_id"])
        def create(two): ok(c.post(f"{api}/stacks", json={"picture_ids": two}))
        def add(one): ok(c.post(f"{api}/stacks/{stack}/members", json={"picture_ids": [one]}))
        def attach(): n[0] += 1; ok(c.post(f"{api}/projects/1/attachments", files={"file": (f"n{n[0]}.txt", b"notes " * 200, "text/plain")}))
        def filt(): ok(c.post(f"{api}/pictures/plugins/brightness_contrast", json={"picture_ids": [source], "parameters": {"brightness": 1.1}}))

        seen = {a: [] for a in ACTS}
        ctx.notes["scan"] = []
        for _ in range(4):
            settle(runner)
            finder.mark_root_due(); v._work_planner.wake()
            end = time.monotonic() + 60
            while not reading():
                assert time.monotonic() < end, "the scan did not start"
                time.sleep(.001)
            t0 = time.perf_counter()
            two, one = [next(free), next(free)], next(free)
            jobs = dict(drop=drop, create=lambda: create(two), add=lambda: add(one), attach=attach, filter=filt)
            def timed(a, job): job(); seen[a].append((time.perf_counter() - t0) * 1e3)
            _, wait = together(*[lambda a=a, j=j: timed(a, j) for a, j in jobs.items()])
            while reading(): time.sleep(.001)
            ctx.notes["scan"].append(round((time.perf_counter() - t0) * 1e3, 1)); wait()
            c.delete(f"{api}/pictures/import/staging/{drops.pop()}")
        ctx.notes["seen"] = {a: [round(x, 1) for x in w] for a, w in seen.items()}
        for a, w in seen.items():
            w = sorted(w[1:])  # The first try also pays for work that is done once.
            out[f"scan_{a}"], out[f"scan_max_{a}"] = w[1], w[2]
        check["stack"], check["files"] = len(ok(c.get(f"{api}/stacks/{stack}"))["picture_ids"]), n[0]
    return {**out, "_check": digest(check)}
