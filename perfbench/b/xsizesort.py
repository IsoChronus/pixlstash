"""Grid pages by image size and by text content come from an index, so the library is not sorted again for each page."""
import os, time
from types import SimpleNamespace as NS
from _areaD import settle
from _b import digest, extras, page, server
CLAIM = "All Pictures sorted by image size or by text content reads its pages from an index and no longer sorts the library for each one"
CASES = {
    "small": dict(pictures=2000, tags=10, faces=0, hashes=True, runs=6),
    "large": dict(pictures=100_000, tags=10, faces=0, hashes=True, runs=10),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "size_first_ms": C(3, 50), "text_first_ms": C(3, 50),
    # The load also builds the answer for every row, which the change does not touch.
    "size_load_ms": C(1.3, 1000), "text_load_ms": C(1.3, 1000),
    # A filter and a set leave few pictures to sort, so they take no new index. Another order has its own.
    "filter_ms": G(30), "set_ms": G(30), "date_ms": G(30),
    # What the two indexes cost.
    "import_ms": G(20), "score_ms": G(20), "file_mib": G(5, "MiB"), "migrate_ms": G(2000),
}
SIZE, TEXT = "IMAGE_SIZE", "TEXT_CONTENT"
INDEXES = ("ix_picture_grid_leaders_image_size", "ix_picture_grid_leaders_text_score")
BEFORE = "0176_add_character_reference_centre"


def seed(db, rng, case):
    """Stacks and the Scrapheap from extras(), then sizes and text scores with many ties and some empty values.

    Half of the pictures have one of ten common sizes, the others a size of their own; two in a hundred have no width or no height.
    A third of the text scores is 0, two in a hundred are missing and one in a hundred is -1, the mark of a failed reading.
    """
    n = case["pictures"]; extras(db, rng, n, people=0)
    common = [(512, 512), (768, 512), (512, 768), (1024, 1024), (832, 1216), (1216, 832), (896, 1152), (1920, 1080), (3024, 4032), (4000, 6000)]
    kind, own, r, t = rng.integers(0, 20, n), rng.integers(200, 6000, (n, 2)), rng.random(n), rng.random((n, 2))
    rows = []
    for k in range(n):
        w, h = common[kind[k]] if kind[k] < 10 else map(int, own[k])
        if r[k] < .01: w = None
        elif r[k] < .02: h = None
        text = None if t[k, 0] < .02 else -1.0 if t[k, 0] < .03 else 0.0 if t[k, 0] < .36 else round(float(t[k, 1]), 6)
        rows.append((w, h, text, k + 1))
    db.executemany("UPDATE picture SET width=?, height=?, text_score=? WHERE id=?", rows)


