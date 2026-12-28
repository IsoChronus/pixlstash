"""Bulk tag change with caption files switched off (the default): no database task per picture any more."""
from _a import h, ok
from _a_write import quiet_after, settle
CLAIM = "adding a tag to 400 pictures ran 1,654 statements, 400 database tasks came from the caption lookup; now 0 tasks and one read (the PR says: no timing measured)"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=20, change=1000, embeddings=False, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=20, change=5000, embeddings=False, faces=0, runs=10),
    # The worst shape for the change: the library keeps caption files, so the read comes on top of the same work per picture.
    "caption_files_on": dict(pictures=2000, tags=20, change=1000, sync=1, embeddings=False, faces=0, runs=6),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=100), dict(role="guard", unit="ms", floor=50)
METRICS = {
    "statements": dict(role="claim", unit="", need=2, floor=500),  # one bulk add to 400 pictures
    "add_done": C, "restore_request": C,  # until the server is quiet again; an undo that does the lookups inside its request
    "add_request": G, "remove_request": G, "one_tag_right_after": G, "add_done_with_files": G, "restore_with_files": G,
}


def seed(db, rng, case):
    if case.get("sync"): db.execute("UPDATE library_settings SET sync_tags=1"); assert db.execute("SELECT count(*) FROM library_settings WHERE sync_tags=1").fetchone()[0] == 1


def prepare(ctx):
    """The scan at the start of the server writes the caption files that do not exist yet, some seconds of work: do that once, before the runs."""
    import time
    if not ctx.case.get("sync"): return
    with ctx.server(keep=("REFERENCE_FOLDER_SCAN",)):
        end = time.monotonic() + 300
        while files(ctx)[0] < ctx.case["pictures"]: assert time.monotonic() < end, files(ctx); time.sleep(.5)
        time.sleep(2)


def run(ctx):
    import time
    n, sync, out = ctx.case["change"], ctx.case.get("sync"), {}
    ids = [p for p in range(1, ctx.case["pictures"]) if p % 50][:n]
    def bulk(c, which, tag, ids): return ok(c.post(f"{ctx.api}/pictures/tags/bulk_{which}", json={"tag": tag, "picture_ids": ids}))
    if sync: known(ctx)
    with ctx.server() as (srv, c):
        with ctx.sql() as q: assert bulk(c, "add", "counted", ids[:400])["count"] == 400
        if not sync: out["statements"] = q.n
    with ctx.serve() as s:
        c = ctx.login(s); settle(s)
        t0 = time.perf_counter(); bulk(c, "add", "one more", ids); out["add_request"] = (time.perf_counter() - t0) * 1e3
        def one(k): return ctx.once(lambda: ok(c.post(f"{ctx.api}/pictures/{ids[k]}/tags", json={"tag": "by hand"})))[0]
        done = quiet_after(s, t0); out["add_done_with_files" if sync else "add_done"] = done
        out["remove_request"] = ctx.once(lambda: bulk(c, "remove", "one more", ids))[0]
        out["one_tag_right_after"] = sorted(one(k) for k in range(5))[2]; settle(s)
        pairs = [dict(picture_id=p, tag="one more", source="human") for p in ids[:1000]]
        out["restore_with_files" if sync else "restore_request"], r = ctx.once(lambda: ok(c.post(ctx.api + "/pictures/impossible-tags/restore", json={"pairs": pairs}))); assert r["restored"] == len(pairs)
        settle(s); names = lambda p: sorted(t["tag"] for t in ok(c.get(f"{ctx.api}/pictures/{p}/tags"))["tags"])
        out["_check"] = dict(tags=h([names(p) for p in ids[:20] + ids[-20:]]), files=files(ctx))
    if sync:
        import sqlite3
        kept = sqlite3.connect(ctx.vault_file()).execute("SELECT count(*) FROM tag WHERE tag='counted'").fetchone()[0]
        assert out["_check"]["files"][0] == ctx.case["pictures"] and kept == 400, (out["_check"], kept)
    return out


def known(ctx):
    """The harness copies the library without the dates of the files, so each caption file would look edited outside PixlStash
    and the scan at the start of the server would read it in again in the middle of the tag change: record the dates of the copies."""
    import os, sqlite3
    db = sqlite3.connect(ctx.vault_file()); rows = db.execute("SELECT id, tags_file FROM picture WHERE tags_file IS NOT NULL").fetchall()
    assert len(rows) == ctx.case["pictures"], len(rows)
    db.executemany("UPDATE picture SET tags_file_mtime=? WHERE id=?", [(os.stat(f).st_mtime, p) for p, f in rows]); db.commit(); db.close()


def files(ctx):
    """How many caption files lie in the library, and a hash of what they say."""
    import glob, os
    found = sorted(glob.glob(os.path.join(ctx.lib, "**", "bench_*.txt"), recursive=True))
    return [len(found), h([(os.path.basename(f), open(f).read()) for f in found])]
