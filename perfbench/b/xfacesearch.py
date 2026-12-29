"""Face search: the stored embeddings of all faces are unpacked in one pass, for "Suggest more pictures" and a search from one face."""
import contextlib, ctypes, threading
import numpy as np
from _b import digest, extras, put, server
from one import rss
CLAIM = "a face search no longer unpacks and copies the stored faces one by one"
KW = dict(tags=5, embeddings=False, faces=0)
# *found*: how many faces the library has. One live picture in ten that has a face has two.
CASES = {
    "f50": dict(pictures=300, found=50, **KW, runs=16),
    "f500": dict(pictures=2000, found=500, **KW, runs=16),
    "f10k": dict(pictures=20_000, found=10_000, **KW, runs=8),
    # At this size the searches beside other work take longer than one run may: see xfacetime.py for the times.
    "f50k": dict(pictures=100_000, found=50_000, **KW, runs=10, busy=False),
    # Nine faces in ten were found by another face model, as after a change of model until they are read again.
    "f500 two models": dict(pictures=2000, found=500, other=10, **KW, runs=16),
    "f10k two models": dict(pictures=20_000, found=10_000, other=10, **KW, runs=10),
    "f30k two models": dict(pictures=60_000, found=30_000, other=10, **KW, runs=10, busy=False),
    # An old library, whose faces record no model.
    "f50 no model": dict(pictures=300, found=50, model=None, **KW, runs=16),
    "f10k no model": dict(pictures=20_000, found=10_000, model=None, **KW, runs=8, busy=False),
    # A person with ten reference faces.
    "f10k ten": dict(pictures=20_000, found=10_000, named=10, **KW, runs=8, busy=False),
}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {"person_ms": C(1.5, 100), "viewer_ms": C(1.5, 100), "peak": C(1.3, 50, "MiB"), "viewer_peak": C(1.3, 50, "MiB"), "link_ms": G(5),
           # From one start, before the first whole search: the highest level of the first two, and what is left after all of them.
           "highest": G(5, "MiB"), "left": G(5, "MiB"),
           "busy_person_ms": G(20), "busy_viewer_ms": G(20)}  # the same searches beside a thread that computes in pure Python
SHARED = 99


@contextlib.contextmanager
def beside():
    """One thread that computes in pure Python, as the background tasks do in the server's process: see xclusters.py."""
    stop = False
    def loop():
        x = 0
        while not stop: x += 1
    t = threading.Thread(target=loop, daemon=True); t.start()
    try: yield
    finally: stop = True; t.join()


def seed(db, rng, case):
    """Person 1 has five named faces. Set 99, behind the share link, has 200 pictures with a face.

    The embeddings are made, not taken from pictures: 300 people, each a random direction, and each face is its person's
    direction plus noise of 0.8 to 1.6 times its length, so two faces of one person have a cosine of about 0.3 to 0.6 and
    two of different people about 0. The lengths are 17 to 24, as the face model writes them. Person 1 has five in a
    hundred of the faces nobody has named. One face in a hundred repeats the one before it bit for bit, as in a picture
    that was imported twice, so equal scores are in the answers.
    """
    n = case["pictures"]; extras(db, rng, n, people=0); NAMED = case.get("named", 5); model = case.get("model", "buffalo_l")
    # The first face of the first shared picture is slot 0, so it is of the model in use, as are the named ones.
    pack = lambda i: model if i in named or i % case.get("other", 1) == 0 else "auraface"
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)
    live = [p for p in range(1, n + 1) if p % 50]; want = case["found"]
    one = round(want / 1.1); where = live[::len(live) // one][:one]
    slots = sorted([(p, 0) for p in where] + [(p, 1) for p in where[::10][:want - one]])
    people = unit(rng.standard_normal((300, 512)))
    put(db, "character", ("id", "name"), [(1, "Person 1")])
    put(db, "pictureset", ("id", "name", "locked"), [(SHARED, "Shared", 0)])
    named = {i * (len(slots) // NAMED) for i in range(NAMED)}
    for st in range(0, len(slots), 1000):
        part = slots[st:st + 1000]; m = len(part)
        who = rng.integers(1, 300, m); who[rng.random(m) < .05] = 0
        who[[k for k in range(m) if st + k in named]] = 0
        v = unit(people[who] + rng.uniform(.8, 1.6, (m, 1)) * unit(rng.standard_normal((m, 512)))) * rng.uniform(17, 24, (m, 1))
        v = v.astype(np.float32)
        for k in range(50, m, 100): v[k] = v[k - 1]
        put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
            [(p, 0, q, 1 if st + k in named else None, "[100, 120, 400, 520]", v[k].tobytes(), pack(st + k)) for k, (p, q) in enumerate(part)])
    # Up to ten five-star pictures give a reference face each; without them the app takes five faces.
    if NAMED > 5: db.executemany("UPDATE picture SET score = 5 WHERE id = ?", [(slots[i][0],) for i in named])
    put(db, "picturesetmember", ("set_id", "picture_id"), [(SHARED, p) for p in where[::max(1, len(where) // 200)][:200]])


def run(ctx):
    out, check = {}, {}
    with server(ctx) as (srv, c):
        def ask(q, client=c):
            r = client.post(f"{ctx.api}/pictures/face-search?{q}"); assert r.status_code == 200, (q, r.status_code, r.text[:300]); return r.json()

        # The first face of the first shared picture, whatever its id is.
        first = srv.vault.db.run_immediate_read_task(lambda s: s.connection().exec_driver_sql(
            "SELECT f.id FROM face f JOIN picturesetmember m ON m.picture_id = f.picture_id WHERE m.set_id = ? AND f.face_index = 0 ORDER BY f.id LIMIT 1", (SHARED,)).scalar())
        # The queries of the app: characterFaceSearch and faceSearch in frontend/src/api/pictures.js.
        person = "source_character_id=1&top_n=500&threshold=0.5&exclude_character_id=1&include_reference_scores=true"
        viewer = f"source_face_id={first}&top_n=500"

        # The visitor comes first: a search of 200 pictures loads the code before the memory of a whole search is measured.
        link = ctx.visitor(srv, c, "picture_set", SHARED)
        shared = ask(viewer, link); check["link"] = digest(shared)
        start = rss("VmRSS")
        with ctx.peak() as p: suggested = ask(person)
        out["peak"] = p.mib; high = rss("VmHWM"); check["person"] = digest(suggested)
        # Give back what the person search left behind, or the level that the viewer search starts from holds part of it.
        ctypes.CDLL(None).malloc_trim(0)
        with ctx.peak() as p: seen = ask(viewer)
        out["viewer_peak"] = p.mib; out["highest"] = max(high, rss("VmHWM")) - start; check["viewer"] = digest(seen)
        assert suggested and len(suggested[0]["reference_likeness"]) == ctx.case.get("named", 5), "the person's faces are the query"
        ctx.notes["matches"] = dict(person=len(suggested), viewer=len(seen), link=len(shared))
        ctx.notes["equal_scores"] = len(seen) - len({m["likeness"] for m in seen})

        out["person_ms"] = ctx.time(lambda: ask(person))
        out["viewer_ms"] = ctx.time(lambda: ask(viewer))
        out["link_ms"] = ctx.time(lambda: ask(viewer, link), n=9)
        out["left"] = max(0.0, rss("VmRSS") - start)
        if ctx.case.get("busy", True):
            with beside():
                out["busy_person_ms"] = ctx.time(lambda: ask(person), n=3, warm=0)
                out["busy_viewer_ms"] = ctx.time(lambda: ask(viewer), n=3, warm=0)
    return {**out, "_check": check}
