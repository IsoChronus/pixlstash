"""Small libraries: does a face search need more memory than on develop, on the first search and on later ones?"""
import ctypes, gc
from _b import digest, server
from one import rss
from xfacesearch import SHARED, seed  # noqa: F401  the same library as xfacesearch
CLAIM = "a face search in a small library needs no more memory"
KW = dict(tags=5, embeddings=False, faces=0)
CASES = {
    "f500": dict(pictures=2000, found=500, **KW, runs=16),
    "f1500": dict(pictures=4000, found=1500, **KW, runs=12),
}
def G(floor, unit="MiB"): return dict(role="guard", unit=unit, floor=floor)
# later_peak counts from the level right before that search, which holds what earlier searches left behind.
# later_top counts from the level before the first search, so memory kept between searches counts too.
METRICS = {"later_top": G(.05), "person_later_top": G(.05), "first_peak": G(.05), "later_peak": G(.05), "person_first_peak": G(.05), "person_later_peak": G(.05), "viewer_ms": G(5, "ms"), "person_ms": G(5, "ms")}


def run(ctx):
    out, check = {}, {}
    med = lambda v: sorted(v)[len(v) // 2]
    with server(ctx) as (srv, c):
        def ask(q, client=c):
            r = client.post(f"{ctx.api}/pictures/face-search?{q}"); assert r.status_code == 200, (q, r.status_code, r.text[:300]); return r.json()
        first = srv.vault.db.run_immediate_read_task(lambda s: s.connection().exec_driver_sql(
            "SELECT f.id FROM face f JOIN picturesetmember m ON m.picture_id = f.picture_id WHERE m.set_id = ? AND f.face_index = 0 ORDER BY f.id LIMIT 1", (SHARED,)).scalar())
        person = "source_character_id=1&top_n=500&threshold=0.5&exclude_character_id=1&include_reference_scores=true"
        viewer = f"source_face_id={first}&top_n=500"
        gc.collect(); ctypes.CDLL(None).malloc_trim(0); start = rss("VmRSS")
        def peak(q):
            ctypes.CDLL(None).malloc_trim(0)
            low = rss("VmRSS")
            with ctx.peak() as p: r = ask(q)
            return p.mib, r, rss("VmHWM") - start, low - start
        # The first whole search of this process, then the same search again and again.
        for name, q in (("", viewer), ("person_", person)):
            v = [peak(q) for _ in range(12)]
            out[f"{name}first_peak"] = v[0][0]; out[f"{name}later_peak"] = med([m[0] for m in v[3:]]); out[f"{name}later_top"] = med([m[2] for m in v[3:]])
            check[name or "viewer"] = digest(v[0][1]); ctx.notes[f"{name}peaks"] = [round(m[0], 3) for m in v]; ctx.notes[f"{name}tops"] = [round(m[2], 2) for m in v]; ctx.notes[f"{name}levels"] = [round(m[3], 2) for m in v]
        out["viewer_ms"] = ctx.time(lambda: ask(viewer), n=15); out["person_ms"] = ctx.time(lambda: ask(person), n=15)
    return {**out, "_check": check}