def new_pictures(n, first):
    """*n* pictures as an import hands them over: no scores yet, files that no library scan has seen."""
    from datetime import datetime, timezone
    from pixlstash.db_models import Picture
    return [Picture(file_path=f"new_{first + k:07}.png", format="PNG", width=640 + 8 * (k % 90), height=1536 - 8 * (k % 70), orientation=1, size_bytes=900_000 + k,
                    created_at=datetime(2024, 6, 1, 8, k // 60, k % 60, tzinfo=timezone.utc), pixel_sha=f"{first + k:064x}", original_file_name=f"new_{first + k:07}.png",
                    comfyui_models="[]", comfyui_loras="[]", is_video=False, thumbnail_width=341, thumbnail_height=512) for k in range(n)]


def spans(total):
    """The pages of one grid load: the first 200, the last 200, then the rest in pages of 5,000 (useGridFetch.js)."""
    tail = total - 200; assert tail - 200 > 1000, total
    return [(0, 200), (tail, 200)] + [(o, min(5000, tail - o)) for o in range(200, tail, 5000)]


def save(db, first):
    """200 new pictures, saved by the import's own function in its batches of 32."""
    from pixlstash.services.library_settings_service import caption_read_plan
    from pixlstash.tasks.picture_import_task import PictureImportTask
    nothing = lambda _ids: None
    task = NS(_db=db, _sidecar_tags_by_key={}, _caption_plan=caption_read_plan(db), _apply_project=nothing, _apply_set=nothing, _apply_character=nothing)
    pics = new_pictures(200, first)
    return [i for k in range(0, 200, 32) for i in PictureImportTask._insert_batch(task, [(p, "") for p in pics[k:k + 32]])]


def score(db, n, shift):
    """200 pictures spread over the library get another text score, saved as the background task saves them."""
    from pixlstash.tasks.text_score_task import TextScoreTask
    new = [(1 + (i * (n // 200) + shift) % n, round(((i * 37 + shift) % 200) / 200, 6)) for i in range(200)]
    return db.run_task(TextScoreTask._persist_text_scores, new)


def migrate(path):
    """Milliseconds the app's own start needs for the step after 0176. Without the change this only finds that nothing is to be done."""
    from pixlstash.database import _run_migrations, create_configured_engine
    engine = create_configured_engine(path)
    try:
        with engine.connect() as c:
            for name in INDEXES: c.exec_driver_sql(f"DROP INDEX IF EXISTS {name}")
            c.exec_driver_sql("UPDATE alembic_version SET version_num=?", (BEFORE,)); c.commit()
            c.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)"); c.commit(); os.sync()
            t = time.perf_counter(); _run_migrations(c, path, True); ms = (time.perf_counter() - t) * 1e3
            left = [r[0] for r in c.exec_driver_sql("SELECT name FROM sqlite_master WHERE name IN (?, ?) ORDER BY name", INDEXES)]
        return ms, left
    finally: engine.dispose()


def run(ctx):
    from pixlstash.db_models.picture import Picture, SortMechanism
    out, check, n = {}, {}, ctx.case["pictures"]
    with server(ctx) as (srv, client):
        db = srv.vault.db; settle(srv)

        def get(path):
            r = client.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()

        def ids(q="", offset=0, limit=200, sort=SIZE):
            got = [p["id"] for p in get(page(q, offset, limit, sort))["pictures"]]; assert got, (q, offset, sort); return got

        def raw(sql): return db.run_immediate_read_task(lambda s: [tuple(r) for r in s.connection().exec_driver_sql(sql)])

        def load(sort):
            """One whole grid load, count included: the ids of each page as the app gets them."""
            total = get(f"/pictures/count?stack_leaders_only=true&sort={sort}&descending=true")["count"]
            pages = [ids("", o, limit, sort) for o, limit in spans(total)]
            assert sum(map(len, pages)) == total == len({i for p in pages for i in p}), (sort, total); return pages

        def upward(sort, total):
            """The same pages in the other direction, by the query of the route, without the time to build each row's answer."""
            mech = SortMechanism.from_string(sort, descending=False)
            return [db.run_immediate_read_task(lambda s, o=o, limit=limit: [p.id for p in Picture.find(s, sort_mech=mech, offset=o, limit=limit, select_fields=["id"], stack_leaders_only=True)]) for o, limit in spans(total)]

        out["file_mib"] = raw("SELECT (page_count - freelist_count) * page_size / 1048576.0 FROM pragma_page_count, pragma_freelist_count, pragma_page_size")[0][0]
        ctx.notes["sqlite"] = raw("SELECT sqlite_version()")[0][0]
        for name, sort in (("size", SIZE), ("text", TEXT)):
            check[name + "_first"] = digest(ids(sort=sort))
            out[name + "_first_ms"] = ctx.time(lambda: ids(sort=sort), n=9, warm=2)
            out[name + "_load_ms"], pages = ctx.once(lambda: load(sort))
            total = sum(map(len, pages)); check[name] = [total, digest(pages)]; check[name + "_up"] = digest(upward(sort, total))
        for name, q, sort in (("filter", "&min_score=3", SIZE), ("set", "&set_id=1", SIZE), ("date", "", "DATE")):
            check[name] = digest(ids(q, sort=sort)); out[name + "_ms"] = ctx.time(lambda: ids(q, sort=sort), n=9, warm=2)

        # The first save of each kind also loads code, and is not measured.
        save(db, 0); os.sync(); out["import_ms"], made = ctx.once(lambda: save(db, 1000)); assert len(set(made)) == 200
        score(db, n, 0); os.sync(); out["score_ms"], changed = ctx.once(lambda: score(db, n, 3)); assert len(changed) == 200
        check["after"] = digest([ids(), ids(sort=TEXT), raw("SELECT id, width, height, text_score, deleted, stack_id, stack_position FROM picture ORDER BY id")])
    out["migrate_ms"], ctx.notes["indexes"] = migrate(ctx.vault_file())
    return {**out, "_check": check}
