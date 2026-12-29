"""People: a person is saved, or a picture saved from ComfyUI, while a tag is added to 2,000 pictures."""
import contextlib
import io
import threading
import time
from _b import digest, extras
CLAIM = "saving a person, or saving a picture from ComfyUI, during a large write no longer stops every other request"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=6),
    "large": dict(pictures=100_000, tags=10, embeddings=False, runs=10),
}
WRITES = True


def G(floor): return dict(role="guard", unit="ms", floor=floor)


METRICS = {
    "wait_person": dict(role="claim", unit="ms", need=3, floor=300), "wait_upload": dict(role="claim", unit="ms", need=3, floor=300),
    "wait_none": G(100), "edit_during": G(300), "bulk": G(300),
    "rename": G(20), "describe": G(20), "upload": G(20), "burst": G(50),
}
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

        def beside(tag, act=None):
            """(longest wait of the other request, ms of the write, ms of *act*); *act* starts 0.3 s into the write."""
            waits, stop, wrote = [], threading.Event(), {}

            def probe():
                while not stop.is_set():
                    t = time.perf_counter(); ok(other.get(f"{ctx.api}/characters/{OTHER}")); waits.append((time.perf_counter() - t) * 1e3); time.sleep(.02)

            def write():
                wrote["ms"], wrote["r"] = ctx.once(lambda: ok(writer.post(f"{ctx.api}/pictures/tags/bulk_add", json={"tag": tag, "picture_ids": ids})))

            # Signed in before the clock starts: a sign-in takes about 0.3 s, as long as the wait below.
            with contextlib.closing(ctx.login(s)) as writer, ctx.quiet():
                _, probed = together(probe)
                [w], written = together(write)
                time.sleep(.3); early = not w.is_alive()
                try: took, got = ctx.once(act) if act else (0, None)
                finally: w.join(); stop.set()
                written(); probed(); assert not early, "the write was over before the edit began"
            check[tag] = wrote["r"]["count"]; ctx.notes.setdefault("over100", {})[tag] = sum(x > 100 for x in waits)
            return max(waits), wrote["ms"], took, got

        edit(BARE, description="warm"); imported(upload()); beside("bench-warm")
        out["wait_none"], _, _, _ = beside("bench-none")
        out["wait_person"], out["bulk"], out["edit_during"], _ = beside("bench-person", lambda: edit(FACED, name="Saved during the write"))
        out["wait_upload"], _, ctx.notes["upload_during"], task = beside("bench-upload", upload)
        imported(task)

        k = iter(range(10_000))
        out["rename"] = ctx.time(lambda: edit(FACED, name=f"Name {next(k)}"), n=15)
        out["describe"] = ctx.time(lambda: edit(BARE, description=f"Text {next(k)}"), n=31)

        def burst():
            texts = [f"Text {next(k)}" for _ in range(6)]
            together(*[lambda i=i, t=t: edit(BARE + i, description=t) for i, t in enumerate(texts)])[1]()

        out["burst"] = ctx.time(burst, n=9)

        times = []
        for _ in range(9):
            ms, task = ctx.once(upload); times.append(ms); imported(task)
        out["upload"] = sorted(times)[4]
        ctx.notes["ran"] = dict(uploads=n[0])

        check["people"] = digest(sorted((x["id"], x["name"], x["description"]) for x in ok(c.get(f"{ctx.api}/characters"))))
    import sqlite3
    db = sqlite3.connect(ctx.vault_file())
    check["pictures"] = db.execute("SELECT COUNT(*) FROM picture").fetchone()[0]
    check["tags"] = db.execute("SELECT tag, COUNT(*) FROM tag WHERE tag LIKE 'bench-%' GROUP BY 1 ORDER BY 1").fetchall()
    return {**out, "_check": check}
