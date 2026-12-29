"""Moving a library onto its folder layout: the count of the dialog, one pass of the move, and the undo of a pass."""
import os, threading, time
from _areaD import events, live_lib, ref_dir, rows
from _b import digest, extras, put, server
from xclheap import heap
import ctypes
from xperson import together
from xsmart import rss
CLAIM = "undoing a layout move of pictures that were looked at in full size answers sooner, and the layout dialog counts a library sooner"
# *own*: so many pictures are the library's own, each with a file. They are flat, and the layout wants all of them elsewhere.
# The rest is in a reference folder, which the layout leaves alone, and is there for the size of the picture table.
# *viewed*: so many of the 200 pictures of a pass were looked at before the undo. All 200 in "large", as the hypothesis says: the claim
# of the undo is judged there. "twenty" is the same library with 20 of them, because the gain grows with this number.
# *block*: so many pictures in a row belong to one project and one set, as pictures of one import do. "one folder each" is
# the shape in which remembering a folder cannot help.
# Added after the run real10 was started and before its figures were read, for the rule that nothing may get slower or heavier at any
# size: "middle", "one existing folder each" (as "one folder each", but every folder is there already, *made*), the four memory
# metrics, and 20 pairs instead of 6 in the two small cases. The other cases, the needs and the floors are as they were.
# Added on 2026-12-28 for two losses that a review found and no case had; the cases above them are untouched, and the two new ones
# have figures of their own only. *batch*: so many pictures are moved in passes of one batch and undone at once. *named*: so many
# pictures have a name like a prepared copy and lay in the folder that the first ones go to, so that a copy can take their old name.
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, hashes=True, own=2000, block=250, viewed=200, runs=20),
    "middle": dict(pictures=20_000, tags=10, embeddings=False, hashes=True, own=10_000, block=250, viewed=200, runs=10),
    "large": dict(pictures=100_000, tags=10, embeddings=False, hashes=True, own=10_000, block=250, viewed=200, runs=10),
    "twenty": dict(pictures=100_000, tags=10, embeddings=False, hashes=True, own=10_000, block=250, viewed=20, runs=10),
    # As "large", but the app was opened in a browser first: a page asks for several things at the same moment, so that all the
    # connections of the pool exist before the level is taken. In "large" it depends on chance how many of them exist.
    "large opened": dict(pictures=100_000, tags=10, embeddings=False, hashes=True, own=10_000, block=250, viewed=200, opened=True, runs=10),
    "one folder each": dict(pictures=2000, tags=10, embeddings=False, hashes=True, own=2000, block=1, runs=20),
    "one existing folder each": dict(pictures=2000, tags=10, embeddings=False, hashes=True, own=2000, block=1, made=True, runs=20),
    "names like copies": dict(pictures=2000, tags=10, embeddings=False, hashes=True, own=2000, block=100, batch=200, named=20, runs=20),
    "three thousand at once": dict(pictures=10_000, tags=10, embeddings=False, hashes=True, own=3000, block=250, batch=3000, runs=8),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


# Needs and floors are those of the hypothesis. The claims are for "large"; in "small" and "twenty" they are shown only.
METRICS = {
    "undo_viewed_ms": C(3, 500), "undo_statements_steps": C(3, 1000, "k steps"), "preview_ms": C(1.3, 200),
    "undo_plain_ms": G(50), "undo_one_ms": G(20), "preview_spread_ms": G(100), "pass_ms": G(50),
    "peak_preview_mib": G(5, "MiB"), "peak_undo_mib": G(5, "MiB"), "heap_preview_mib": G(1, "MiB"), "heap_undo_mib": G(1, "MiB"),
    "undo_all_viewed_ms": C(2, 5000), "undo_all_plain_ms": G(750), "peak_undo_all_viewed_mib": G(5, "MiB"),
    "peak_first_undo_all_viewed_mib": G(5, "MiB"),
    # Counted from one level, before the first undo or question of the process. The two figures above and peak_undo_mib start from
    # what the steps before left behind, which is not the same in both versions.
    "top_undo_all_viewed_mib": G(5, "MiB"), "rest_undo_all_viewed_mib": G(5, "MiB"), "top_undo_mib": G(5, "MiB"),
    "heap_undo_all_viewed_mib": G(1, "MiB"), "heap_undo_all_plain_mib": G(1, "MiB"),
    "undo_taken_one_ms": G(20), "undo_taken_twenty_ms": G(20), "heap_undo_taken_twenty_mib": G(1, "MiB"),
}
PASS, ROUNDS, LAYOUT = 200, 7, "project/person,set"  # pictures in one pass of the app; undos of one picture; the app's default layout
# The library's folder also holds the app's own database and its snapshots. SQLite rewrites the first with every write, and the second
# have random names, so they differ between two runs of the same code. What the database holds is compared by its rows.
DATABASE, SNAPSHOTS = {"vault.db", "vault.db-wal", "vault.db-shm"}, "snapshots"


