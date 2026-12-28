"""An export reads the folder list once and does not use the library's one writer."""
import _areaD as D
CLAIM = "Exporting pictures asked the library for its folder list again for every picture (500 pictures with tags: 454 -> 5 statements). It also waited for other saves, and made them wait"
CASES = {
    "small": dict(pictures=2000, tags=20, faces=1, embeddings=True, runs=6),            # a project of 100 pictures
    "large": dict(pictures=100_000, tags=20, faces=1, embeddings=False, runs=8),        # a project of 5,000 pictures of 0.2 MB; 8 runs: one run writes four ZIPs
}
# Small pictures (0.2 MB) are the best case for the time: the statements cost the same for a picture of 5 MB, but writing it takes longer.
METRICS = {
    "statements": dict(role="claim", unit="n", need=10, floor=50),
    "export_busy": dict(role="claim", unit="ms", need=1.2, floor=1000),      # while big saves run
    "save_longest": dict(role="claim", unit="ms", need=1.2, floor=50),       # what a small save waits during an export
    "export": dict(role="guard", unit="ms", floor=300), "chosen": dict(role="guard", unit="ms", floor=300),
    "share_link": dict(role="guard", unit="ms", floor=300), "training_count": dict(role="guard", unit="ms", floor=50),
    "memory": dict(role="guard", unit="MiB", floor=30),
}
URL = "/pictures/export?project_id=1&caption_mode=tags"


def prepare(ctx):
    with ctx.server() as (srv, _):
        D.linked_photos(ctx, srv, [r[0] for r in D.rows(ctx, "SELECT picture_id FROM pictureprojectmember WHERE project_id=1 UNION SELECT picture_id FROM picturesetmember WHERE set_id=1 UNION SELECT id FROM picture WHERE id <= 250")])


def run(ctx):
    from pixlstash.utils.service.export_utils import ExportUtils
    with ctx.server() as (srv, c):
        link = ctx.visitor(srv, c); chosen = {"picture_ids": list(range(1, 251))}
        D.export(srv, c, ctx.api, "/pictures/export?set_id=1")                    # the first export of a server also loads code
        with D.saves(srv) as w: ms, (inside, _) = ctx.once(lambda: D.export(srv, c, ctx.api, URL))
        with ctx.sql() as q, ctx.peak() as p: D.export(srv, c, ctx.api, URL)
        with D.long_saves(srv): busy, (again, _) = ctx.once(lambda: D.export(srv, c, ctx.api, URL))
        assert inside == again and len(inside) >= 200, len(inside)
        few, (some, _) = ctx.once(lambda: D.export(srv, c, ctx.api, "/pictures/export?caption_mode=description", chosen))
        shared, (theirs, _) = ctx.once(lambda: D.export(srv, link, ctx.api, "/pictures/export?set_id=1&caption_mode=tags"))
        count = ExportUtils.count_training_pictures(srv, set_id=1)
        return {"statements": q.n, "export_busy": busy, "save_longest": w.longest, "export": ms, "chosen": few, "share_link": shared, "memory": p.mib,
                "training_count": ctx.time(lambda: ExportUtils.count_training_pictures(srv, set_id=1), n=3), "_check": [D.digest(inside), D.digest(some), D.digest(theirs), count, len(inside)]}
