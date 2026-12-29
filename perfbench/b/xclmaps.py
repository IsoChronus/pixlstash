"""The memory of a person's cluster window, opened for the first time and again: growth, highest level and level afterwards."""
import ctypes, gc
from _b import digest, server
from one import rss
from xclusters import seed, page, KW  # noqa: F401  the same library as xclusters
CLAIM = "opening a person's cluster window needs no more memory"
CASES = {
    "o200": dict(pictures=2000, person=200, nobody=400, **KW, runs=16),
    "o1000": dict(pictures=2000, person=1000, nobody=400, **KW, runs=16),
    "o100": dict(pictures=2000, person=100, nobody=400, **KW, runs=16),
    "o500": dict(pictures=2000, person=500, nobody=400, **KW, runs=16),
    "o1500": dict(pictures=3000, person=1500, nobody=400, **KW, runs=16),
    "o2000": dict(pictures=4000, person=2000, nobody=400, **KW, runs=16),
    "o2500": dict(pictures=5000, person=2500, nobody=400, **KW, runs=16),
    "o3000": dict(pictures=6000, person=3000, nobody=400, **KW, runs=16),
}
def G(floor, unit="MiB"): return dict(role="guard", unit=unit, floor=floor)
# *_grow counts from the level right before that opening. *_top and *_rest count from the level before the small person's
# window loaded the code, so what each version still holds from earlier is in them. With "trim", free memory goes back to the system first.
METRICS = {"before": G(.05), "open_grow": G(.05), "open_top": G(.05), "open_rest": G(.05), "again_grow": G(.05), "again_top": G(.05), "again_rest": G(.05),
           "trim_rest": G(.05), "trim_grow": G(.05), "trim_top": G(.05)}


class MI(ctypes.Structure): _fields_ = [(k, ctypes.c_size_t) for k in "arena ordblks smblks hblks hblkhd usmblks fsmblks uordblks fordblks keepcost".split()]


def heap(libc):
    """MiB: heap of the main arena, free in it, free at its top, own mmaps; then the same summed over all arenas."""
    import re, tempfile
    f = libc.mallinfo2; f.restype = MI; m = f(); k = lambda v: round(v / 2**20, 2)
    libc.fopen.restype = ctypes.c_void_p; libc.fclose.argtypes = [ctypes.c_void_p]; libc.malloc_info.argtypes = [ctypes.c_int, ctypes.c_void_p]
    with tempfile.NamedTemporaryFile() as t:
        h = libc.fopen(t.name.encode(), b"w"); libc.malloc_info(0, h); libc.fclose(h); x = open(t.name).read()
    arenas = []
    for a in x.split("<heap nr=")[1:]:
        free = sum(int(v) for v in re.findall(r'<total type="(?:fast|rest)" count="\d+" size="(\d+)"', a.split("</heap>")[0]))
        size = int(re.search(r'<system type="current" size="(\d+)"', a).group(1)); arenas.append((k(size), k(free)))
    return dict(main=[k(m.arena), k(m.fordblks), k(m.keepcost)], mmapped=k(m.hblkhd), arenas=arenas, anon=round(rss("RssAnon"), 2), file=round(rss("RssFile"), 2))


def maps():
    """KiB in memory per file that is mapped, only files."""
    out, name = {}, None
    for line in open("/proc/self/smaps"):
        f = line.split()
        if "-" in f[0] and not f[0].endswith(":"): name = f[5] if len(f) > 5 and f[5].startswith("/") else None
        elif f[0] == "Rss:" and name: out[name.rsplit("/", 1)[-1]] = out.get(name.rsplit("/", 1)[-1], 0) + int(f[1])
    return out


def run(ctx):
    out, check = {}, {}
    libc = ctypes.CDLL(None)
    with server(ctx) as (srv, c):
        def ask(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()
        def view(t, who=1, more=""): return ask(f"/face-clusters?character_id={who}&threshold={t}{more}")
        gc.collect(); m0 = maps(); start = rss("VmRSS")
        one = view(.45, 2)["clusters"][0]["members"][0]["picture_id"]
        view(.45, 2, f"&centre={one}&seed={one}"); ask(page("&character_id=2&face_cluster=1&face_cluster_threshold=0.45", 0))
        gc.collect(); out["before"] = rss("VmRSS") - start; ctx.notes["heap"] = {"before": heap(libc)}; ctx.notes["maps"] = {"start": m0, "before": maps()}
        def step(name, t, who=1):
            with ctx.peak() as p: r = view(t, who)
            out[f"{name}_grow"], out[f"{name}_top"] = p.mib, rss("VmHWM") - start
            gc.collect(); out[f"{name}_rest"] = rss("VmRSS") - start; ctx.notes["heap"][name] = heap(libc); ctx.notes["maps"][name] = maps(); check[name] = digest(r)
        step("open", .45); step("again", .35)
        libc.malloc_trim(0); ctx.notes["heap"]["trimmed"] = heap(libc); step("trim", .55)
    return {**out, "_check": check}
