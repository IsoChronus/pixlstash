"""Diagnosis only: what the allocator holds after a person's first cluster window."""
import ctypes, gc
from _b import digest, server
from one import rss
from xclusters import seed, page, KW  # noqa: F401
CLAIM = "diagnosis"
CASES = {"o3000": dict(pictures=6000, person=3000, nobody=400, **KW, runs=16)}
def G(floor, unit="MiB"): return dict(role="guard", unit=unit, floor=floor)
K = ["top", "rest", "arena", "used", "free", "keep", "mmap"]
METRICS = {f"{s}_{k}": G(.05) for s in ("small", "open", "again") for k in K if not (s == "small" and k == "top")}
METRICS["end_trimmed"] = G(.05)
class MI(ctypes.Structure):
    _fields_ = [(n, ctypes.c_size_t) for n in "arena ordblks smblks hblks hblkhd usmblks fsmblks uordblks fordblks keepcost".split()]


def run(ctx):
    out, check = {}, {}
    libc = ctypes.CDLL(None); libc.mallinfo2.restype = MI
    with server(ctx) as (srv, c):
        def ask(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()
        def view(t, who=1, more=""): return ask(f"/face-clusters?character_id={who}&threshold={t}{more}")
        gc.collect(); start = rss("VmRSS")
        def note(name):
            gc.collect(); m = libc.mallinfo2(); M = 1 / 1048576
            out[f"{name}_rest"] = rss("VmRSS") - start
            out.update({f"{name}_arena": m.arena * M, f"{name}_used": m.uordblks * M, f"{name}_free": m.fordblks * M, f"{name}_keep": m.keepcost * M, f"{name}_mmap": m.hblkhd * M})
        one = view(.45, 2)["clusters"][0]["members"][0]["picture_id"]
        view(.45, 2, f"&centre={one}&seed={one}"); ask(page("&character_id=2&face_cluster=1&face_cluster_threshold=0.45", 0))
        note("small")
        for name, t in (("open", .45), ("again", .35)):
            with ctx.peak() as p: r = view(t)
            out[f"{name}_top"] = rss("VmHWM") - start; note(name); check[name] = digest(r)
        libc.malloc_trim(0); out["end_trimmed"] = rss("VmRSS") - start
    return {**out, "_check": check}
