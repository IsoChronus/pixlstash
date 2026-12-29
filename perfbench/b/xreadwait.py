"""Opening an import, stacking pictures and attaching a file to a project: alone, and while tags are added to many pictures. Also a filter, which the branch leaves as it is."""
import contextlib
import threading
import time
from _b import digest, extras
from xperson import png, together
CLAIM = "a drop, a stack change and a project attachment wait less while other changes are being saved"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=8),
    "middle": dict(pictures=20_000, tags=10, embeddings=False, runs=8),
    "large": dict(pictures=100_000, tags=10, embeddings=False, runs=10),
}
WRITES = True


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


ACTS = ("drop", "create", "add", "attach", "filter")
# busy_*: median of three tries of the same request 0.1, 0.3 and 0.6 s after two other clients began to save eight tag changes of 600 pictures, one after the other.
# max_*: the longest of those three tries.
# The server is measured after its start-up tasks have ended: until 29 Dec it was not, and with 100,000 pictures the scan of the library
# folder held the saves of either version for about 20 s, at a moment set by chance. The bench xreadscan measures that scan on purpose.
# Every try starts when the server is at rest. Until 29 Dec it did not: after each save the server looks up the caption file of every picture in a
# task of its own, on one of its 40 request threads. After 40 saves in a row all threads were taken and the next request, of either version,
# waited 2 to 4 minutes for one (seen in the probe xreadstall; PR 5200 removes those tasks).
# filter: claim until 29 Dec, when the branch stopped changing it (a rename moves files before it is committed).
# other_attach: the longest wait of an unrelated small request during busy_attach.
METRICS = {
    **{f"busy_{a}": dict(role="claim", unit="ms", need=1.2, floor=50) for a in ACTS[:-1]}, "busy_filter": G(50), "other_attach": dict(role="claim", unit="ms", need=1.2, floor=50),
    **{f"max_{a}": G(50) for a in ACTS}, **{f"{a}_ms": G(.5) for a in ACTS}, "writes_ms": G(50), "mem_top": G(1, "MiB"), "mem_rest": G(1, "MiB"),
}


def seed(db, rng, case):
    extras(db, rng, case["pictures"])


def run(ctx):
    out, check, api = {}, {}, ctx.api
    with ctx.serve("--settled") as s:
        c, writers = ctx.login(s), [ctx.login(s), ctx.login(s)]
        def ok(r): assert r.status_code == 200, (r.request.url, r.status_code, r.text[:400]); return r.json()
        # Pictures that are in no stack and not in the Scrapheap; each round takes three new ones.
        free = iter([i for i in range(1, 2001) if (i - 5) % 40 > 5 and i % 50])
        many = [i for i in range(1, 2001) if i % 50][:600]
        task = ok(c.post(f"{api}/pictures/import", files=[("file", ("one.png", png(1), "image/png"))]))["task_id"]
        while (st := ok(c.get(f"{api}/pictures/import/status", params={"task_id": task})))["status"] == "in_progress": time.sleep(.05)
        assert st["status"] == "completed", st
        source = max(x["id"] for x in ok(c.get(f"{api}/pictures", params={"sort": "IMPORTED_AT", "descending": "true", "limit": 5, "fields": "grid"})))
        stack, n = [0], [0]

        def drop(): return ok(c.post(f"{api}/pictures/import/staging", json={"set_id": 1, "character_id": 1, "project_id": 1}))["staging_id"]
        def undrop(sid): assert c.delete(f"{api}/pictures/import/staging/{sid}").status_code in (200, 204)
        def create(): r = ok(c.post(f"{api}/stacks", json={"picture_ids": [next(free), next(free)]})); stack[0] = r["id"]; return r
        def add(): return ok(c.post(f"{api}/stacks/{stack[0]}/members", json={"picture_ids": [next(free)]}))
        def attach(): n[0] += 1; return ok(c.post(f"{api}/projects/1/attachments", files={"file": (f"n{n[0]}.txt", b"notes " * 200, "text/plain")}))
        def filt(): return ok(c.post(f"{api}/pictures/plugins/brightness_contrast", json={"picture_ids": [source], "parameters": {"brightness": 1.1}}))
        act = dict(drop=drop, create=create, add=add, attach=attach, filter=filt)

        def alone(name, times):
            got = []
            for _ in range(times):
                ms, r = ctx.once(act[name]); got.append(ms)
                if name == "drop": undrop(r)
            return got

        for a in ACTS: alone(a, 2)
        rest, k = s.mem(), iter(range(10_000)); s.reset_peak()
        # A round makes a stack and adds to it, so the added picture always joins a stack of two.
        seen = {a: [] for a in ACTS}
        for _ in range(25):
            for a in ("drop", "create", "add", "attach"): seen[a] += alone(a, 1)
        seen["filter"] = alone("filter", 9)
        for a in ACTS: out[f"{a}_ms"] = sorted(seen[a])[len(seen[a]) // 2]
        ctx.notes["alone"] = {a: [round(x, 3) for x in v] for a, v in seen.items()}

        def calm():
            """Wait until the server has ended the work it queued after the last saves."""
            last, still, end = s.cpu(), 0, time.monotonic() + 900
            while still < 4:
                assert time.monotonic() < end, "the server did not come to rest"
                time.sleep(.25); now = s.cpu(); still = still + 1 if now - last < .02 else 0; last = now

        def beside(name, after):
            """(ms of the request, ms until all eight writes were saved)."""
            tags = [[f"bench-{next(k)}" for _ in range(4)] for _ in writers]
            def write(w, mine):
                for t in mine: assert ok(w.post(f"{api}/pictures/tags/bulk_add", json={"tag": t, "picture_ids": many}))["count"] == len(many)
            t0 = time.perf_counter()
            _, wait = together(*[lambda w=w, m=m: write(w, m) for w, m in zip(writers, tags)])
            time.sleep(after)
            try: ms, r = ctx.once(act[name])
            finally: wait()
            return ms, (time.perf_counter() - t0) * 1e3, r

        writes = []
        for a in ACTS:
            waits, other = [], []
            for after in (.1, .3, .6):
                calm()
                with (ctx.loop_probe(s) if a == "attach" else ctx.quiet()) as w: ms, all_ms, r = beside(a, after)
                if a == "attach": other.append(w.longest)
                if a == "drop": undrop(r)
                waits.append(ms); writes.append(all_ms)
            out[f"busy_{a}"], out[f"max_{a}"] = sorted(waits)[1:]; ctx.notes[f"busy_{a}"] = [round(x, 1) for x in waits]
            if other: out["other_attach"] = sorted(other)[1]
        out["writes_ms"] = sorted(writes)[len(writes) // 2]
        calm()
        out["mem_top"], out["mem_rest"] = s.mem("VmHWM") - rest, s.mem() - rest
        check["stack"] = len(ok(c.get(f"{api}/stacks/{stack[0]}"))["picture_ids"]); check["files"] = n[0]
        check["attached"] = digest(sorted(x["original_filename"] for x in ok(c.get(f"{api}/projects/1/attachments"))))
        for x in (c, *writers): x.close()
    import sqlite3
    with contextlib.closing(sqlite3.connect(ctx.vault_file())) as db:
        for t in ("picture", "picturestack", "projectattachment"): check[t] = db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        check["tags"] = db.execute("SELECT COUNT(*), COUNT(DISTINCT tag) FROM tag WHERE tag LIKE 'bench-%'").fetchone()
    return {**out, "_check": check}
