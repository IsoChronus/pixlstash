"""Undo and redo of a change to many pictures: read and saved in groups instead of one picture at a time."""
import time
from _areaD import events, rows
from _b import digest, extras, put, server
CLAIM = "undoing or redoing a change to 1,000 pictures answers sooner and holds up other saves for less time"
# *many*: so many pictures are changed at once. "5,000" rates only, and is there for the time and the memory of a larger
# undo (with embeddings, so that loading them would show). *alone*: so many changes of one picture each, in one step.
CASES = {
    "small": dict(pictures=2000, tags=10, hashes=True, many=1000, runs=6),
    "large": dict(pictures=100_000, tags=10, embeddings=False, hashes=True, many=1000, runs=10),
    "5,000": dict(pictures=6000, tags=10, hashes=True, many=5000, rate_only=True, runs=6),
}
WRITES = True


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


# Needs and floors of the first eight are those of the hypothesis. confirm_undo_ms was added before the first run of this
# bench: one step of 100 changes of one picture each is the shape in which groups cannot help.
METRICS = {
    "rate_undo_ms": C(4, 1000), "rate_redo_ms": C(4, 1000), "tag_undo_ms": C(4, 1000), "project_undo_ms": C(3, 1000),
    "save_wait_ms": C(3, 1000), "one_rate_ms": G(10), "one_tag_ms": G(10), "peak_mb": G(60, "MiB"), "confirm_undo_ms": G(50),
}
ALONE, ROUNDS = 100, 7


def chosen(case):
    """The pictures that are changed together: spread over the library, with and without a stack, project or set, none in the Scrapheap."""
    live = [i for i in range(1, case["pictures"] + 1) if i % 50]
    return sorted(live[k * 7919 % len(live)] for k in range(case["many"]))


def seed(db, rng, case):
    """Nobody rated a picture 4 or put one in project 6 yet, so the change reaches every chosen picture."""
    extras(db, rng, case["pictures"])
    db.execute("UPDATE picture SET score=3 WHERE score=4")
    db.execute("INSERT INTO project(id, name, created_at) VALUES(6, 'Trip', '2024-01-01 08:00:00.000000')")
    db.execute("UPDATE picture SET project_id=(SELECT project_id FROM pictureprojectmember m WHERE m.picture_id=picture.id)")
    put(db, "tag_prediction", ("picture_id", "tag", "confidence", "model_version", "status", "predicted_at", "label_state"),
        [(p, "beach", .5, "tagger-v1", "PENDING", "2024-01-01 08:00:00.000000", "UNKNOWN") for p in chosen(case)[:ALONE]])


def run(ctx):
    out, check, times, waits, peaks = {}, {}, {}, [], []
    ids = chosen(ctx.case); assert len(ids) == ctx.case["many"], len(ids)

    def stored():
        """Everything these steps can change, without surrogate ids and dates of today."""
        return {
            "pictures": digest(rows(ctx, "SELECT id, score, favourite, project_id, metadata_hash, deleted, stack_id, stack_position FROM picture ORDER BY id")),
            "derived": digest(rows(ctx, "SELECT id, anomaly_tag_uncertainty, tag_uncertainty, smart_score FROM picture ORDER BY id")),
            "tags": digest(rows(ctx, "SELECT picture_id, tag, source FROM tag ORDER BY 1, 2, 3")),
            "projects": digest(rows(ctx, "SELECT picture_id, project_id FROM pictureprojectmember ORDER BY 1, 2")),
            "predictions": digest(rows(ctx, "SELECT picture_id, tag, status, label_state, label_source, confidence FROM tag_prediction ORDER BY 1, 2")),
        }

    with server(ctx) as (srv, c):
        seen = events(srv)

        def send(method, path, **more):
            r = c.request(method, ctx.api + path, **more); assert r.status_code == 200, (path, r.status_code, r.text[:500]); return r.json()

        def rate(some): send("POST", "/pictures/apply-scores", json={"scores": {str(i): 4 for i in some}, "only_unscored": False})
        def tag(some): send("POST", "/pictures/tags/bulk_add", json={"picture_ids": some, "tag": "summer trip"})
        def move(some): send("PATCH", "/pictures/project", json={"picture_ids": some, "project_id": 6})

        def confirm():
            head = {"X-Operation-Batch-Id": "cli-0123456789abcdef0123456789abcdef"}
            for i in ids[:ALONE]: send("POST", f"/pictures/{i}/tag_predictions/beach/confirm", headers=head)

        def step(name, verb, count):
            """One press of Undo or Redo: its time, its answer, its messages and what is stored after it."""
            mark = len(seen)
            with ctx.peak() as p, ctx.writer_probe(srv) as w:
                ms, a = ctx.once(lambda: send("POST", "/operations/" + verb))
            # A move to a project takes the rest of each stack with it, so that one reaches some more pictures.
            assert (a["picture_count"] >= count if name == "project_undo" else a["picture_count"] == count) and not a["skipped"], (name, a["picture_count"], a["skipped"])
            waits.append(w.longest); peaks.append(p.mib); times[name] = [round(ms, 1), round(w.longest, 1), round(p.mib, 1)]
            check[name] = {"ids": digest(sorted(a["picture_ids"])), "count": a["picture_count"], "events": digest([(k, d) for _, k, d in seen[mark:]]), "stored": stored()}
            return ms

        def one(name, change):
            """The middle of several undos of one picture's change, each of its own picture. The first is not counted."""
            took = []
            for i in ids[-ROUNDS - 1:]:
                change([i]); ms, a = ctx.once(lambda: send("POST", "/operations/undo")); took.append(ms); assert a["picture_ids"] == [i], a
            times[name] = [round(x, 1) for x in took]; return sorted(took[1:])[ROUNDS // 2]

        check["before"] = stored()
        out["one_rate_ms"] = one("one_rate", rate)
        if not ctx.case.get("rate_only"): out["one_tag_ms"] = one("one_tag", tag)
        check["after one"] = stored()
        rate(ids); check["rated"] = stored()
        out["rate_undo_ms"] = step("rate_undo", "undo", len(ids))
        if not ctx.case.get("rate_only"):
            out["rate_redo_ms"] = step("rate_redo", "redo", len(ids))
            tag(ids); out["tag_undo_ms"] = step("tag_undo", "undo", len(ids))
            move(ids); out["project_undo_ms"] = step("project_undo", "undo", len(ids))
        out["save_wait_ms"], out["peak_mb"] = max(waits), max(peaks)
        if not ctx.case.get("rate_only"): confirm(); out["confirm_undo_ms"] = step("confirm_undo", "undo", ALONE)
        ctx.notes.update(times=times)
        # Values that the app works out again by itself are left out: the first change of a picture may refresh them.
        same = lambda a: {k for k in a if k != "derived" and a[k] == check["before"][k]}
        check["restored"] = {k: sorted(same(v["stored"] if "stored" in v else v)) for k, v in check.items() if k != "before" and k != "rated"}
        time.sleep(.1)
    return {**out, "_check": check}
