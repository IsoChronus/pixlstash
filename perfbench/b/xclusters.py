"""Face clusters: a person's faces are grouped once per strictness, for the cluster view and the grid filter."""
import contextlib, gc, json, threading, tracemalloc
import numpy as np
from _b import digest, extras, page, put, server
CLAIM = "centring on a face, opening again with other picks, an earlier strictness and the grid filter no longer group a person's faces again"
KW = dict(tags=5, embeddings=False, faces=0)
# *person*: how many faces person 1 has. *nobody*: how many pictures have a face without a person.
CASES = {
    "p50": dict(pictures=2000, person=50, nobody=400, **KW, runs=12),
    "p200": dict(pictures=20_000, person=200, nobody=4000, **KW, runs=10),
    "p1000": dict(pictures=2000, person=1000, nobody=400, **KW, runs=8),
    # Without the steps beside busy work: develop needs minutes for each, and one call may take at most 30 minutes.
    "p3000": dict(pictures=100_000, person=3000, nobody=20_000, **KW, runs=10, busy=False),
    # Small people, with data and steps of their own (small_seed, small_run). Time and bytes are taken in different processes.
    "small": dict(pictures=2000, small="time", **KW, runs=24),
    "bytes": dict(pictures=2000, small="bytes", **KW, runs=24),
}


def C(need, floor): return dict(role="claim", unit="ms", need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)
def S(unit="ms"): return dict(role="guard", unit=unit, floor=0, limit=1.0)  # any loss is WORSE when its whole interval is one, however small


METRICS = {
    "centre_ms": C(3, 100),  # a face is clicked
    "back_ms": C(3, 100),  # an earlier strictness
    "seed_ms": C(1.5, 100),  # opened again with other picks: the groups at Normal are kept already, so not a first opening with picks
    "grid_ms": C(1.5, 100),  # the first grid page of a cluster whose groups the filter menu has just asked for
    "open_ms": G(20), "strict_ms": G(20), "open_peak": G(20, "MiB"),
    "away_ms": G(20),  # the next grid page of a cluster after four other people were opened
    # A new strictness is one nobody asked for before, so neither arm has kept its groups.
    "few_ms": G(2),  # first opening of people with 2 to 5 faces, each at three new strictnesses
    "fresh_grid_ms": G(20),  # the first grid page of a cluster at a new strictness
    # The same steps while another thread of the server computes (see beside()).
    "busy_new_ms": G(20), "busy_few_ms": G(20), "busy_fresh_grid_ms": G(20),
    "busy_centre_ms": C(2, 100), "busy_back_ms": C(2, 100), "busy_seed_ms": C(1.5, 100), "busy_grid_ms": C(1.5, 100),
    "busy_next_ms": G(20),  # the next grid page of a cluster whose groups the grid has just asked for
    # Case small: the first opening at five new strictnesses. 60 and 74 faces are two equal looks, below the limit from which groups
    # are kept; 80 and 100 are six uneven looks, just above it.
    **{f"{busy}first{n}_ms": S() for busy in ("", "busy_") for n in (60, 74, 80, 100)},
    "few_grid_ms": S(), "busy_few_grid_ms": S(),  # the first grid page of people with 2 to 5 faces, nothing kept
    # Case bytes (tracemalloc). The highest point of one request above its start: the first opening, a click, the first grid page.
    **{f"{step}{n}_peak": S("KiB") for step in ("open", "click", "grid") for n in (60, 74)},
    # Four people of 80 faces one after the other, in two equal looks or all apart. top: the highest point since the first of them,
    # so what is kept and the running request together. kept: what is left after the last. view: only the window; both: window and grid.
    **{f"{shape}_{use}_{what}": S("KiB") for shape in ("two", "apart") for use in ("view", "both") for what in ("top", "kept")},
}
OTHERS = 3, 4, 5, 6
FEW = {7: 2, 8: 3, 9: 4, 10: 5}  # person: how many faces


@contextlib.contextmanager
def beside():
    """One thread that computes in pure Python, as the background tasks and the planner do in the server's process.

    A step that gives up the interpreter lock gets it back after up to 5 ms, the default switch interval."""
    stop = False
    def loop():
        x = 0
        while not stop: x += 1
    t = threading.Thread(target=loop, daemon=True); t.start()
    try: yield
    finally: stop = True; t.join()


