"""Face clusters: a person's faces are grouped once per strictness, for the cluster view and the grid filter."""
import contextlib, threading
import numpy as np
from _b import digest, extras, page, put, server
CLAIM = "centring on a face, opening again with other picks, an earlier strictness and the grid filter no longer group a person's faces again"
KW = dict(tags=5, embeddings=False, faces=0)
# *person*: how many faces person 1 has. *nobody*: how many pictures have a face without a person.
CASES = {
    "p50": dict(pictures=2000, person=50, nobody=400, **KW, runs=12),
    "p200": dict(pictures=20_000, person=200, nobody=4000, **KW, runs=10),
    "p1000": dict(pictures=2000, person=1000, nobody=400, **KW, runs=8),
    "p3000": dict(pictures=100_000, person=3000, nobody=20_000, **KW, runs=10),
}


def C(need, floor): return dict(role="claim", unit="ms", need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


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


def seed(db, rng, case):
    """Person 1 has *person* faces, spread over the library; person 2 has eight, to load the code before the clock starts.

    The four people of OTHERS have eight each: only that their groups take the kept places counts, not how long they take.
    Those of FEW have two to five faces of one look, and one more of their faces lies further off."""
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


def run(ctx):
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
