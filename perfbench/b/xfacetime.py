"""Face search with 50,000 faces: the mean time of many searches, and how much of it Python's garbage collector takes."""
import gc, time
import xfacesearch as base
from _b import digest, server
CLAIM = "a face search with 50,000 faces takes no longer than before"
CASES = {"f50k": {**base.CASES["f50k"], "runs": 10}}
N = 30


def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {"person_mean": G(35), "viewer_mean": G(35), "person_rest": G(35), "viewer_rest": G(35), "person_gc": G(35), "viewer_gc": G(35),
           "person_full": G(1, "n"), "viewer_full": G(1, "n")}
seed = base.seed


def run(ctx):
    out, check = {}, {}
    with server(ctx) as (srv, c):
        def ask(q):
            r = c.post(f"{ctx.api}/pictures/face-search?{q}"); assert r.status_code == 200, (q, r.status_code, r.text[:300]); return r.json()
        first = srv.vault.db.run_immediate_read_task(lambda s: s.connection().exec_driver_sql(
            "SELECT f.id FROM face f JOIN picturesetmember m ON m.picture_id = f.picture_id WHERE m.set_id = ? AND f.face_index = 0 ORDER BY f.id LIMIT 1", (base.SHARED,)).scalar())
        queries = {"person": "source_character_id=1&top_n=500&threshold=0.5&exclude_character_id=1&include_reference_scores=true",
                   "viewer": f"source_face_id={first}&top_n=500"}
        spent, full, began = [0.0], [0], [0.0]

        def watch(phase, info):
            if phase == "start": began[0] = time.perf_counter()
            else:
                spent[0] += time.perf_counter() - began[0]; full[0] += info["generation"] == 2

        for name, q in queries.items():
            check[name] = digest(ask(q)); ask(q); gc.collect()
            spent[0], full[0] = 0.0, 0; gc.callbacks.append(watch)
            try:
                t = time.perf_counter()
                for _ in range(N): ask(q)
                whole = time.perf_counter() - t
            finally: gc.callbacks.remove(watch)
            out[f"{name}_mean"] = whole / N * 1e3; out[f"{name}_gc"] = spent[0] / N * 1e3
            out[f"{name}_rest"] = (whole - spent[0]) / N * 1e3; out[f"{name}_full"] = float(full[0])
    return {**out, "_check": check}