def looks(rng, count):
    """*count* embeddings of one person, scaled as the face model writes them.

    Six looks (hair, glasses, age, drawn styles), each its own distance from one base face; a look has 40, 25, 15, 10, 6 or
    4 % of the faces. A face lies 0.3 to 0.9 from its look, so sharp and poor pictures of it differ. Three faces in a
    hundred are of somebody else: a wrong assignment.
    """
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)
    noise = lambda *shape: unit(rng.standard_normal(shape))
    look = unit(noise(1, 512) + np.linspace(.5, 1.2, 6)[:, None] * noise(6, 512))
    own = look[rng.choice(6, count, p=[.4, .25, .15, .1, .06, .04])]
    out = unit(own + rng.uniform(.3, .9, (count, 1)) * noise(count, 512))
    wrong = rng.random(count) < .03
    out[wrong] = noise(int(wrong.sum()), 512)
    return (out * rng.uniform(17, 24, (count, 1))).astype(np.float32), look


def equal(rng, count, k):
    """*count* embeddings of one person in *k* looks of the same size; with *k* = *count* no two belong together."""
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)
    own = unit(rng.standard_normal((k, 512)))[np.arange(count) % k]
    return (20 * unit(own + rng.uniform(.3, .8, (count, 1)) * unit(rng.standard_normal((count, 512))))).astype(np.float32)


# person: (faces, equal looks), 0 for the six uneven looks of looks(). 15, 20 and 30 only load the code.
SMALL = {2: (8, 0), 11: (60, 2), 12: (74, 2), 13: (80, 0), 14: (100, 0), 15: (74, 2),
         **{who: (80, 2) for who in range(20, 25)}, **{who: (80, 80) for who in range(30, 35)}}


def small_seed(db, rng):
    """The people of SMALL and FEW, each with pictures of their own."""
    extras(db, rng, 2000, people=0)
    free = iter(p for p in range(1, 2001) if p % 50)
    put(db, "character", ("id", "name"), [(who, f"Person {who}") for who in (*SMALL, *FEW)])
    people = {who: equal(rng, n, k) if k else looks(rng, n)[0] for who, (n, k) in SMALL.items()}
    people.update({who: equal(rng, n, 1) for who, n in FEW.items()})
    put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
        [(next(free), 0, 0, who, "[100, 120, 400, 520]", v.tobytes(), "buffalo_l") for who, faces in people.items() for v in faces])


