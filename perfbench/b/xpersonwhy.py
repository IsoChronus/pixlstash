"""People: how long a person's save takes during a large write, with and without other requests beside it."""
import contextlib
import io
import threading
import time
from _b import digest, extras
CLAIM = "a save during a large write takes as long as before when no other request is answered beside it"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=10),
    "large": dict(pictures=100_000, tags=10, embeddings=False, runs=10),
}
WRITES = True


def G(floor): return dict(role="guard", unit="ms", floor=floor)


METRICS = {k: G(300) for k in ("edit_quiet", "edit_beside", "bulk_quiet", "bulk_beside")} | {"wait_none": G(100), "wait_beside": G(100)}
# Persons 1 to 20 are in pictures, 21 to 30 in none. The other request always asks for the last one.
FACED, BARE, OTHER = 1, 21, 30


def seed(db, rng, case):
    extras(db, rng, case["pictures"])
    db.executemany("INSERT INTO character(id, name) VALUES(?, ?)", [(i, f"Person {i}") for i in range(21, 31)])


def png(i):
    """A small picture of its own for each upload; the same ones in both arms."""
    from PIL import Image
    im = Image.new("RGB", (64, 64), (i * 7 % 256, i * 13 % 256, 90)); b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def together(*jobs):
    """Threads for *jobs* and a function that waits for them; an error in one of them ends the run."""
    bad = []

    def safe(job):
        try: job()
        except BaseException as e: bad.append(e)

    t = [threading.Thread(target=safe, args=(j,)) for j in jobs]
    for x in t: x.start()

    def wait():
        for x in t: x.join()
        if bad: raise bad[0]
    return t, wait


def run(ctx):
    out, check = {}, {}
    with ctx.serve() as s:
        c, other = ctx.login(s), ctx.login(s)
        ids = [i for i in range(1, 2001) if i % 50]  # one picture in fifty is in the Scrapheap
        n = [0]

        def ok(r): assert r.status_code == 200, (r.request.url, r.status_code, r.text[:400]); return r.json()
        def edit(who, **body): return ok(c.patch(f"{ctx.api}/characters/{who}", json=body))

        def upload():
            n[0] += 1
            return ok(c.post(f"{ctx.api}/pictures/import", files=[("file", (f"up{n[0]}.png", png(n[0]), "image/png"))]))["task_id"]

        def imported(task):
            """Wait, off the clock, until the upload is in the library."""
            while (st := ok(c.get(f"{ctx.api}/pictures/import/status", params={"task_id": task})))["status"] == "in_progress": time.sleep(.05)
            assert st["status"] == "completed", st

        def beside(tag, act=None, probing=True):
            """(longest wait of the other request, ms of the write, ms of *act*); *act* starts 0.3 s into the write."""
            waits, stop, wrote = [], threading.Event(), {}

            def probe():
                while not stop.is_set():
                    t = time.perf_counter(); ok(other.get(f"{ctx.api}/characters/{OTHER}")); waits.append((time.perf_counter() - t) * 1e3); time.sleep(.02)

            def write():
                wrote["ms"], wrote["r"] = ctx.once(lambda: ok(writer.post(f"{ctx.api}/pictures/tags/bulk_add", json={"tag": tag, "picture_ids": ids})))

            # Signed in before the clock starts: a sign-in takes about 0.3 s, as long as the wait below.
            with contextlib.closing(ctx.login(s)) as writer, ctx.quiet():
                _, probed = together(*([probe] if probing else []))
                [w], written = together(write)
                time.sleep(.3); early = not w.is_alive()
                try: took, got = ctx.once(act) if act else (0, None)
                finally: w.join(); stop.set()
                written(); probed(); assert not early, "the write was over before the edit began"
            check[tag] = wrote["r"]["count"]; ctx.notes.setdefault("over100", {})[tag] = sum(x > 100 for x in waits)
            return max(waits, default=0), wrote["ms"], took, got

        edit(BARE, description="warm"); imported(upload()); beside("bench-warm")
        out["wait_none"], _, _, _ = beside("bench-none")
        save = lambda name: (lambda: edit(FACED, name=name))
        # Each way twice, in the order A B B A, so a drift over the run falls on both alike.
        got = {}
        for i, name in enumerate(("beside", "quiet", "quiet", "beside")):
            longest, bulk, took, _ = beside(f"bench-{name}-{i}", save(f"Saved {i}"), name == "beside")
            got.setdefault(f"bulk_{name}", []).append(bulk); got.setdefault(f"edit_{name}", []).append(took)
            if name == "beside": got.setdefault("wait_beside", []).append(longest)
        out |= {k: sum(v) / len(v) for k, v in got.items()}
        edit(FACED, name="Saved last")
        ctx.notes["ran"] = dict(uploads=n[0])

        check["people"] = digest(sorted((x["id"], x["name"], x["description"]) for x in ok(c.get(f"{ctx.api}/characters"))))
    import sqlite3
    db = sqlite3.connect(ctx.vault_file())
    check["pictures"] = db.execute("SELECT COUNT(*) FROM picture").fetchone()[0]
    check["tags"] = db.execute("SELECT tag, COUNT(*) FROM tag WHERE tag LIKE 'bench-%' GROUP BY 1 ORDER BY 1").fetchall()
    return {**out, "_check": check}
