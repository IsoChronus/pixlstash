"""A snapshot copies the library while people go on: what a save waits, the snapshot's own cost, and whether the copy is right."""
import os, sqlite3, tempfile, threading, time
from _c import digest, launch, now, others, settled

CLAIM = "Edits carry on while a snapshot copies the library. Longest wait for a save with 100,000 pictures 8.4 s before, 0.9 s after (older figures); the snapshot itself is about 9 % slower."
WRITES = True
C, G = dict(role="claim", unit="ms"), dict(role="guard", unit="ms")
METRICS = {
    # One person rates or describes a picture 20 times a second while a snapshot is made.
    "save_longest": dict(C, need=4, floor=300), "save_blocked": dict(C, need=4, floor=300),
    # Worst shape: two people save without a pause and a third tags 200 pictures at a time.
    "stream_save_longest": dict(C, need=1.2, floor=300), "stream_save_blocked": dict(C, need=1.2, floor=300),
    # Pictures without a stored hash get one first (100,000 of them; normal after a large bulk edit or an upgrade).
    "unhashed_save_longest": dict(C, need=1.2, floor=300), "unhashed_save_blocked": dict(C, need=1.2, floor=300),
    "snapshot": dict(G, floor=1000), "stream_snapshot": dict(G, floor=1000), "unhashed_snapshot": dict(G, floor=1000),
    "read_longest": dict(G, floor=100), "stream_read_longest": dict(G, floor=100), "unhashed_read_longest": dict(G, floor=100),
    "peak_mib": dict(role="guard", unit="MiB", floor=50), "written_mib": dict(role="guard", unit="MiB", floor=50),
    "wal_mib": dict(role="guard", unit="MiB", floor=64), "stream_wal_mib": dict(role="guard", unit="MiB", floor=64), "unhashed_wal_mib": dict(role="guard", unit="MiB", floor=64),
    # The time that the first save and the first read after the snapshot take: the log of changes is folded in then.
    "save_after": dict(G, floor=100),
}
CASES = {
    "small": dict(pictures=2000, hashes=True, runs=6),
    "large": dict(pictures=100000, hashes=True, runs=8),  # 8 runs: each copies, packs and unpacks about a gigabyte
    "stream": dict(pictures=100000, hashes=True, stream=True, runs=8),
    "unhashed": dict(pictures=100000, hashes=False, runs=8),
}
EDITED = 1000   # pictures 1 to 1000 get the numbered descriptions, the last 200 the tags; the others stay as they are


def seed(db, rng, c): settled(db)


def examine(srv, sid):
    """Unpack snapshot *sid* and look at it: sound, one moment in time, nothing half done, and the untouched pictures."""
    from pixlstash.utils.snapshot_compression import decompress_snapshot
    v = srv.vault; s = v.snapshot_service.get_snapshot(sid); m = v.snapshot_service.load_manifest(sid); h = v.snapshot_service.load_picture_hashes(sid)
    with tempfile.TemporaryDirectory(dir=v.image_root) as d:
        p = os.path.join(d, "x.sqlite"); decompress_snapshot(os.path.join(v.image_root, s.relative_path), p)
        db = sqlite3.connect(p); one = lambda q, *a: db.execute(q, a).fetchall()
        n = one("SELECT count(*) FROM picture")[0][0]
        done = {i: int(t[5:]) for i, t in one("SELECT id, description FROM picture WHERE id <= ? AND description LIKE 'edit %'", EDITED)}
        last = max(done.values(), default=0)
        want = {}
        for k in range(1, last + 1): want[k % EDITED + 1] = k
        half = [t for t, k in one("SELECT tag, count(*) FROM tag WHERE tag LIKE 'round %' GROUP BY tag") if k != 200]
        hashes = dict(one("SELECT id, metadata_hash FROM picture"))
        listed = h.get("picture_hashes", h) if isinstance(h, dict) else {}
        same = {int(k): x for k, x in listed.items()} == hashes if listed and all(str(k).isdigit() for k in listed) else sorted(map(str, listed))[:3]
        still = digest(one("SELECT id, score, deleted, description, metadata_hash, hex(image_embedding) FROM picture WHERE id > ? AND id <= ? ORDER BY id", EDITED, n - 200))
        r = dict(check=one("PRAGMA integrity_check")[0][0], keys=len(one("PRAGMA foreign_key_check")), pictures=n, one_moment=done == want, half_done=half, manifest=m.get("picture_count"),
                 hashes_agree=same, hashes_missing=sum(x is None for x in hashes.values()), still=still, faces=one("SELECT count(*), sum(length(features)) FROM face"), sets=one("SELECT count(*) FROM picturesetmember"), tags=one("SELECT count(*) FROM tag WHERE tag NOT LIKE 'round %'"))
        db.close(); return [r, last]


