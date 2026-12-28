"""Find similar pictures: the stored vectors of all pictures are prepared in one batch."""
from _b import digest, extras, server
CLAIM = "100,000 pictures are prepared in 0.34 s instead of 0.53 to 0.73 s (768 numbers per picture; the app's own model stores 512)"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=10),
    "two_models": dict(pictures=100_000, tags=5, faces=0, runs=8, mixed=True),  # half the pictures come from an older model with 768 numbers
}
G = dict(role="guard", unit="ms", floor=50)
METRICS = {"search": dict(role="claim", unit="ms", need=1.2, floor=100), "step": dict(role="claim", unit="ms", need=1.5, floor=100), "from_set": G, "within_set": G, "visitor": G, "search_peak": dict(role="guard", unit="mib", floor=50)}


def seed(db, rng, case):
    import numpy as np
    n = case["pictures"]; extras(db, rng, n, faces=False)
    if case.get("mixed"):
        for st in range(2, n + 1, 2000):
            v = rng.standard_normal((1000, 768), dtype=np.float32); v /= np.linalg.norm(v, axis=1, keepdims=True)
            db.executemany("UPDATE picture SET image_embedding=? WHERE id=?", [(v[k].tobytes(), st + 2 * k) for k in range(1000)])


def run(ctx):
    from pixlstash.services import search_query_service as service
    with server(ctx) as (srv, c):
        out, check, size = {}, {}, {}
        def post(q, client=None):
            r = (client or c).post(ctx.api + "/pictures/likeness-search?" + q); assert r.status_code == 200, r.text[:500]; return r.json()
        def one(name, q, client=None, n=5):
            v = post(q, client); check[name] = digest([(x["picture_id"], round(x["likeness"], 4)) for x in v]); size[name] = len(v); out[name] = ctx.time(lambda: post(q, client), n=n)
        app = "source_picture_id=3&top_n=100"
        one("search", app); one("from_set", "source_set_id=2&top_n=100&include_tag_counts=true"); one("within_set", app + "&set_id=1"); one("visitor", app.replace("=3&", "=39&"), ctx.visitor(srv, c, "picture_set", 40))
        out["step"] = ctx.time(lambda: service.fetch_candidate_clip_embeddings(srv.vault.db, None), n=3)
        with ctx.peak() as p: post(app)
        out["search_peak"] = p.mib; ctx.notes["sizes"] = size
        return {**out, "_check": check}
