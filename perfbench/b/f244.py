"""Looking at the same pictures again: the browser asks whether its copy is still good, and the server now answers "not modified".

One session in one browser profile, twice. First visit: the grid, one picture opened, eight steps to the right, eight back, a scroll.
Second visit, more than an hour later as the browser sees it (the first visit's thumbnails arrive with a life of one second, so both arms must ask again):
the same way. back_* = the eight steps back in the first visit, again_* = the second visit. first_* guards what is seen for the first time.
Pictures: photos of 3000 x 2000 (about 3.5 MB), or scans in TIFF, which the server turns into a JPEG at every request.
Staleness: a picture turned between two looks, a file replaced on disk by one of the same size a quarter of a second later, and a share link
that is taken back must give the same page and the same answers in both arms.
"""
import os

import _web

CLAIM = "Opening an unchanged picture again does not download it again, nor do the grid's thumbnails after an hour"
FRONTEND = True
WRITES = True
S = dict(tags=6, sets=2, embeddings=False, pictures=2000)
CASES = {"photos, this machine": dict(kind="JPEG", latency=0, mbit=0, runs=6, **S), "photos, home network": dict(kind="JPEG", latency=10, mbit=100, runs=6, **S),
         "photos, far away": dict(kind="JPEG", latency=60, mbit=20, runs=6, **S), "TIFF scans, home network": dict(kind="TIFF", latency=10, mbit=100, runs=6, **S)}
METRICS = {"back_bytes": dict(role="claim", unit="B", need=5, floor=1e6), "back_ms": dict(role="claim", unit="ms", need=1.2, floor=20), "again_bytes": dict(role="claim", unit="B", need=5, floor=1e6),
           "again_grid_ms": dict(role="claim", unit="ms", need=1.1, floor=50), "again_scroll_ms": dict(role="claim", unit="ms", need=1.1, floor=50), "again_step_ms": dict(role="claim", unit="ms", need=1.2, floor=20),
           "again_server_ms": dict(role="claim", unit="ms", need=1.1, floor=100), "first_grid_ms": dict(unit="ms", floor=200), "first_step_ms": dict(unit="ms", floor=50), "first_bytes": dict(unit="B", floor=1e5)}
TOP = 14  # the newest pictures: the first cards of the grid, none in a stack
SIZE = {"JPEG": (3000, 2000), "TIFF": (1800, 1200)}


def seed(db, rng, case):
    _web.seed(db, case)
    n, (w, h), ext = case["pictures"], SIZE[case["kind"]], {"JPEG": "jpg", "TIFF": "tif"}[case["kind"]]
    db.execute("UPDATE picture SET width=?, height=?, thumbnail_width=512, thumbnail_height=341, format=?, file_path=replace(file_path, '.jpg', ?) WHERE id > ?", (w, h, case["kind"], "." + ext, n - TOP))


def prepare(ctx):
    import sqlite3
    _web.prepare(ctx, own=True)
    folder, k = os.path.dirname(ctx.vault_file()), ctx.case["kind"]; db = sqlite3.connect(ctx.vault_file())
    for i, p in db.execute("SELECT id, file_path FROM picture WHERE id > ?", (ctx.case["pictures"] - TOP,)).fetchall():
        _web.photo(*SIZE[k], i).save(os.path.join(folder, p), **(dict(quality=96) if k == "JPEG" else dict(compression="tiff_adobe_deflate")))
    db.close()


def stale(ctx, s):
    """The cases in which "not modified" would be wrong, asked of the server itself."""
    import hashlib, sqlite3, httpx
    own = ctx.login(s); n = ctx.case["pictures"]; ext = {"JPEG": "jpeg", "TIFF": "tiff"}[ctx.case["kind"]]; api = "/api/v1"
    db = sqlite3.connect(ctx.vault_file()); path = os.path.join(os.path.dirname(ctx.vault_file()), db.execute("SELECT file_path FROM picture WHERE id=?", (n - 11,)).fetchone()[0]); db.close()
    url = f"{api}/pictures/{n - 11}.{ext}"; digest = lambda r: hashlib.sha256(r.content).hexdigest()[:12]
    a = own.get(url); tag = {"If-None-Match": a.headers.get("etag", "none")}; same = own.get(url, headers=tag)
    st = os.stat(path); data = bytearray(open(path, "rb").read()); at = len(data) // 2
    for i in range(at, at + 64): data[i] ^= 1
    open(path, "wb").write(data); os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 250_000_000))
    b = own.get(url, headers=tag)
    u, out = f"{api}/pictures/{n - 10}.{ext}", [b.status_code, digest(b) == digest(a)]
    ctx.notes["same_file"] = [a.status_code, same.status_code, len(same.content), a.headers.get("etag"), a.headers.get("cache-control")]
    ctx.notes["member"] = own.post(f"{api}/picture_sets/1/members/{n - 10}").status_code; ctx.notes["links"] = []
    for mark in (False, True):  # a share link without a watermark, and one as the app makes it
        r = own.post(f"{api}/users/me/token", json={"description": "link", "scope": "READ", "resource_type": "picture_set", "resource_id": 1, "watermark": mark}); r.raise_for_status()
        link = httpx.Client(base_url=s.url, headers={"Authorization": "Bearer " + r.json()["token"]}, timeout=60)
        c = link.get(u); ctag = {"If-None-Match": c.headers.get("etag", "none")}; d = link.get(u, headers=ctag)
        gone = own.delete(f"{api}/users/me/token/{r.json()['token_id']}").status_code; e = link.get(u, headers=ctag)
        ctx.notes["links"].append([mark, c.status_code, len(c.content), d.status_code, len(d.content)]); out += [c.status_code, gone, e.status_code]
    return out


def run(ctx):
    with _web.serve(ctx) as s:
        ctx.notes["idle_s"] = _web.idle(s); out = _web.node(ctx, "f244.mjs", s); ctx.notes.update(out.pop("_notes", {}))
        out["_check"].append(stale(ctx, s))
    return out
