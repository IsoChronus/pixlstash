"""Eight checks of the background planner: once per turn, several times a second while any background work goes on. The Tasks tab counts with the same conditions."""
from _c import DAY, cold, digest, put, read, settled, tasks_tab

CLAIM = "Eight background checks look only at the pictures that may need work, instead of reading every picture, even when there is no work. The same rows match. (No figures.)"
C, G = dict(role="claim", unit="ms", need=1.2, floor=2), dict(role="guard", unit="ms", floor=10)
CHECKS = ("source_fetch", "text_fetch", "text_count", "ocr_count", "pixel_fetch", "layout_fetch", "params_pending", "stacks_live")
METRICS = {**{k: C for k in CHECKS}, "all_eight": {**C, "floor": 5}, "all_eight_cold": {**C, "floor": 50}, "tasks_tab": {**G, "floor": 20}, "mixed_stacks": G}
CASES = {
    "small": dict(pictures=2000, shape="done", runs=6),
    # Nothing to do. The text scores are spread evenly, so the text reading count still matches 99 % of the pictures.
    "large": dict(pictures=100000, shape="done", runs=10),
    # Everything waits, and the values of source, due date and stack are in random order: the index walk jumps through the table.
    "waiting": dict(pictures=100000, shape="all", runs=8),
    # The only waiting picture is the last one.
    "last": dict(pictures=100000, shape="last", runs=6),
    # A large import that was put in the Scrapheap before it was worked on: 80,000 of 100,000 rows match the index and are then left out.
    "binned": dict(pictures=100000, shape="binned", runs=8),
}


def seed(db, rng, c):
    settled(db)
    n, s = c["pictures"], c["shape"]
    if s == "done":
        # A normal library: one picture in ten is in a stack of four.
        put(db, "picturestack", ("id", "created_at", "updated_at"), [(i, DAY, DAY) for i in range(1, n // 40 + 1)])
        db.execute("UPDATE picture SET stack_id=1 + (id - 1) / 40, stack_position=(id - 1) % 40 WHERE (id - 1) % 40 < 4")
        return
    pend = "text_score=NULL, pixel_sha=NULL, size_bin_index=NULL"
    if s == "last":
        db.execute(f"UPDATE picture SET {pend}, source_picture_id=7, layout_check_due_at=1700000000 WHERE id=?", (n,)); return
    if s == "binned":
        db.execute(f"UPDATE picture SET {pend}, deleted=1, deleted_at=?, layout_check_due_at=1700000000 + id WHERE id % 5 < 4", (DAY,))
        return
    put(db, "picturestack", ("id", "created_at", "updated_at"), [(i, DAY, DAY) for i in range(1, n // 4 + 1)])
    src, due, st = rng.permutation(n) + 1, rng.permutation(n), rng.permutation(n)
    db.executemany(f"UPDATE picture SET {pend}, source_picture_id=?, layout_check_due_at=?, stack_id=?, stack_position=? WHERE id=?",
                   [(int(src[k]), 1700000000.0 + int(due[k]), 1 + int(st[k]) // 4, int(st[k]) % 4, k + 1) for k in range(n)])


def run(ctx):
    import time
    from pixlstash.services import mixed_stack_service as mixed
    from pixlstash.tasks.layout_move_task import LayoutMoveTask
    from pixlstash.tasks.missing_source_face_likeness_finder import MissingSourceFaceLikenessCharacterFinder as Source
    from pixlstash.tasks.ocr_task import OcrTask
    from pixlstash.tasks.pixel_sha_task import PixelShaTask
    from pixlstash.tasks.text_score_task import TextScoreTask
    from pixlstash.utils.likeness.likeness_parameter_utils import LikenessParameterUtils
    from pixlstash.vault import Vault
    out = {}
    with ctx.server() as (srv, _):
        source = Source(srv.vault.db)
        jobs = dict(zip(CHECKS, (
            lambda: read(srv, source._fetch_candidates, 2 * source._batch_size()),
            lambda: read(srv, TextScoreTask.find_pictures_missing_text_score, 128, set()),
            lambda: read(srv, TextScoreTask.count_missing_text_score, set()),
            lambda: read(srv, OcrTask.count_progress, set()),
            lambda: read(srv, PixelShaTask.find_pictures_missing_pixel_sha, 128, set()),
            lambda: read(srv, LayoutMoveTask.find_due_pictures, 400, time.time(), set()),
            lambda: read(srv, LikenessParameterUtils.has_pending_work, set()),
            lambda: read(srv, mixed.live_stack_ids_in_session))))
        for k, f in jobs.items(): out[k] = ctx.time(f, n=5)
        everything = lambda: [f() for f in jobs.values()]
        out["all_eight"] = ctx.time(everything, n=5)
        out["all_eight_cold"] = cold(ctx, srv, everything)
        out["tasks_tab"] = ctx.time(lambda: tasks_tab(srv), n=3)
        if ctx.case["shape"] in ("done", "last"): out["mixed_stacks"] = ctx.time(lambda: read(srv, mixed.list_mixed_stacks_in_session, .8), n=3)
        got = {}
        for k, f in jobs.items():
            r = f()
            # Which waiting pictures come first is open where the query has no order: compare how many, and the due ones by id.
            got[k] = digest([p.id for p in r]) if k == "layout_fetch" else digest(sorted(r)) if k == "stacks_live" else len(r) if isinstance(r, list) else list(r) if isinstance(r, tuple) else r
        held = set(range(1, ctx.case["pictures"] + 1, 2))
        got["held"] = [list(read(srv, OcrTask.count_progress, held)), read(srv, TextScoreTask.count_missing_text_score, held), read(srv, LikenessParameterUtils.count_pending_parameters, held),
                       [read(srv, Vault._count_pictures_where, held, w) for w in (Source.candidate_filter(), PixelShaTask.missing_pixel_sha_filter(), LayoutMoveTask.due_filter(1.8e9))]]
        out["_check"] = [got, tasks_tab(srv, ("LikenessTask", "StackCohesionTask"))]
    return out