def filed(p, block):
    """The project and the set of picture *p*: every block of pictures has a pair of its own."""
    k = (p - 1) // block
    return 100 + k, 100 + k


def seed(db, rng, case):
    own, block, day = case["own"], case["block"], "2024-01-01 08:00:00.000000"
    extras(db, rng, case["pictures"], people=0)
    # The pictures that the passes move are none of the Scrapheap, so that each pass moves as many as it reads.
    db.execute("UPDATE picture SET deleted=0, deleted_at=NULL WHERE id <= ? OR id = ?", (2 * PASS, own))
    if case["pictures"] > own:
        db.execute("INSERT INTO reference_folder(id, folder, label, allow_delete_file, sync_descriptions, sync_tags, status, pending_reimport) VALUES(1, ?, 'Drive', 0, 0, 0, 'active', 0)", (ref_dir(db),))
        db.execute("UPDATE picture SET reference_folder_id=1, file_path=? || '/' || file_path WHERE id > ?", (ref_dir(db), own))
    for table in ("pictureprojectmember", "picturesetmember"): db.execute(f"DELETE FROM {table} WHERE picture_id <= ?", (own,))
    pairs = sorted({filed(p, block) for p in range(1, own + 1)})
    put(db, "project", ("id", "name", "created_at"), [(a, f"Trip {a}", day) for a, _ in pairs])
    put(db, "pictureset", ("id", "name", "locked"), [(b, f"Best {b}", 0) for _, b in pairs])
    put(db, "pictureprojectmember", ("picture_id", "project_id"), [(p, filed(p, block)[0]) for p in range(1, own + 1)])
    put(db, "picturesetmember", ("set_id", "picture_id"), [(filed(p, block)[1], p) for p in range(1, own + 1)])
    db.execute("UPDATE picture SET project_id=(SELECT project_id FROM pictureprojectmember m WHERE m.picture_id=picture.id) WHERE id <= ?", (own,))
    root = os.path.join(live_lib(db), "images")
    if case.get("batch"): db.execute("UPDATE picture SET deleted=0, deleted_at=NULL WHERE id <= ?", (own,))
    if case.get("named"):
        # They are the last of the first pass, so each is moved back after the picture whose copy has its name.
        (a, b), first = filed(1, block), PASS - case["named"]
        os.makedirs(os.path.join(root, f"Trip {a}", f"Best {b}"))
        db.executemany("UPDATE picture SET file_path=? WHERE id=?", [(f"Trip {a}/Best {b}/bench_{k:07}_oriented-v2.jpg", first + k) for k in range(1, case["named"] + 1)])
    for p, f in db.execute("SELECT id, file_path FROM picture WHERE id <= ?", (own,)).fetchall():
        with open(os.path.join(root, f), "w") as h: h.write(f"picture {p}")  # its own content, so that a mix-up shows
    if case.get("made"):
        for a, b in pairs: os.makedirs(os.path.join(root, f"Trip {a}", f"Best {b}"))


def files(root):
    """Every file in the library's own folder except the database and its snapshots, with its content."""
    found = {}
    for d, folders, names in os.walk(root):
        if d == root: folders[:], names = [f for f in folders if f != SNAPSHOTS], [n for n in names if n not in DATABASE]
        for n in names:
            with open(os.path.join(d, n), "rb") as h: found[os.path.relpath(os.path.join(d, n), root)] = h.read().decode("latin-1")
    return found


def changed(before, after):
    """The files that are gone, new or have another content, a few of each."""
    a, b = set(before), set(after)
    found = {"gone": sorted(a - b), "new": sorted(b - a), "other content": sorted(f for f in a & b if before[f] != after[f])}
    return {k: (len(v), v[:5]) for k, v in found.items() if v}


