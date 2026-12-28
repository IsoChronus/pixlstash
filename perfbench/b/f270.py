"""A tag setting changes: how many smart scores are thrown away and computed again."""
from _a import DAY, ok
from _a_score import clear, look, score_all, scores, until, waiting
CLAIM = "changing the weight of a penalised tag, or the tagger's threshold offset, clears only the scores that the setting can affect (the PR gives no figures)"
WRITES = True
CASES = {
    "small": dict(pictures=2000, tags=10, faces=0, rescore=1, runs=6),
    "scored_again": dict(pictures=20_000, tags=10, faces=0, rescore=1, runs=6),  # not 100,000: before the change that is 60,000 scores for each setting, many minutes for each run
    "large": dict(pictures=100_000, tags=10, faces=0, embeddings=False, runs=10),  # the two requests and what they clear
    # The worst shape for the change: it reads the tags where it read the predictions. Many tags, few predictions, and each prediction is applied.
    "many_tags": dict(pictures=30_000, tags=100, faces=0, applied=1, embeddings=False, runs=8),
}
N, S, G = dict(role="claim", unit="", need=1.5, floor=100), dict(role="claim", unit="ms", need=1.2, floor=500), dict(role="guard", unit="ms", floor=50)
METRICS = {"weight_cleared": N, "offset_cleared": N, "weight_done": S, "offset_done": S, "weight_request": G, "offset_request": G,
           "weight_cleared_same": dict(role="guard", unit="", floor=100), "offset_cleared_same": dict(role="guard", unit="", floor=100)}


def seed(db, rng, case):
    """"watermark" and "noise": the tagger saw a little of them on 60 % of the pictures and did not apply them; on 5 % it did.

    On 1 % a person said yes without a tag row, on 1 % a person said no while the tag is still there.
    """
    n, tags, said = case["pictures"], [], []
    for t in ("watermark", "noise"):
        for p in range(1, n + 1):
            k = (p + (t == "noise")) % 100
            if k < 5: tags.append((p, t)); said.append((p, t, .9, "CONFIRMED", "UNKNOWN", None))
            elif case.get("applied"): continue
            elif k < 65: said.append((p, t, .06 + k / 200, "PENDING", "UNKNOWN", None))
            elif k == 70: said.append((p, t, .5, "PENDING", "POS", "human"))
            elif k == 71: tags.append((p, t)); said.append((p, t, .9, "CONFIRMED", "NEG", "human"))
    db.executemany("INSERT INTO tag(picture_id, tag) SELECT ?1, ?2 WHERE NOT EXISTS (SELECT 1 FROM tag WHERE picture_id=?1 AND tag=?2)", tags)
    db.executemany(f"INSERT INTO tag_prediction(picture_id, tag, confidence, status, label_state, label_source, model_version, predicted_at) VALUES(?, ?, ?, ?, ?, ?, 'tagger-v1', '{DAY}')", said)


def prepare(ctx):
    if ctx.case.get("rescore"): score_all(ctx)


def run(ctx):
    import json, time
    from pixlstash.tasks.smart_score_task import SmartScoreTask as T
    again, same, out, sums = ctx.case.get("rescore"), "_same" if ctx.case.get("applied") else "", {}, []
    done, real = [], T._persist_scores
    def persist(*a, **k): r = real(*a, **k); done.extend(r); return r
    T._persist_scores = staticmethod(persist)
    with ctx.server(keep=("SMART_SCORE",) if again else ()) as (srv, c):
        q, url = look(ctx), ctx.api + "/users/me/config"; assert waiting(q) == 0
        cfg = ok(c.get(url)); weights = dict(cfg["smart_score_penalised_tags"]); weights["watermark"] = weights.get("watermark", 1) + 2
        tagger = cfg.get("tagger_settings") or {}; tagger = json.loads(tagger) if isinstance(tagger, str) else tagger
        p = tagger.setdefault("plugins", {}).setdefault("pixlstash_tagger", {"enabled": True}).setdefault("params", {}); p["threshold_offset"] = float(p.get("threshold_offset") or 0) + .1
        for name, body in (("weight", {"smart_score_penalised_tags": weights}), ("offset", {"tagger_settings": tagger})):
            done.clear(); t0 = time.perf_counter(); ok(c.patch(url, json=body)); out[name + "_request"] = (time.perf_counter() - t0) * 1e3
            if again: out[name + "_done"] = until(lambda: waiting(q) == 0, t0); out[name + "_cleared"] = len(done)
            else: out[f"{name}_cleared{same}"] = waiting(q); clear_back(srv)
            assert out.get(name + "_cleared", out.get(f"{name}_cleared{same}")), "the setting cleared nothing"
        if again:  # the right answer: every score computed anew under the new settings
            kept = scores(q); sums = [round(sum(kept) / len(kept), 3)]
            if ctx.case["pictures"] <= 2000:
                until(lambda: waiting(q) == 0, clear(srv)); fresh = scores(q)
                sums.append(dict(wrong=sum(abs(a - b) > 1e-4 for a, b in zip(kept, fresh))))
    out["_check"] = dict(scores=sums)
    return out


def clear_back(srv):
    """Give the cleared pictures a score again without computing it."""
    from sqlalchemy import text
    def go(session): session.exec(text("UPDATE picture SET smart_score=.5 WHERE smart_score IS NULL")); session.commit()
    srv.vault.db.run_task(go)
