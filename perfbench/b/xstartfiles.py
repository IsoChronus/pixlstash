"""Opening PixlStash: the script and the stylesheet that the page needs before it shows anything are smaller.

Reached by: every visit, on the server's own computer and from another device, for the first time and later.
Each run starts with an empty browser folder: one first visit, then three later visits with the kept cache (their median is again_*).
Each later visit also opens the sort menu and the settings dialog for the first time in that page.
All times but menu_ms and settings_ms are on the page's own clock, from the start of the navigation. Another device = the name "pixlstash.test", as in xgzip.
"the look": no times. Many views, the open settings and the lightbox: no element may be left that Vue did not know (<v-...>), and the computed style of
one element per class list goes into the notes, to compare the arms with each other and develop with itself. A trace of a first and a later visit is there too.
"""
import gzip, os, re, shutil

import _web, xgzip

CLAIM = "The app's start files are about 6 % smaller, so every visit has less to fetch and to read before the first paint"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"this machine": dict(pictures=2000, runs=30, **S), "another device, no limit": dict(pictures=2000, away=True, runs=20, **S),
         "wired network, 1 Gbit/s": dict(pictures=2000, latency=1, mbit=1000, runs=12, **S), "home network, 100 Mbit/s": dict(pictures=2000, latency=5, mbit=100, runs=10, **S),
         "weak Wi-Fi or mobile, 20 Mbit/s": dict(pictures=2000, latency=20, mbit=20, runs=10, **S),
         "this machine, 20,000 pictures": dict(pictures=20_000, runs=12, **S), "this machine, 100,000 pictures": dict(pictures=100_000, runs=10, **S),
         "the look": dict(pictures=2000, look=True, runs=2, **S)}
_ms = lambda floor, **more: dict(unit="ms", floor=floor, **more)
METRICS = {"first_load_bytes": dict(role="claim", unit="B", need=1.053, floor=150_000),
           "files_ms": _ms(2, role="claim", need=1.03), "again_files_ms": _ms(2, role="claim", need=1.03),
           "paint_ms": _ms(5, role="claim", need=1.015), "again_paint_ms": _ms(5, role="claim", need=1.015),
           "open_ms": _ms(20), "again_open_ms": _ms(20),
           **{f"{v}{k}_ms": _ms(5) for v in ("", "again_") for k in ("script", "style", "task")}, "browser_cpu_ms": _ms(20), "again_browser_cpu_ms": _ms(20),
           "heap_mib": dict(unit="MiB", floor=.5), "page_mib": dict(unit="MiB", floor=2), "menu_ms": _ms(10), "settings_ms": _ms(10), "server_cpu_ms": _ms(20),
           "unknown_tags": dict(unit="", floor=0)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx)


def run(ctx):
    import httpx
    out = {}
    shutil.rmtree(f"{ctx.tmp}/browser", ignore_errors=True)  # the folder of the last run holds a full cache
    with _web.serve(ctx) as s:
        ctx.notes["idle_s"] = _web.idle(s)
        page = httpx.get(s.url + "/").text
        names = sorted(set(re.findall(r'(?:src|href)="(/assets/[^"]+)"', page))); assert names, page[:500]
        got, _ = xgzip.fetch(s.port, names, xgzip.AWAY); assert all(v[0] == 200 for v in got.values())
        out["first_load_bytes"] = sum(len(v[2]) for v in got.values())
        files = xgzip.unpack(got); ctx.notes["start_files"] = {n: [len(b), len(gzip.compress(b, 9))] for n, b in files.items()}
        ctx.notes["icon_rules_bytes"] = sum(len(m) for n, b in files.items() if n.endswith(".css") for m in re.findall(rb'\.mdi-[\w-]+::?before\s*\{[^}]*\}', b))
        folder = f"{ctx.code}/pixlstash/frontend/dist/assets"; ctx.notes["build_bytes"] = sum(os.path.getsize(f"{folder}/{f}") for f in os.listdir(folder))
        cpu = s.cpu(); web = _web.node(ctx, "xstartfiles.mjs", s, timeout=1500)
        if not ctx.case.get("look"): out["server_cpu_ms"] = (s.cpu() - cpu) * 1e3
        ctx.notes["web"] = web.pop("_notes", None); out.update(web)
    return out