def run(ctx):
    from pixlstash.utils.image_processing.image_utils import ORIENTED_CACHE_SUFFIX, ImageUtils
    out, check, times, own = {}, {}, {}, ctx.case["own"]

    with server(ctx) as (srv, c):
        seen, root = events(srv), srv.vault.image_root
        libc, begun = ctypes.CDLL(None), time.monotonic()

        def pool():
            """The connections that the pool holds, idle or in use."""
            p = srv.vault.db._engine.pool; return p.checkedin() + p.checkedout()

        def opened():
            """What a page asks for at the same moment when it opens, a few times."""
            for _ in range(4):
                _, wait = together(*[lambda q=q: send("GET", q) for q in ("/pictures?limit=200&offset=0", "/projects", "/picture_sets", "/characters", "/pictures?limit=200&offset=20000", "/pictures?limit=200&offset=40000", "/pictures?limit=200&offset=60000", "/pictures?limit=200&offset=80000")]); wait()

        def send(method, path, **more):
            r = c.request(method, ctx.api + path, **more); assert r.status_code == 200, (path, r.status_code, r.text[:500])
            ctx.notes.setdefault("lv", []).append((path.split("/")[-1], round(rss("VmRSS"), 1), round(rss("RssAnon"), 1), pool()))
            h = heap(libc); ctx.notes.setdefault("hp", []).append((path.split("/")[-1], round(time.monotonic() - begun, 1), h["anon"], h["mmapped"], h["arenas"], sorted(t.native_id or 0 for t in threading.enumerate())))
            return r.json()

        def stored():
            """Everything these steps can change, without surrogate ids and dates of today."""
            return {
                "pictures": digest(rows(ctx, "SELECT id, file_path, thumbnail_width, thumbnail_height, tags_file, description_file, project_id, metadata_hash, deleted FROM picture ORDER BY id")),
                "journal": digest(rows(ctx, "SELECT picture_id, old_path, new_path, reason FROM picture_move ORDER BY id")), "files": digest(sorted(files(root).items())),
            }

        def move(after, count):
            """One pass of "Move them now", as the app sends the first one: its time and the pictures it moved."""
            ms, a = ctx.once(lambda: send("POST", "/server-config/layout/migration", json={"after_id": after, "batch_id": None, "sweep_unfiled": False}))
            assert a["moved_count"] == count and not a["skipped"], a
            return ms, a["moved_picture_ids"]

        def view(ids):
            """What a look at the full size of a rotated picture leaves: a turned copy beside the file."""
            for (f,) in rows(ctx, f"SELECT file_path FROM picture WHERE id IN ({','.join(map(str, ids))})"):
                with open(ImageUtils.render_cache_path(root, f, ORIENTED_CACHE_SUFFIX), "w") as h: h.write("turned copy")

        def undo(ids):
            a = send("POST", "/operations/undo"); assert a["picture_count"] == len(ids) and not a["skipped"], (a["picture_count"], a["skipped"]); return a

        def put_back(when):
            """Every file is where it was and nothing else is left: said here, so that a fault in both arms shows as well."""
            found = changed(start, files(root)); assert not found, (when, found)

        def keep(name, mark, ids): put_back(name); check[name] = {"ids": digest(sorted(ids)), "events": digest([(k, d) for _, k, d in seen[mark:]]), "stored": stored()}

        def move_all():
            """All passes of the move, as the app sends them one after the other: one batch, one undo. Returns the pictures moved."""
            after, batch, ids = 0, None, []
            while len(ids) < ctx.case["batch"]:
                a = send("POST", "/server-config/layout/migration", json={"after_id": after, "batch_id": batch, "sweep_unfiled": False})
                assert a["moved_count"] == PASS and not a["skipped"], a
                after, batch, ids = a["next_after_id"], a["batch_id"], ids + a["moved_picture_ids"]
            return ids

        tops = []

        def undo_all(name, look, measure=None):
            """The undo of a whole batch of which the first *look* pictures were looked at: its time, or its memory with *measure*."""
            mark, ids = len(seen), move_all()
            if look: view(ids[:look])
            if measure is None: got = ctx.once(lambda: undo(ids))[0]
            else:
                with measure() as p: undo(ids)
                got = p.mib; tops.append(rss("VmHWM"))
            keep(name, mark, ids); return got

        assert send("PATCH", "/server-config/layout", json={"layout": LAYOUT})["layout"] == LAYOUT
        start = files(root); assert len(start) >= own, len(start)
        check["before"] = stored()
        if ctx.case.get("opened"): opened()
        level = rss("VmRSS")
        if ctx.case.get("batch"):
            if ctx.case.get("named"):
                one, twenty = [], []
                for k in range(ROUNDS + 1): one.append(undo_all(f"one {k}", 1)); twenty.append(undo_all(f"twenty {k}", ctx.case["named"]))
                out["undo_taken_one_ms"], out["undo_taken_twenty_ms"] = sorted(one[1:])[ROUNDS // 2], sorted(twenty[1:])[ROUNDS // 2]
                out["heap_undo_taken_twenty_mib"] = undo_all("twenty, memory", ctx.case["named"], ctx.pyheap)
                times.update(one=[round(x, 1) for x in one], twenty=[round(x, 1) for x in twenty])
            else:
                # What the first big undo of a process adds. The later figure starts from what the undos before it left behind.
                out["peak_first_undo_all_viewed_mib"] = undo_all("viewed, first", ctx.case["batch"], ctx.peak)
                out["undo_all_plain_ms"] = undo_all("plain", 0)
                out["undo_all_viewed_ms"] = undo_all("viewed", ctx.case["batch"])
                out["peak_undo_all_viewed_mib"] = undo_all("viewed, process", ctx.case["batch"], ctx.peak)
                out["top_undo_all_viewed_mib"], out["rest_undo_all_viewed_mib"] = tops[-1] - level, rss("VmRSS") - level
                out["heap_undo_all_viewed_mib"] = undo_all("viewed, memory", ctx.case["batch"], ctx.pyheap)
                out["heap_undo_all_plain_mib"] = undo_all("plain, memory", 0, ctx.pyheap)
            check["after"] = stored(); ctx.notes.update(times=times); time.sleep(.1)
            return {**out, "_check": check}
        ask = lambda: send("GET", "/server-config/layout/migration", params={"sweep_unfiled": "false"})
        # The first count of the process is the one whose memory is measured: later ones reuse what it took.
        with ctx.peak() as p: a = ask()
        out["peak_preview_mib"] = p.mib; live = rows(ctx, f"SELECT count(*) FROM picture WHERE id <= {own} AND NOT deleted")[0][0]
        assert (a["picture_count"], a["skipped_counts"], a["collision_count"]) == (live, {}, 0), {k: v for k, v in a.items() if k != "tree"}
        made = {row["is_new"] for row in a["tree"] if row["arriving"]}; assert made == {not ctx.case.get("made", False)}, made
        check["count"] = {"answer": digest(a), "pictures": a["picture_count"], "folders": a["folder_count"]}
        out["preview_spread_ms" if ctx.case["block"] == 1 else "preview_ms"] = ctx.time(ask, n=3, warm=0)
        with ctx.pyheap() as p: ask()
        out["heap_preview_mib"] = p.mib
        if ctx.case["block"] > 1:
            took = []
            for name, look in (("plain", False), ("plain", False), ("plain", False), ("viewed", True)):
                mark = len(seen); ms, ids = move(0, PASS); took.append(ms)
                if look: view(ids[:ctx.case["viewed"]])
                ms, _ = ctx.once(lambda: undo(ids)); times.setdefault(name, []).append(round(ms, 1)); keep(f"{name} {len(took)}", mark, ids)
            out["undo_plain_ms"], out["undo_viewed_ms"], out["pass_ms"] = sorted(times["plain"])[1], times["viewed"][0], sorted(took)[len(took) // 2]
            times["pass"] = [round(x, 1) for x in took]
            # The work inside SQLite is counted in an undo of its own, because the counting takes time.
            _, ids = move(0, PASS); view(ids[:ctx.case["viewed"]])
            with ctx.sql() as q: undo(ids)
            out["undo_statements_steps"] = q.steps; ctx.notes.update(undo_statements=q.n, picture_table_reads=sum("lower(picture.file_path)" in t for t in q.texts))
            one = []
            for _ in range(ROUNDS + 1):
                _, ids = move(own - 1, 1); view(ids); ms, _ = ctx.once(lambda: undo(ids)); one.append(ms)
            out["undo_one_ms"] = sorted(one[1:])[ROUNDS // 2]; times["one"] = [round(x, 1) for x in one]
            for name, measure in (("peak_undo_mib", ctx.peak), ("heap_undo_mib", ctx.pyheap)):
                _, ids = move(0, PASS); view(ids[:ctx.case["viewed"]])
                with measure() as p: undo(ids)
                out[name] = p.mib
                if name == "peak_undo_mib": out["top_undo_mib"] = rss("VmHWM") - level
        put_back("the end"); check["after"] = stored(); ctx.notes.update(times=times)
        time.sleep(.1)
    return {**out, "_check": check}
