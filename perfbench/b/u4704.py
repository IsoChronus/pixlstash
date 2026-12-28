"""Background tagging, captions and scoring do not make open windows read the undo history again; the history read loads less."""
import _areaD as D
CLAIM = "400 tag or caption messages, 2.1 seconds apart, led to 1,200 history requests. Now they lead to 0. The history list and the undo state no longer load the saved before and after values"
WRITES = True
STEPS = 50
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, embeddings=False, runs=6, step=10, last=10, messages=40),
    "large": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=10, step=10, last=10, messages=400),
    # Worst shape: the newest step is a change of 50,000 pictures at once.
    "big_step": dict(pictures=100_000, tags=5, faces=0, embeddings=False, runs=10, step=10, last=50_000, messages=40),
}
METRICS = {
    "requests": dict(role="claim", unit="reads", need=10, floor=10),                                    # one window, while background work reports
    "refresh": dict(role="claim", unit="ms", need=1.2, floor=5), "refresh_heap": dict(role="claim", unit="MiB", need=1.2, floor=1),     # the three reads of one refresh, at the server
    "after_person": dict(role="guard", unit="reads", floor=1), "one_step": dict(role="guard", unit="ms", floor=20), "step_pictures": dict(role="guard", unit="ms", floor=20),
    "undo": dict(role="guard", unit="ms", floor=100), "redo": dict(role="guard", unit="ms", floor=100), "save_beside": dict(role="guard", unit="ms", floor=20),
}


def seed(db, rng, case):
    import json
    ids = [r[0] for r in db.execute("SELECT id FROM picture ORDER BY id")]
    for i in range(STEPS):
        n = case["last"] if i == STEPS - 1 else case["step"]; own = ids[i * n:i * n + n] if n * STEPS <= len(ids) else ids[:n]
        db.executemany("UPDATE picture SET score=3, metadata_hash=NULL WHERE id=?", [(p,) for p in own])
        db.execute("INSERT INTO operation(created_at, actor, op_type, target_type, target_ids, target_count, before_state, after_state, source, undoable, status, summary) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   (f"2026-01-01 08:{i:02}:00.000000", "1", "pictures.score", "picture", json.dumps(own), len(own), json.dumps({str(p): {"score": 1} for p in own}), json.dumps({str(p): {"score": 3} for p in own}), "ui", 1, "applied", f"Scored {len(own)} pictures"))


def prepare(ctx):
    import os, arms
    nm = os.path.join(ctx.code, "frontend/node_modules")
    if not os.path.lexists(nm): os.symlink(os.environ.get("PB_NODE_MODULES", os.path.join(arms.REPO, "frontend/node_modules")), nm)


def messages(ctx, srv, c, n):
    """What the arm's server sends to a window for n reports of background work (tags, captions, read text), and for one change by a person."""
    from types import SimpleNamespace as T
    from pixlstash.tasks.base_task import TaskStatus
    v, out = srv.vault, []
    with c.websocket_connect(ctx.api + "/ws/updates") as ws:
        def until(kind):
            while True:
                m = ws.receive_json()
                if m.get("type") == kind: return m
        until("connected")
        for i in range(n):
            ids = list(range(1 + i % 100, 9 + i % 100)); done = [(None, p, None, None) for p in ids]
            if i % 3 == 0: v._queue_changed_tags_notification(ids); v._flush_changed_tags_notification(); out.append(until("tags_changed"))
            elif i % 3 == 1: v._on_task_completed(T(type="DescriptionTask", status=TaskStatus.COMPLETED, result={"changed": done}, params={}), None); out.append(until("descriptions_changed"))
            else: v._on_task_completed(T(type="OcrTask", status=TaskStatus.COMPLETED, result={"changed": done}, params={}), None); out.append(until("pictures_changed"))
        r = c.patch(ctx.api + "/pictures/1", json={"score": 5}); assert r.status_code == 200, r.text
        return out, until("pictures_changed")


def run(ctx):
    import json, os
    case, api, lists = ctx.case, ctx.api, ("/operations?limit=50", "/operations?limit=50&status=applied", "/operations/undo-state")
    with ctx.server() as (srv, c):
        ctx.notes["settle_ms"] = D.settle(srv)
        def read(url):
            r = c.get(api + url); assert r.status_code == 200, r.text; return r
        refresh = lambda: [read(u) for u in lists]
        got = [r.text for r in refresh()]; newest = json.loads(got[0])[0]["id"]; ms = ctx.time(refresh, n=9)
        with ctx.pyheap() as h: refresh()
        one, pics = ctx.time(lambda: read(f"/operations/{newest}"), n=5), ctx.time(lambda: read(f"/operations/{newest}/pictures"), n=5)
        with ctx.writer_probe(srv) as w: [refresh() for _ in range(20)]
        undo, a = ctx.once(lambda: c.post(api + "/operations/undo", json={})); assert a.status_code == 200, a.text
        mid = D.digest(D.rows(ctx, "SELECT id, score FROM picture ORDER BY id")); redo, b = ctx.once(lambda: c.post(api + "/operations/redo", json={})); assert b.status_code == 200, b.text
        end = D.digest(D.rows(ctx, "SELECT id, score FROM picture ORDER BY id")); sent, person = messages(ctx, srv, c, case["messages"])
        full = read(f"/operations/{newest}").json(); [full.pop(k, None) for k in ("undone_at",)]
    # one.py moves the XDG folders, and a version manager's wrapper for node does not start then: use the node behind it.
    os.environ["PATH"] = os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if not p.rstrip("/").endswith("mise/shims"))
    f = os.path.join(ctx.tmp, "m.json"); json.dump(dict(messages=sent, person=person, answers=dict(zip(lists, got)), gap=2100), open(f, "w")); seen = ctx.node("u4704.mjs", f); ctx.notes["window"] = seen
    assert seen["first"] == 3 and seen["shown"] == STEPS, seen
    plain = [{k: v for k, v in m.items() if k != "history_unchanged"} for m in sent]          # the new field itself is the change
    return {"requests": seen["requests"], "refresh": ms, "refresh_heap": h.mib, "after_person": seen["after"], "one_step": one, "step_pictures": pics, "undo": undo, "redo": redo, "save_beside": w.longest,
            "_check": [D.digest(got), len(got[0]), D.digest(full), mid, end, plain[:3], len(plain), seen["others"], seen["after"] >= 3]}
