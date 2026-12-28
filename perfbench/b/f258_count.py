"""How often each picture is compared with the search text during one search, counted."""
import sqlite3
from _b import digest, server, stand_in
from f258 import seed  # noqa: F401
CLAIM = "each picture is compared once instead of twice"
CASES = {"small": dict(pictures=2000, tags=10, faces=0, runs=2), "large": dict(pictures=100_000, tags=10, faces=0, runs=2), "many_hits": dict(pictures=100_000, tags=10, faces=0, runs=2, word="meadow")}
METRICS = {"text_a_picture": dict(role="claim", unit="calls", need=1.1, floor=.01), "clip_a_picture": dict(role="claim", unit="calls", need=1.1, floor=.01), "results": dict(role="guard", unit="", floor=1)}


def run(ctx):
    from pixlstash.utils.image_processing.image_utils import ImageUtils
    n, seen, real = ctx.case["pictures"], {}, ImageUtils.cosine_similarity
    def counted(a, b): seen[len(a or b"")] = seen.get(len(a or b""), 0) + 1; return real(a, b)
    ImageUtils.cosine_similarity = staticmethod(counted)
    with server(ctx) as (srv, c):
        db = sqlite3.connect(ctx.vault_file()); stand_in(srv, db, [11, 401, 777, 1203], list(range(21, 1221, 100)))
        ctx.notes["widths"] = [db.execute(f"SELECT length({x}) FROM picture WHERE id=5").fetchone()[0] for x in ("text_embedding", "image_embedding")]; db.close()
        with ctx.sql() as q: r = c.get(ctx.api + f"/pictures/search?query={ctx.case.get('word', 'zebra')}&top_n=10000&fields=grid"); assert r.status_code == 200, r.text[:300]
        ctx.notes["seen"] = dict(seen); ctx.notes["sql"] = [t for t in q.texts if "cosine" in t][:3]; w = ctx.notes["widths"]
        return {"text_a_picture": seen.get(w[0], 0) / n, "clip_a_picture": seen.get(w[1], 0) / n, "results": len(r.json()), "_check": digest([p["id"] for p in r.json()])}
