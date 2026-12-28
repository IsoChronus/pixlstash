"""Checks for pictures without faces, quality scores and tag predictions: once per planner turn, several times a second while work goes on."""
from _c import cold, digest, read, settled, tasks_tab

CLAIM = "Checks for missing faces, quality scores and predictions read full rows only for pictures that need work. On 40,000 pictures with nothing to do: face fetch 79.1 to 9.2 ms, quality fetch 83.2 to 10.9, quality count 83.6 to 9.9, prediction fetch 105.1 to 13.0, prediction count 25.5 to 12.6. With everything waiting 2 to 10 ms more."
B, C, G = dict(role="claim", unit="ms", need=4, floor=5), dict(role="claim", unit="ms", need=1.2, floor=2), dict(role="guard", unit="ms", floor=10)
METRICS = {"face_fetch": B, "quality_fetch": B, "quality_count": B, "prediction_fetch": B, "prediction_count": C, "all_five_cold": {**B, "need": 2, "floor": 50}, "face_count": {**G, "floor": 5}, "tasks_tab": {**G, "floor": 20}}
T = dict(tags=5, preds=5)
CASES = {
    "small": dict(pictures=2000, runs=6, **T),
    "large": dict(pictures=100000, runs=10, **T),
    # A first import: every picture still waits, so nothing can be skipped.
    "waiting": dict(pictures=100000, todo="1", runs=8, **T),
    # The only waiting picture is the last one.
    "last": dict(pictures=100000, todo="id = 100000", runs=6, **T),
    # A large import that was put in the Scrapheap before it was worked on: 60,000 of 100,000.
    "binned": dict(pictures=100000, todo="id % 5 < 3", binned=1, runs=6, **T),
}


def seed(db, rng, c):
    settled(db)
    if c.get("todo"):
        db.execute(f"CREATE TEMP TABLE w AS SELECT id FROM picture WHERE {c['todo']}")
        for t in ("face", "quality", "tag_prediction"): db.execute(f"DELETE FROM {t} WHERE picture_id IN (SELECT id FROM w)")
        if c.get("binned"): db.execute("UPDATE picture SET deleted=1, deleted_at='2024-01-01 08:00:00.000000' WHERE id IN (SELECT id FROM w)")


def run(ctx):
    from pixlstash.tasks.missing_face_extraction_finder import FACE_EXTRACTION_BATCH_LIMIT, MissingFaceExtractionFinder as Face
    from pixlstash.tasks.missing_quality_finder import MissingQualityFinder
    from pixlstash.tasks.missing_tag_prediction_finder import MissingTagPredictionFinder as Pred
    from pixlstash.tasks.quality_task import QualityTask
    from pixlstash.vault import Vault
    out, ids = {}, {}
    with ctx.server() as (srv, _):
        nl = FACE_EXTRACTION_BATCH_LIMIT * 7; ql = MissingQualityFinder._FETCH_LIMIT * 8
        jobs = {"face_fetch": lambda: read(srv, Face.fetch_missing_features, nl, set()),
                "quality_fetch": lambda: read(srv, QualityTask._find_pictures_missing_quality, ql, set()),
                "quality_count": lambda: read(srv, QualityTask.count_missing_quality, set()),
                "prediction_fetch": lambda: read(srv, Pred._fetch_missing_predictions, 256, set()),
                "prediction_count": lambda: read(srv, Vault._count_missing_tag_predictions, set()),
                "face_count": lambda: read(srv, Vault._count_missing_feature_extractions, set())}
        for k, f in jobs.items(): out[k] = ctx.time(f, n=5)
        first = list(jobs.values())[:5]
        out["all_five_cold"] = cold(ctx, srv, lambda: [f() for f in first])
        out["tasks_tab"] = ctx.time(lambda: tasks_tab(srv), n=3)
        for k, f in jobs.items():
            r = f(); ids[k] = r if isinstance(r, int) else [len(r), digest([p.id for p in r])]
        # Held-back pictures stay out: every second one is on the list.
        held = set(range(1, ctx.case["pictures"] + 1, 2))
        ids["held"] = [[len(r), digest([p.id for p in r])] if not isinstance(r, int) else r for r in (
            read(srv, Face.fetch_missing_features, nl, held), read(srv, QualityTask._find_pictures_missing_quality, ql, held), read(srv, QualityTask.count_missing_quality, held),
            read(srv, Pred._fetch_missing_predictions, 256, held), read(srv, Vault._count_missing_tag_predictions, held))]
        out["_check"] = [ids, tasks_tab(srv)]
    return out