def run(ctx):
    top, stream = ctx.case["pictures"], ctx.case.get("stream"); pre = "stream_" if stream else "" if ctx.case["hashes"] else "unhashed_"
    out, stop, k, rounds, ms = {}, threading.Event(), [0], [0], []; wal = ctx.vault_file() + "-wal"; big = [0]
    with launch(ctx, "f116") as s:
        c = ctx.login(s); api = ctx.api; editor, rater, tagger, reader = (ctx.login(s) for _ in range(4)); lock = threading.Lock()
        def patch(q, i, body): t = now(); r = q.patch(f"{api}/pictures/{i}", json=body); assert r.status_code == 200, r.text[:300]; ms.append((now() - t) * 1e3)
        def edit():
            while not stop.is_set():
                patch(editor, (k[0] + 1) % EDITED + 1, {"description": f"edit {k[0] + 1}"}); k[0] += 1
                if not stream: stop.wait(.05)
        def rate():
            i = 0
            while not stop.is_set(): i += 1; patch(rater, EDITED - i % 500, {"score": i % 5 + 1})
        def tag():
            while not stop.is_set():
                rounds[0] += 1; r = tagger.post(api + "/pictures/tags/bulk_add", json={"picture_ids": list(range(top - 199, top + 1)), "tag": f"round {rounds[0]}"}); assert r.status_code == 200, r.text[:300]
        def size():
            while not stop.wait(.05): big[0] = max(big[0], os.path.getsize(wal) if os.path.exists(wal) else 0)
        io = lambda: int(next(l.split()[1] for l in open(f"/proc/{s.pid}/io") if l.startswith("write_bytes"))) / 2**20
        ts = [threading.Thread(target=f, daemon=True) for f in ([edit, rate, tag, size] if stream else [edit, size])]
        page = f"{api}/pictures?sort=DATE&descending=true&offset=0&limit=100&fields=grid"; [reader.get(page) for _ in range(3)]
        [t.start() for t in ts]; time.sleep(1); ms.clear(); before = k[0]
        s.reset_peak(); m0, w0 = s.mem(), io()
        with others(s, page, .02, reader) as w: out[pre + "snapshot"], r = ctx.once(lambda: c.post(api + "/snapshots", json={"label": "bench"}))
        assert r.status_code == 201, r.text[:500]
        took, made = ms[:], k[0] - before; stop.set(); [t.join() for t in ts]
        out[pre + "save_longest"], out[pre + "save_blocked"] = max(took + [0]), sum(x for x in took if x > 100)
        if not took: out[pre + "save_longest"] = out[pre + "save_blocked"] = max(ms)  # one save waited from start to end
        out[pre + "read_longest"], out[pre + "wal_mib"] = w.longest, big[0] / 2**20
        if not stream: out["peak_mib"], out["written_mib"] = s.mem("VmHWM") - m0, io() - w0
        t = now(); patch(editor, 5, {"score": 3}); reader.get(page); out["save_after"] = (now() - t) * 1e3
        got, last = s.ask("examine", r.json()["id"])
        ctx.notes.update(edits_during=made, edits_in_the_copy=last, tag_rounds=rounds[0], saves=len(took), read_mean=round(w.mean, 1), bytes=r.json().get("byte_size"))
        assert last >= 1 and last <= k[0], (last, k)
        out["_check"] = got
    return out
