"""The memory of a person's cluster window, opened for the first time and again: growth, highest level and level afterwards."""
import ctypes, gc, pathlib, subprocess, sys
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
    # The server has made a person's thumbnail from a picture of *photo* megapixels before: from then on the C library keeps
    # large blocks in its heap, and where the next request finds room depends on it.
    "o100 photo": dict(pictures=2000, person=100, nobody=400, **KW, runs=16, photo=12),
    "o500 photo": dict(pictures=2000, person=500, nobody=400, **KW, runs=16, photo=12),
    "o1500 photo": dict(pictures=3000, person=1500, nobody=400, **KW, runs=16, photo=24),
    "o3000 photo": dict(pictures=6000, person=3000, nobody=400, **KW, runs=16, photo=12),
}
# A generated JPEG, made in a process of its own so that this one has decoded nothing before.
PHOTO = """import sys
from PIL import Image
w = int((float(sys.argv[1]) * 1.5e6) ** .5)
im = Image.effect_noise((w, int(w / 1.5)), 40).convert("RGB")
for path in sys.argv[2:]: im.save(path, "JPEG")
"""
def G(floor, unit="MiB"): return dict(role="guard", unit=unit, floor=floor)
# *_grow counts from the level right before that opening. *_top and *_rest count from the level before the small person's
# window loaded the code, so what each version still holds from earlier is in them. With "trim", free memory goes back to the system first.
# *_own is *_rest without the pages of program files (RssFile): the system holds those once for all programs, maps them 64 KiB at a time and drops them when it needs room.
METRICS = {"before": G(.05), "before_own": G(.05), "open_grow": G(.05), "open_top": G(.05), "open_rest": G(.05), "again_grow": G(.05), "again_top": G(.05), "again_rest": G(.05),
           "trim_rest": G(.05), "trim_grow": G(.05), "trim_top": G(.05), "open_own": G(.05), "again_own": G(.05), "trim_own": G(.05)}


def run(ctx):
    out, check = {}, {}
    libc = ctypes.CDLL(None)
    with server(ctx) as (srv, c):
        def ask(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()
        def view(t, who=1, more=""): return ask(f"/face-clusters?character_id={who}&threshold={t}{more}")
        if ctx.case.get("photo"):
            root = pathlib.Path(srv.vault.image_root)
            rows = srv.vault.db.run_immediate_read_task(lambda session: session.connection().exec_driver_sql(
                "SELECT p.id, p.file_path FROM face f JOIN picture p ON p.id = f.picture_id WHERE f.character_id = 2").all())
            files = [root / path for _, path in rows]; assert files
            for f in files: f.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([sys.executable, "-c", PHOTO, str(ctx.case["photo"]), *map(str, files)], check=True)
            r = c.get(ctx.api + "/characters/2/thumbnail"); assert r.status_code == 200, (r.status_code, r.text[:300])
            ctx.notes["after photo MiB"] = round(rss("VmRSS"), 1)
        gc.collect(); start, mine = rss("VmRSS"), rss("RssAnon")
        one = view(.45, 2)["clusters"][0]["members"][0]["picture_id"]
        view(.45, 2, f"&centre={one}&seed={one}"); ask(page("&character_id=2&face_cluster=1&face_cluster_threshold=0.45", 0))
        gc.collect(); out["before"], out["before_own"] = rss("VmRSS") - start, rss("RssAnon") - mine
        def step(name, t, who=1):
            with ctx.peak() as p: r = view(t, who)
            out[f"{name}_grow"], out[f"{name}_top"] = p.mib, rss("VmHWM") - start
            gc.collect(); out[f"{name}_rest"], out[f"{name}_own"] = rss("VmRSS") - start, rss("RssAnon") - mine; check[name] = digest(r)
        step("open", .45); step("again", .35)
        libc.malloc_trim(0); step("trim", .55)
    return {**out, "_check": check}
