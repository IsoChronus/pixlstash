"""Probe, not a claim: which free blocks a worker thread's memory area holds after the first grouping, with one step of it changed."""
import ctypes, gc, re, tempfile
import numpy as np
from _b import digest, server
from one import rss
from xclusters import seed, page, KW  # noqa: F401
CLAIM = "probe"
S = dict(pictures=3000, person=1500, nobody=400, **KW, runs=16)
CASES = {n: dict(S, name=n, person=600 if n == "few" else S["person"]) for n in ("as is", "nothing kept", "no give back", "small parts", "loop units", "no join", "few")}
def G(floor, unit="MiB"): return dict(role="guard", unit=unit, floor=floor)
METRICS = {"open_rest": G(.05), "free": G(.05), "again_rest": G(.05)}


def areas(libc):
    libc.fopen.restype = ctypes.c_void_p; libc.fclose.argtypes = [ctypes.c_void_p]; libc.malloc_info.argtypes = [ctypes.c_int, ctypes.c_void_p]
    with tempfile.NamedTemporaryFile() as t:
        h = libc.fopen(t.name.encode(), b"w"); libc.malloc_info(0, h); libc.fclose(h); x = open(t.name).read()
    out = []
    for a in x.split("<heap nr=")[1:]:
        b = a.split("</heap>")[0]
        size = int(re.search(r'<system type="current" size="(\d+)"', a).group(1)) // 1024
        free = sum(int(v) for v in re.findall(r'<total type="(?:fast|rest)" count="\d+" size="(\d+)"', b)) // 1024
        big = [(int(t) // 1024, int(c)) for t, c in re.findall(r'<(?:size|unsorted) from="\d+" to="\d+" total="(\d+)" count="(\d+)"/>', b) if int(t) // int(c) > 40000]
        out.append((size, free, big))
    return out


def run(ctx):
    libc = ctypes.CDLL(None)
    with server(ctx) as (srv, c):
        import pixlstash.services.face_clusters as fc
        case = ctx.case["name"]
        if hasattr(fc, "_give_back"):
            if case == "nothing kept":
                fc._kept = lambda places, key, make, store=True: make()
            elif case == "no give back":
                fc._give_back = lambda size: None
            elif case == "small parts":
                def parts(rows):
                    for i in range(0, len(rows), 64): yield rows[i:i + 64]
                fc._parts = parts
            elif case == "no join":
                def unit(vectors, old=fc._unit):
                    if not isinstance(vectors, list): return old(vectors)
                    table = fc._table(len(vectors), len(vectors[0])); step = max(64, len(vectors) // 8)
                    spare = fc._table(min(step, len(vectors)), table.shape[1], of=len(vectors)); size = vectors[0].nbytes; room = spare.data.cast("B")
                    for a in range(0, len(vectors), step):
                        part = table[a:a + step]
                        for i, v in enumerate(vectors[a:a + step]): room[i * size:(i + 1) * size] = v.tobytes()
                        part[:] = np.frombuffer(room, vectors[0].dtype, part.size).reshape(part.shape); fc._scaled(part, spare[:len(part)])
                    return table
                fc._unit = unit
            elif case == "loop units":
                def unit(vectors, old=fc._unit):
                    if not isinstance(vectors, list): return old(vectors)
                    table = fc._table(len(vectors), len(vectors[0]))
                    for i, v in enumerate(vectors): table[i] = v
                    for row in table: row /= max(np.linalg.norm(row), 1e-8)
                    return table
                fc._unit = unit
        def ask(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()
        def view(t, who=1, more=""): return ask(f"/face-clusters?character_id={who}&threshold={t}{more}")
        gc.collect(); start = rss("VmRSS")
        one = view(.45, 2)["clusters"][0]["members"][0]["picture_id"]
        view(.45, 2, f"&centre={one}&seed={one}"); ask(page("&character_id=2&face_cluster=1&face_cluster_threshold=0.45", 0))
        gc.collect(); before = areas(libc)
        view(.45); gc.collect(); rest = rss("VmRSS") - start; after = areas(libc)
        k = max(range(1, len(before)), key=lambda i: after[i][0] - before[i][0])
        ctx.notes["heap"] = dict(before=before[k], after=after[k], main=[before[0], after[0]])
        r = view(.35); gc.collect()
        return {"open_rest": rest, "free": after[k][1] / 1024, "again_rest": rss("VmRSS") - start, "_check": digest(r)}
