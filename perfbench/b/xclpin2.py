"""Probe, not a claim: which free blocks a worker thread's memory area holds after the first grouping, with one step of it changed."""
import ctypes, gc, re, tempfile
import numpy as np
from _b import digest, server
from one import rss
from xclusters import seed, page, KW  # noqa: F401
CLAIM = "probe"
S = dict(pictures=3000, person=1500, nobody=400, **KW, runs=16)
CASES = {n: dict(S, name=n, person=1500) for n in ("as is", "nothing kept", "no key", "kept before", "scaled first", "as develop groups")}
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
        if hasattr(fc, "_kept"):
            if case == "nothing kept":
                fc._kept = lambda places, key, make, store=True: make()
            elif case in ("scaled first", "as develop groups"):
                def grouped(units, picture_ids, labels):
                    groups = {}
                    for index, label in enumerate(labels.tolist()):
                        groups.setdefault(label, []).append(index)
                    clusters, alone = [], []
                    for indices in groups.values():
                        if len(indices) == 1:
                            alone.append(picture_ids[indices[0]]); continue
                        vecs = units[indices]
                        cohesion = fc._cohesion(vecs)
                        if case == "scaled first":
                            likeness = fc._unit(vecs) @ (centre := fc.centroid(vecs))
                            likeness = likeness.tolist()
                        else:
                            likeness = fc.centrality(vecs); centre = None
                        members = sorted(zip((picture_ids[i] for i in indices), likeness, strict=True), key=lambda m: (-m[1], m[0]))
                        clusters.append(fc.Cluster(members, cohesion, fc.centroid(vecs) if centre is None else centre))
                    clusters.sort(key=lambda c: (-len(c.members), c.members[0][0]))
                    return clusters, sorted(alone)
                fc._grouped = grouped
            elif case == "no key":
                fc._groups_key = lambda faces, threshold: hash((len(faces), threshold))
            elif case == "kept before":
                stash = [None]
                def labels(units, ids, t, old=fc._labels):
                    room = np.empty(len(units), np.uint16); room[:] = old(units, ids, t); stash[0] = room; return room
                fc._labels = labels
                def kept(places, key, make, store=True):
                    if key not in places: places[key] = make()
                    return places[key]
                fc._kept = kept; fc._small = lambda x: stash[0]
                fc.person_clusters.__globals__["_labels"] = labels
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
