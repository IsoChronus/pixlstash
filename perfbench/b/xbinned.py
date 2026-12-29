"""Pictures in the Scrapheap get no caption, no face detection, no face refresh and no text embedding until a restore."""
from types import SimpleNamespace as NS
from _b import digest, extras, server
CLAIM = "with half of the unprocessed pictures in the Scrapheap, half of the model work is left"
# How many pictures wait for each kind of work, in blocks of ids that follow each other. Every second one is binned, except in "empty":
# the sizes of "large" with nothing in the Scrapheap. Both arms do the same model work there, so its claims must read "not shown".
CASES = {
    "small": dict(pictures=2000, tags=10, wait=dict(captions=400, faces=400, refresh=400, texts=400), runs=6),
    "large": dict(pictures=100_000, tags=10, wait=dict(captions=12_000, faces=12_000, refresh=4000, texts=12_000), runs=10),
}
CASES["empty"] = dict(CASES["large"], scrapheap=False)
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "captions": C(1.9, 100, "pictures"), "faces": C(1.9, 100, "pictures"), "refresh": C(1.9, 100, "pictures"), "texts": C(1.9, 100, "pictures"),
    # One pass of the four finders with nothing to do for either arm; then with the binned pictures still unprocessed, which only
    # the changed arm has. The steps of an idle pass at 100,000 pictures are about 3,000 thousand: 60 is 2 %.
    "idle_ms": G(5), "idle_steps": G(60, "ksteps"), "binned_ms": G(20), "binned_steps": G(1500, "ksteps"), "panel_ms": G(20),
    # The tags count alone, the only one of the five in panel_ms that is written in another way here. No picture waits for tags.
    "tags_ms": G(2), "tags_steps": G(10, "ksteps"),
}
PACK, BLOB, FEATURES = "buffalo_l", b"\x01" * 1536, b"\x02" * 2048
# What makes a picture work for a kind, and what the stand-in for its model writes.
UNDO = {
    "captions": "UPDATE picture SET description=NULL WHERE id=?", "faces": "DELETE FROM face WHERE picture_id=?",
    "refresh": "UPDATE face SET model_pack='an-older-pack' WHERE picture_id=?", "texts": "UPDATE picture SET text_embedding=NULL WHERE id=?",
}
DO = {
    "captions": ("UPDATE picture SET description='made by the stand-in' WHERE id=?", ()),
    "faces": ("INSERT INTO face(features, model_pack, frame_index, face_index, bbox, picture_id) VALUES(?, ?, 0, 0, '[1, 2, 3, 4]', ?)", (FEATURES, PACK)),
    "refresh": ("UPDATE face SET model_pack=? WHERE picture_id=?", (PACK,)), "texts": ("UPDATE picture SET text_embedding=? WHERE id=?", (BLOB,)),
}


def binned(case, i): return case.get("scrapheap", True) and i % 2 == 0


def blocks(case):
    at, out = 1, {}
    for kind, n in case["wait"].items(): out[kind] = range(at, at + n); at += n
    assert at <= case["pictures"] + 1, at
    return out


def seed(db, rng, case):
    extras(db, rng, case["pictures"], faces=False)
    # The generated library bins every 50th picture itself.
    if not case.get("scrapheap", True): db.execute("UPDATE picture SET deleted=0, deleted_at=NULL WHERE deleted=1")
    db.executemany("UPDATE picture SET deleted=1, deleted_at='2099-01-01 08:00:00.000000' WHERE id=?", [(i,) for ids in blocks(case).values() for i in ids if binned(case, i)])


def run(ctx):
    from pixlstash.services import scrapheap_service
    from pixlstash.tasks.missing_description_finder import MissingDescriptionFinder
    from pixlstash.tasks.missing_face_extraction_finder import MissingFaceExtractionFinder
    from pixlstash.tasks.missing_face_model_refresh_finder import MissingFaceModelRefreshFinder
    from pixlstash.tasks.missing_text_embedding_finder import MissingTextEmbeddingFinder
    engine = NS(tagger_settings={"active_description_plugin": "florence2", "active_tag_plugin": "wd14"}, insightface_model_pack=PACK,
                description_batch_size=lambda: 100, description_workflow=None, text_embedding_workflow=None)
    out, tasks = {}, {}
    with server(ctx) as (srv, _):
        v = srv.vault; db = v.db
        find = {"captions": MissingDescriptionFinder, "faces": MissingFaceExtractionFinder, "refresh": MissingFaceModelRefreshFinder, "texts": MissingTextEmbeddingFinder}
        find = {k: c(db, lambda: engine) for k, c in find.items()}

        def write(sql, rows): db.run_task(lambda s: (s.connection().exec_driver_sql(sql, rows), s.commit())[1])

        def idle(): assert [k for k, f in find.items() if f.find_task() is not None] == []

        def work(kind):
            """Hand out and answer the work of one kind until nothing is left: the pictures handed out."""
            f, (sql, first), seen, n = find[kind], DO[kind], [], 0
            while (t := f.find_task()) is not None:
                ids = t.params["picture_ids"]; seen += ids; n += 1
                write(sql, [(*first, i) for i in ids]); f.on_task_complete(t, None)
            assert len(seen) == len(set(seen)), kind
            tasks.setdefault(kind, []).append(n); return seen

        def panel():
            def counts(s):
                return [v._count_missing_descriptions(s, set()), v._count_missing_tags(s, set()), v._count_missing_feature_extractions(s, set()),
                        v._count_pictures_where(s, set(), MissingFaceModelRefreshFinder.stale_pack_filter(PACK)), v._count_missing_text_embeddings(s, set())]
            return db.run_immediate_read_task(counts)

        def tags(): return db.run_immediate_read_task(v._count_missing_tags, set())

        def table(): return digest(db.run_immediate_read_task(lambda s: [list(r) for r in s.connection().exec_driver_sql(
            "SELECT p.id, p.deleted, p.description, length(p.text_embedding), f.model_pack, length(f.features) FROM picture p LEFT JOIN face f ON f.picture_id=p.id ORDER BY p.id, f.id")]))

        assert panel() == [0] * 5, panel()
        out["idle_ms"] = ctx.time(idle, n=9, warm=2)
        with ctx.sql() as q: idle()
        out["idle_steps"] = q.steps; ctx.notes["idle_statements"] = q.n
        waiting = blocks(ctx.case)
        for kind, ids in waiting.items(): write(UNDO[kind], [(i,) for i in ids])
        handed = {}
        for kind in find:
            handed[kind] = work(kind); out[kind] = len(handed[kind])
            live = {i for i in waiting[kind] if not binned(ctx.case, i)}
            assert set(handed[kind]) in (live, set(waiting[kind])), (kind, len(handed[kind]))
        # The count must agree with what was handed out: nothing is left for either arm.
        assert panel() == [0] * 5, panel()
        out["binned_ms"] = ctx.time(idle, n=9, warm=2)
        with ctx.sql() as q: idle()
        out["binned_steps"] = q.steps
        out["panel_ms"] = ctx.time(panel, n=9, warm=2); out["tags_ms"] = ctx.time(tags, n=9, warm=2)
        with ctx.sql() as q: tags()
        out["tags_steps"] = q.steps
        # After a restore every picture has everything, in both arms.
        back = scrapheap_service.restore_pictures(v, None)
        for kind in find: ctx.notes.setdefault("after_restore", {})[kind] = len(work(kind))
        ctx.notes["tasks"] = tasks
        return {**out, "_check": {"restored": digest(sorted(back)), "library": table(), "panel": panel()}}
