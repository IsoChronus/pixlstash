"""Writes that a person starts: import, bulk tag change, Scrapheap, restore, delete forever; and the first start after the update."""
import io, sqlite3, time, zipfile
from _a import ok


def settle(s):
    """Wait until the server process does nothing any more: work that a request left behind must not count for the next one."""
    calm, last = 0, s.cpu()
    while calm < 3: time.sleep(.15); c = s.cpu(); calm = calm + 1 if c - last < .02 else 0; last = c


def quiet_after(s, t0):
    """Milliseconds from *t0* until the server process did its last work."""
    last, seen = time.perf_counter(), s.cpu()
    while time.perf_counter() - last < .5:
        time.sleep(.03); c = s.cpu()
        if c > seen: last, seen = time.perf_counter(), c
    return (last - t0) * 1e3


def zip_of(n, tags=20, side=96, first=0, text=None):
    """*n* small generated pictures in a zip file, each with a tag list beside it; *text* is the workflow data inside them."""
    import numpy as np
    from PIL import Image, PngImagePlugin
    out = io.BytesIO(); rng = np.random.default_rng(7 + first)
    with zipfile.ZipFile(out, "w") as z:
        for k in range(first, first + n):
            b = io.BytesIO(); info = PngImagePlugin.PngInfo()
            if text: info.add_text("prompt", text)
            Image.fromarray(rng.integers(0, 255, (side, side, 3), dtype=np.uint8)).save(b, "png", pnginfo=info); z.writestr(f"new_{k:05}.png", b.getvalue())
            if tags: z.writestr(f"new_{k:05}.txt", ", ".join(f"kind {(k * 7 + q * q) % 400:03}" for q in range(tags)))
    return out.getvalue()


def send_zip(c, api, data):
    """Import a zip and wait for the end: milliseconds, and how many came in."""
    t = time.perf_counter(); job = ok(c.post(api + "/pictures/import", files=[("file", ("new.zip", data, "application/zip"))]))["task_id"]
    while (r := ok(c.get(api + "/pictures/import/status", params={"task_id": job})))["status"] == "in_progress": time.sleep(.02)
    assert r["status"] == "completed" and not r["failed_count"], r; return (time.perf_counter() - t) * 1e3, r["imported_count"]


def staged(c, api, data):
    """Import a zip as the web page does, upload and then commit: milliseconds from the commit until it is done."""
    job = ok(c.post(api + "/pictures/import/staging", json={"total_files": 1}))["staging_id"]; path = f"{api}/pictures/import/staging/{job}"
    ok(c.post(path + "/files", files=[("file", ("new.zip", data, "application/zip"))]))
    t = time.perf_counter(); ok(c.post(path + "/commit"))
    while (r := ok(c.get(path + "/status")))["stage"] not in ("completed", "failed", "cancelled"): time.sleep(.02)
    assert r["stage"] == "completed", r; return (time.perf_counter() - t) * 1e3


def thousands(ids): return [ids[i:i + 1000] for i in range(0, len(ids), 1000)]  # the limit of one request


def to_scrapheap(c, api, ids):
    for part in thousands(ids): assert ok(c.request("DELETE", api + "/pictures", json={"picture_ids": part}))["deleted_count"] == len(part)


def from_scrapheap(c, api, ids): assert ok(c.post(api + "/pictures/scrapheap/restore", json={"picture_ids": ids}))["restored_count"] == len(ids)


def forever(c, api, ids):
    token = ok(c.post(api + "/pictures/scrapheap/delete-preview", json={"ids": ids}))["confirm_token"]
    assert ok(c.request("DELETE", api + "/pictures/scrapheap", json={"ids": ids, "confirm_token": token}))["deleted_count"] == len(ids)


def first_start(ctx, undo, revision, down):
    """Seconds of a start that finds the library as it was before the update. *undo*: SQL that takes the change off again."""
    db = sqlite3.connect(ctx.vault_file())
    if db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == revision:
        for q in undo: db.execute(q)
        db.execute("UPDATE alembic_version SET version_num=?", (down,))
    db.commit(); db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); db.close()
    t = time.perf_counter()
    with ctx.server(): return (time.perf_counter() - t) * 1e3


def before(ctx, revision):
    """The revision before the PR's own, read from the PR's file (the base arm has none and needs none)."""
    import os, re
    f = os.path.join(ctx.code, f"pixlstash/migrations/versions/{revision}.py")
    return re.search(r'^down_revision.*?"(.+)"', open(f).read(), re.M)[1] if os.path.exists(f) else ""
