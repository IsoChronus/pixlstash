"""The Folders tree of the sidebar and the pictures of one of its folders, both read from the stored picture paths."""
import os
from _b import digest, extras, put, server
CLAIM = "the sidebar's Folders tree, and the pictures of one folder for a new set or person, answer sooner at every library size"
KW = dict(tags=5, embeddings=False, faces=0)
# *per*: pictures in each lowest folder. 1 is the worst shape: no picture shares its folder. 0: every picture lies in the library root.
CASES = {
    "tiny": dict(pictures=200, per=40, **KW, runs=30),
    "small": dict(pictures=2000, per=40, **KW, runs=12),
    "middle": dict(pictures=20_000, per=100, **KW, runs=10),
    "large": dict(pictures=100_000, per=200, **KW, runs=10),
    "own_small": dict(pictures=2000, per=1, **KW, runs=30),
    "own": dict(pictures=20_000, per=1, **KW, runs=30),
    "own_large": dict(pictures=100_000, per=1, **KW, runs=10),
    "deep_own": dict(pictures=20_000, per=1, below=12, **KW, runs=20),
    "outside_tiny": dict(pictures=200, per=1, outside=True, **KW, runs=30),
    "outside_small": dict(pictures=2000, per=1, outside=True, **KW, runs=30),
    "linked_small": dict(pictures=2000, per=1, linked=True, **KW, runs=30),
    "outside_own": dict(pictures=20_000, per=1, outside=True, **KW, runs=30),
    "root": dict(pictures=20_000, per=0, **KW, runs=8),
}


def C(need, floor): return dict(role="claim", unit="ms", need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "tree_ms": C(1.5, 10),  # the sidebar in Folders mode
    "one_ms": C(1.5, 10),  # Create set or Create person on one folder
    "top_ms": G(10),  # the same on the folder that holds nearly everything
    "changed_ms": G(10),  # the sidebar sorted by what changed last
    # Python memory at its highest point. Resident memory read after warm calls showed 0.00 for every version.
    "tree_peak": G(2, "MiB"), "one_peak": G(2, "MiB"), "changed_peak": G(2, "MiB"),
}


LINK = "/tmp/pb-linked-library"


def folder(case, i):
    """Work/<project>/<person>/<month>; neighbours in the library lie in different folders, as after a sort into people."""
    per = case["per"]
    if not per: return ""
    k = i % max(1, case["pictures"] // per)
    # Pictures whose stored path lies outside the library: the tree leaves them out.
    if case.get("outside"): return f"/srv/elsewhere/Person {k}/"
    # Stored through a link to the library folder: found inside only after the link is followed, and left out as well.
    if case.get("linked"): return f"{LINK}/Person {k}/"
    if case.get("below"): return "/".join(f"L{d} {k % (d + 2)}" for d in range(case["below"])) + f"/F {k}/"
    return f"Work/Project {k % 40}/Person {k}/2026-{1 + k % 12:02d}/"


def seed(db, rng, case):
    n = case["pictures"]; extras(db, rng, n, people=0)
    names = {k: folder(case, k) for k in range(1, n + 1)}
    db.executemany("UPDATE picture SET file_path=? || file_path WHERE id=?", [(f, i) for i, f in names.items()])
    put(db, "character", ("id", "name"), [(i + 1, f"Person {i}") for i in range(100)])


def run(ctx):
    out, check, api = {}, {}, ctx.api
    with server(ctx) as (srv, c):
        if ctx.case.get("linked"):
            if os.path.islink(LINK): os.unlink(LINK)
            os.symlink(srv.vault.image_root, LINK)
        def ask(route, **params):
            r = c.get(api + route, params=params); assert r.status_code == 200, (route, r.status_code, r.text[:300]); return r.json()

        tree = lambda: ask("/library/folders")
        rows = tree()["folders"]; check["tree"] = digest(rows); ctx.notes["folders"] = len(rows)
        out["tree_ms"] = ctx.time(tree)
        with ctx.pyheap() as p: tree()
        out["tree_peak"] = p.mib
        changed = lambda: ask("/library/folders", changed="true")
        check["changed"] = digest(changed()["folders"]); out["changed_ms"] = ctx.time(changed)
        with ctx.pyheap() as p: changed()
        out["changed_peak"] = p.mib
        # The last folder of the tree, and the first: with *per* 0 there is none, and any name answers an empty list.
        low, top = (rows[-1]["path"], rows[0]["path"]) if rows else ("none", "none")
        one = lambda path: ask("/library/folders/pictures", path=path)
        for name, path in (("one", low), ("top", top)):
            ids = one(path)["picture_ids"]; check[name] = digest(ids); ctx.notes[name] = [path, len(ids)]
            out[f"{name}_ms"] = ctx.time(lambda: one(path))
        with ctx.pyheap() as p: one(low)
        out["one_peak"] = p.mib
        ctx.notes["mean_folder"] = [len(rows), rows[0]["count"] if rows else 0]
    return {**out, "_check": check}
