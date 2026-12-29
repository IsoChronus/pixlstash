"""What the app asks for after a browser opened it: one request after the other, the first page after a save, and six at once. And the server's memory."""
import time
from _b import digest, extras, page
from xperson import together
CLAIM = "requests that come one after the other use one warm connection: less memory, and the page after a save is read from the cache"
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, runs=20),
    "middle": dict(pictures=20_000, tags=10, embeddings=False, runs=12),
    "large": dict(pictures=100_000, tags=10, embeddings=False, runs=10),
}
WRITES = True


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


# The requests of one round, each sent after the answer to the one before it.
READS = {
    "first_page": page(), "far_page": page(offset=1200), "by_date": page(sort="DATE"), "people": "/characters", "sets": "/picture_sets",
    "projects": "/projects", "tags": "/tags", "folders": "/library/folders", "one_set": page(q="&set_id=1"),
}
# open_ms: the eight requests of a page that opens, sent at the same moment (the first of four times). It also makes the connections of the pool.
# <read>_ms: median of the rounds. after_save_*: the same page directly after a rating was saved. six_ms: six different pages at the same moment.
# mem_*: the server's memory above its level at rest after the start, before the first request. The same start for both versions.
METRICS = {
    "round_ms": dict(role="claim", unit="ms", need=1.05, floor=5), **{f"{k}_ms": G(.5) for k in READS}, "open_ms": G(20),
    "save_ms": G(.5), "after_save_first_ms": G(.5), "after_save_people_ms": G(.5), "six_ms": G(5), "six_max_ms": G(20), "cpu_s": G(.1, "s"),
    "mem_open": G(1, "MiB"), "mem_rounds": dict(role="claim", unit="MiB", need=1.1, floor=5), "mem_top": G(1, "MiB"), "mem_rest": G(1, "MiB"),
}


def seed(db, rng, case):
    extras(db, rng, case["pictures"])


def run(ctx):
    out, check, api = {}, {}, ctx.api
    mid = lambda v: sorted(v)[len(v) // 2]
    with ctx.serve("--settled") as s:
        c = ctx.login(s)
        def ok(r): assert r.status_code == 200, (r.request.url, r.status_code, r.text[:400]); return r
        def get(path): return ok(c.get(api + path)).content
        def at_once(paths):
            t0 = time.perf_counter(); _, wait = together(*[lambda q=q: get(q) for q in paths]); wait(); return (time.perf_counter() - t0) * 1e3

        start = s.mem("RssAnon"); base = s.mem(); s.reset_peak(); cpu = s.cpu()
        opening = [page(), page(offset=200), page(offset=400), "/characters", "/picture_sets", "/projects", "/tags", "/library/folders"]
        opens = [at_once(opening) for _ in range(4)]; out["open_ms"] = opens[0]; ctx.notes["opens"] = [round(x) for x in opens]
        out["mem_open"] = s.mem("RssAnon") - start
        seen, rounds = {k: [] for k in READS}, []
        with ctx.quiet():
            for n in range(16):
                t0 = time.perf_counter()
                for k, q in READS.items():
                    ms, body = ctx.once(lambda: get(q)); seen[k].append(ms)
                    if n == 0: check[k] = digest(body.decode("utf-8", "replace"))
                rounds.append((time.perf_counter() - t0) * 1e3)
        out["mem_rounds"] = s.mem("RssAnon") - start
        # The first round is the one after the opening, with the connections as the browser left them. The median leaves it out of the figure, the notes keep it.
        for k, v in seen.items(): out[f"{k}_ms"] = mid(v)
        out["round_ms"] = mid(rounds); ctx.notes["rounds"] = [round(x, 1) for x in rounds]
        saves, first, people = [], [], []
        with ctx.quiet():
            for n in range(16):
                ms, _ = ctx.once(lambda: ok(c.patch(f"{api}/pictures/{11 + n}", json={"score": n % 5 + 1}))); saves.append(ms)
                ms, _ = ctx.once(lambda: get(READS["first_page"])); first.append(ms)
                ms, _ = ctx.once(lambda: get("/characters")); people.append(ms)
        out["save_ms"], out["after_save_first_ms"], out["after_save_people_ms"] = mid(saves), mid(first), mid(people)
        ctx.notes["after"] = [[round(x, 1) for x in v] for v in (saves, first, people)]
        six = [at_once([page(offset=200 * (6 * n + k)) for k in range(6)]) for n in range(12)]
        out["six_ms"], out["six_max_ms"] = mid(six), max(six); ctx.notes["six"] = [round(x, 1) for x in six]
        out["mem_top"] = s.mem("VmHWM") - base
        time.sleep(3)
        out["mem_rest"], out["cpu_s"] = s.mem("RssAnon") - start, s.cpu() - cpu
        check["after"] = digest(get(READS["first_page"]).decode("utf-8", "replace"))
        c.close()
    return {**out, "_check": check}