def seed(db, rng, case):
    """Person 1 has *person* faces, spread over the library; person 2 has eight, to load the code before the clock starts.

    The four people of OTHERS have eight each: only that their groups take the kept places counts, not how long they take.
    Those of FEW have two to five faces of one look, and one more of their faces lies further off."""
    if "small" in case: return small_seed(db, rng)
    n = case["pictures"]; extras(db, rng, n, people=0)
    live = [p for p in range(1, n + 1) if p % 50]
    mine = live[::len(live) // case["person"]][:case["person"]]; taken = set(mine)
    rest = [p for p in live if p not in taken]
    nobody = rest[::len(rest) // case["nobody"]][:case["nobody"]]; taken.update(nobody)
    free = [p for p in rest if p not in taken]; warm = free[:8]; assert len(free) >= 60
    vectors, look = looks(rng, len(mine))
    # Forty faces of nobody look like the person: the view offers them beside the picks.
    others = rng.standard_normal((len(nobody), 512)).astype(np.float32)
    alike = rng.choice(len(nobody), 40, replace=False)
    others[alike] = 20 * (look[0] + .8 * others[alike] / np.linalg.norm(others[alike], axis=1, keepdims=True))
    put(db, "character", ("id", "name"), [(who, f"Person {who}") for who in (1, 2, *OTHERS, *FEW)])
    faces = [(p, 1, v) for p, v in zip(mine, vectors)] + [(p, None, v) for p, v in zip(nobody, others)] + [(p, 2, v) for p, v in zip(warm, looks(rng, 8)[0])]
    for k, who in enumerate(OTHERS, 1): faces += [(p, who, v) for p, v in zip(free[8 * k:8 * k + 8], looks(rng, 8)[0])]
    few = iter(free[40:])
    for who, count in FEW.items():
        own = look[0] + .4 * rng.standard_normal((count, 512)) / 512 ** .5; own[-1] += .8 * rng.standard_normal(512) / 512 ** .5
        faces += [(next(few), who, (20 * v).astype(np.float32)) for v in own]
    put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
        [(p, 0, 0, who, "[100, 120, 400, 520]", v.tobytes(), "buffalo_l") for p, who, v in faces])


def small_run(ctx):
    out, check = {}, {}
    with server(ctx) as (srv, c):
        def ask(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.content

        def view(who, t=.45, more=""): return ask(f"/face-clusters?character_id={who}&threshold={t}{more}")
        def grid(who, t=.45): return ask(page(f"&character_id={who}&face_cluster=1&face_cluster_threshold={t}"))
        def first(who): return json.loads(view(who))["clusters"][0]["members"][0]["picture_id"]

        view(2); grid(2); view(2, more=f"&centre={first(2)}")  # load the code

        def median(name, asked):
            times = []
            for key, fn in asked: ms, rows = ctx.once(fn); times.append(ms); check[f"{name} {key}"] = digest(json.loads(rows))
            ctx.notes[name] = [round(x, 3) for x in times]; out[name] = sorted(times)[len(times) // 2]

        if ctx.case["small"] == "time":
            for busy, by in (("", contextlib.nullcontext), ("busy_", beside)):
                off = .01 if busy else 0
                with by():
                    view(2)
                    for who in (11, 12, 13, 14):
                        median(f"{busy}first{SMALL[who][0]}_ms", [(t, lambda t=t: view(who, t)) for t in (.34 + off, .39 + off, .44 + off, .49 + off, .54 + off)])
                    median(f"{busy}few_grid_ms", [((who, t), lambda who=who, t=t: grid(who, t)) for t in (.34 + off, .44 + off, .54 + off) for who in FEW])
            return {**out, "_check": check}

        # Bytes. Each step first runs for a person of the same size, so that what is only made once is there before the count.
        # Garbage is collected between the requests and not inside one: it would come at another moment in each version.
        def bare(fn):
            gc.collect(); gc.disable()
            try: return fn()
            finally: gc.enable()

        centre = {who: first(who) for who in (11, 12, 15)}
        steps = {"open": view, "click": lambda who: view(who, more=f"&centre={centre[who]}"), "grid": grid}
        for step, fn in steps.items():
            fn(15); fn(15)
            for who in (11, 12):
                view(2)
                with ctx.pyheap() as p: rows = bare(lambda: fn(who))
                out[f"{step}{SMALL[who][0]}_peak"] = p.mib * 1024; check[f"{step} {who}"] = digest(json.loads(rows)); del rows

        for shape, warm in (("two", 20), ("apart", 30)):
            for use, t, asked in (("view", .45, (view,)), ("both", .5, (view, grid, grid))):
                # Another strictness for the second use, so that it finds nothing kept.
                for fn in asked * 2: fn(warm, t)
                with ctx.pyheap() as p:
                    start = tracemalloc.get_traced_memory()[0]
                    for who in range(warm + 1, warm + 5):
                        for fn in asked: bare(lambda: fn(who, t))
                    gc.collect(); kept = tracemalloc.get_traced_memory()[0] - start
                out[f"{shape}_{use}_top"], out[f"{shape}_{use}_kept"] = p.mib * 1024, kept / 1024
                for fn in asked[:2]: check[f"{shape} {use} {fn.__name__}"] = [digest(json.loads(fn(who, t))) for who in range(warm + 1, warm + 5)]
    return {**out, "_check": check}


def run(ctx):
    if "small" in ctx.case: return small_run(ctx)
    out, check = {}, {}
    # The three steps of the view's strictness control: normal, loose and strict.
    NORMAL, LOOSE, STRICT = .45, .35, .55
    with server(ctx) as (srv, c):
        def ask(path):
            r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()

        def view(threshold, who=1, more=""): return ask(f"/face-clusters?character_id={who}&threshold={threshold}{more}")
        def grid(threshold, who=1, offset=0): return ask(page(f"&character_id={who}&face_cluster=1&face_cluster_threshold={threshold}", offset))

        # Load the code (scipy, the first query plans) on the small person.
        one = view(NORMAL, 2)["clusters"][0]["members"][0]["picture_id"]
        view(NORMAL, 2, f"&centre={one}&seed={one}"); grid(NORMAL, 2)

        with ctx.peak() as p: out["open_ms"], opened = ctx.once(lambda: view(NORMAL))
        out["open_peak"] = p.mib; check["open"] = digest(opened)
        a, loose = ctx.once(lambda: view(LOOSE)); b, strict = ctx.once(lambda: view(STRICT))
        out["strict_ms"] = (a + b) / 2; check["loose"], check["strict"] = digest(loose), digest(strict)
        ctx.notes["groups"] = {str(x["threshold"]): [len(x["clusters"]), x["clusters"][0]["size"], len(x["unclustered"])] for x in (loose, opened, strict)}

        members = [m["picture_id"] for m in strict["clusters"][0]["members"]]
        clicks = iter(members * 9)
        check["centre"] = digest(view(STRICT, more=f"&centre={members[-1]}"))
        out["centre_ms"] = ctx.time(lambda: view(STRICT, more=f"&centre={next(clicks)}"), n=3)

        steps = iter([NORMAL, LOOSE] * 9)
        check["back"] = [digest(view(NORMAL)), digest(view(LOOSE))]
        out["back_ms"] = ctx.time(lambda: view(next(steps)), n=3, warm=0)

        picks = lambda k: "".join(f"&seed={p}" for p in members[k:k + 5])
        seeded = view(NORMAL, more=picks(0)); check["seed"] = digest(seeded)
        ctx.notes["probable"] = sum(bool(m.get("probable")) for m in seeded["seeded"]["members"])
        turns = iter(range(1, 99))
        out["seed_ms"] = ctx.time(lambda: view(NORMAL, more=picks(next(turns))), n=3, warm=0)

        # "Cluster 1" is picked in the grid's filter, whose menu has just asked the view for that strictness.
        times = []
        for t in (NORMAL, LOOSE, STRICT):
            ms, rows = ctx.once(lambda: grid(t)); times.append(ms); check[f"grid{t}"] = digest(rows)
            ctx.notes.setdefault("grid_rows", []).append(len(rows if isinstance(rows, list) else rows.get("pictures", rows)))
        out["grid_ms"] = sorted(times)[1]

        # The grid shows the first page of the cluster, four other people's windows are opened, and the grid scrolls on.
        # A cluster of fewer than 200 faces (case p50) has no second page: the answer is empty, the groups are asked for all the same.
        times = []
        for t in (NORMAL, LOOSE, STRICT):
            grid(t)
            for who in OTHERS: view(NORMAL, who)
            ms, rows = ctx.once(lambda: grid(t, offset=200)); times.append(ms); check[f"next{t}"] = digest(rows)
            ctx.notes.setdefault("next_rows", []).append(len(rows if isinstance(rows, list) else rows.get("pictures", rows)))
        out["away_ms"] = sorted(times)[1]

        def median(kind, asked):
            times = []
            for name, fn in asked: ms, rows = ctx.once(fn); times.append(ms); check[f"{kind} {name}"] = digest(rows)
            ctx.notes[kind] = [round(x, 3) for x in times]; return sorted(times)[len(times) // 2]
        few = lambda steps: [((who, t), lambda who=who, t=t: view(t, who)) for t in steps for who in FEW]
        first = lambda steps: [(t, lambda t=t: grid(t)) for t in steps]
        out["few_ms"] = median("few", few((.34, .44, .54)))
        out["fresh_grid_ms"] = median("fresh_grid", first((.36, .46, .56)))

        if not ctx.case.get("busy", True): return {**out, "_check": check}
        with beside():
            view(NORMAL, 2)
            out["busy_new_ms"] = median("busy_new", [(t, lambda t=t: view(t)) for t in (.37, .47, .57)])
            out["busy_few_ms"] = median("busy_few", few((.38, .48, .58)))
            out["busy_fresh_grid_ms"] = median("busy_fresh_grid", first((.39, .49, .59)))
            view(LOOSE); view(NORMAL); view(STRICT)
            out["busy_centre_ms"] = ctx.time(lambda: view(STRICT, more=f"&centre={next(clicks)}"), n=5, warm=0)
            out["busy_back_ms"] = ctx.time(lambda: view(next(steps)), n=5, warm=0)
            out["busy_seed_ms"] = ctx.time(lambda: view(NORMAL, more=picks(next(turns))), n=5, warm=0)
            # The window asks for a strictness first, then the grid shows its first and its next page.
            times, nexts = [], []
            for t in (.41, .51, .61):
                view(t); ms, rows = ctx.once(lambda: grid(t)); times.append(ms); check[f"busy grid{t}"] = digest(rows)
                nexts += [ctx.once(lambda: grid(t, offset=200))[0] for _ in range(3)]
            out["busy_grid_ms"], out["busy_next_ms"] = sorted(times)[1], sorted(nexts)[4]
            ctx.notes["busy_grid"], ctx.notes["busy_next"] = times, nexts
    return {**out, "_check": check}
