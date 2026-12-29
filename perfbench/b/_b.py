"""Shared by the benches of area B: extra rows for the generated library, and small request helpers."""
import contextlib, hashlib, json


def put(db, table, cols, rows):
    db.executemany(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", rows)


def cohesion(db):
    """A stored row for every stack that has none (orientation is set in extras for the same reason).

    Without them a background task starts beside the first reads, and fills some rows of one arm only. Call it last: a
    trigger drops the row of a stack that changes.
    """
    live = {}
    for s, p in db.execute("SELECT s.id, p.id FROM picturestack s LEFT JOIN picture p ON p.stack_id=s.id AND NOT p.deleted WHERE s.id NOT IN (SELECT stack_id FROM stackcohesion) ORDER BY s.id, p.stack_position").fetchall(): live.setdefault(s, []).extend([p] if p else [])
    put(db, "stackcohesion", ("stack_id", "content_fingerprint", "member_count", "computed_at", "member_ids", "unhashed_picture_ids", "edges", "nearest_edges"), [(i, "x", len(m), "2024-01-01 08:00:00.000000", json.dumps(m), "[]", "[]", "[]") for i, m in live.items()])


def extras(db, rng, n, stack_every=40, people=20, person_one=0, deleted=50, models=8, wf0="id % 3 = 0", faces=True):
    """What fixture.py leaves out.

    One stack of four starts at every *stack_every*-th picture, one picture in *deleted* is in the Scrapheap, one in a
    hundred is a favourite, two in a hundred have no smart score yet. *people* persons own the faces of one picture in
    four, person 1 also those of the first *person_one* pictures, and one picture in four has a face of nobody.
    Workflow wf0 made the pictures of *wf0*, 39 others the rest. Formats and models repeat as in a real library.
    """
    day = "2024-01-01 08:00:00.000000"
    tops = list(range(5, n - 4, stack_every))
    put(db, "picturestack", ("id", "created_at", "updated_at"), [(i + 1, day, day) for i in range(len(tops))])
    db.executemany("UPDATE picture SET stack_id=?, stack_position=? WHERE id=?", [(i + 1, k, t + k) for i, t in enumerate(tops) for k in range(4)])
    # The product's smart score runs from 1 to 5; fixture.py writes 0 to 1.
    db.execute("""UPDATE picture SET smart_score=CASE WHEN id % 50 = 9 THEN NULL ELSE 1 + 4 * smart_score END,
        deleted=(id % :d = 0), deleted_at=CASE WHEN id % :d = 0 THEN :day END, favourite=(id % 100 = 7),
        format=CASE WHEN id % 5 = 0 THEN 'PNG' ELSE 'JPEG' END, orientation=1, import_source_folder=CASE WHEN id % 200 = 3 THEN '/home/me/in/a' END""", {"d": deleted, "day": day})
    db.execute(f"UPDATE picture SET workflow_topology_hash=CASE WHEN {wf0} THEN 'wf0' ELSE 'wf' || (1 + id % 39) END WHERE workflow_topology_hash IS NOT NULL")
    db.execute("UPDATE picture SET workflow_structural_hash=workflow_topology_hash || 's' || (id % 7) WHERE workflow_topology_hash IS NOT NULL")
    db.execute("UPDATE picture SET comfyui_models='[\"model-' || (id % ?) || '.safetensors\"]' WHERE comfyui_models IS NOT NULL", (models,))
    cohesion(db)
    if not people: return
    put(db, "character", ("id", "name"), [(i, f"Person {i}") for i in range(1, people + 1)])
    if faces:
        who = lambda p: 1 if p <= person_one else 1 + (p // 4) % people if p % 4 == 1 else None
        put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
            [(p, 0, 0, who(p), f"[{100 + p % 200}, 120, {400 + p % 200}, 520]", rng.bytes(2048), "buffalo_l") for p in range(1, n + 1) if p <= person_one or p % 4 in (1, 2)])


@contextlib.contextmanager
def server(ctx, keep=()):
    """ctx.server() without the background tasks its finders start before they are taken off.

    Which of them starts in that short time is chance, and a scoring task beside the first reads changes one run and not the
    other. notes["dropped"] lists them, notes["tasks"] every background task that ran later.
    """
    from pixlstash.task_runner import TaskRunner
    ran, dropped, real, up = ctx.notes.setdefault("tasks", []), ctx.notes.setdefault("dropped", []), TaskRunner.submit, []
    def submit(self, task):
        if not up and not keep: dropped.append(type(task).__name__); return task.id
        ran.append(type(task).__name__); return real(self, task)
    TaskRunner.submit = submit
    try:
        with ctx.server(keep) as pair: up.append(1); yield pair
    finally: TaskRunner.submit = real


def stand_in(srv, db, text_from, clip_from):
    """Fixed query embeddings in place of the two downloaded text models.

    Each is the direction of a sum of stored embeddings, so those pictures are its matches: 4 random ones score about
    0.5 (text floor 0.45), 12 about 0.29 (CLIP floor 0.25), and all others about 0.
    """
    import numpy as np
    def total(col, ids):
        v = sum(np.frombuffer(db.execute(f"SELECT {col} FROM picture WHERE id=?", (i,)).fetchone()[0], dtype=np.float32) for i in ids); return (v / np.linalg.norm(v)).astype(np.float32)
    t, c = total("text_embedding", text_from), total("image_embedding", clip_from)
    srv.vault.generate_text_embedding = lambda q: t; srv.vault.generate_clip_text_embedding = lambda q: c


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()[:12]


class Reads:
    """Time GET requests and keep the hash of every answer."""

    def __init__(self, ctx, client):
        self.ctx, self.c, self.out, self.check, self.size, self.part = ctx, client, {}, {}, {}, {}

    def get(self, path, client=None, body=None):
        c = client or self.c; r = c.get(self.ctx.api + path) if body is None else c.post(self.ctx.api + path, **body); assert r.status_code == 200, (path, r.status_code, r.text[:500]); return r.json()

    def add(self, name, path, client=None, n=5, keep=None, body=None):
        v = self.get(path, client, body); self.check[name] = digest(keep(v) if keep else v)
        self.size[name] = len(v) if isinstance(v, list) else len(v.get("pictures", v)) if isinstance(v, dict) else 1
        rows = v if isinstance(v, list) else v.get("pictures") if isinstance(v, dict) else None
        if rows and isinstance(rows, list) and isinstance(rows[0], dict):  # which part differs, when an answer differs
            self.part[name] = {"order": digest([x.get("id") for x in rows]), **{k: digest(sorted((str(x.get("id")), str(x.get(k))) for x in rows)) for k in rows[0]}}
        self.out[name] = self.ctx.time(lambda: self.get(path, client, body), n=n); return v

    def steps(self, name, path, client=None):
        """Thousands of SQLite steps of one request: a count, so noise does not reach it."""
        with self.ctx.sql() as q: self.get(path, client)
        self.out[name + "_ksteps"] = q.steps; return q

    def done(self):
        self.ctx.notes.update(sizes=self.size, parts=self.part)
        return {**self.out, "_check": self.check}


def page(q="", offset=0, limit=200, sort="SMART_SCORE", desc="true"):
    """One page of the grid as the app asks for it (useGridFetch.js)."""
    return f"/pictures/stream?fields=grid&grid_lite=true&stack_leaders_only=true&sort={sort}&descending={desc}{q}&offset={offset}&batch_limit={limit}"


def repair(arm, edits):
    """Put a small repair into the source tree of *arm*, before a run loads the product. Each run is its own process."""
    import os, sys
    if sys.argv[1] not in ("--open", "--run") or os.path.basename(sys.argv[2]) != arm: return
    for path, old, new in edits:
        f = os.path.join(sys.argv[2], path); s = open(f).read()
        if new in s: continue
        assert s.count(old) == 1, (path, s.count(old), old)
        open(f, "w").write(s.replace(old, new))


@contextlib.contextmanager
def where_time_goes(into):
    """Fill *into* with the slowest SQL texts [text, times, ms] and the places in the product where the threads were, sampled every 5 ms."""
    import sys, threading, time
    from collections import Counter
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    sql, lines, stop, t0 = {}, Counter(), threading.Event(), time.perf_counter()
    def before(conn, cur, stmt, params, ctx, many): ctx._pb_t = time.perf_counter()
    def after(conn, cur, stmt, params, ctx, many): x = sql.setdefault(" ".join(stmt.split())[:220], [0, 0.0]); x[0] += 1; x[1] += (time.perf_counter() - ctx._pb_t) * 1e3
    def look():
        while not stop.wait(.005):
            for f in sys._current_frames().values():
                top = f.f_code.co_filename
                if top.endswith(("threading.py", "selectors.py", "queue.py", "_b.py")) or "anyio" in top: continue
                g = f
                while g and "/pixlstash/" not in g.f_code.co_filename: g = g.f_back
                if g: lines[f"{g.f_code.co_filename.split('/pixlstash/')[-1]}:{g.f_lineno} {g.f_code.co_name} <- {top.split('/')[-1]} {f.f_code.co_name}"] += 1
    t = threading.Thread(target=look, daemon=True); event.listen(Engine, "before_cursor_execute", before); event.listen(Engine, "after_cursor_execute", after); t.start()
    try: yield
    finally:
        stop.set(); t.join(); event.remove(Engine, "before_cursor_execute", before); event.remove(Engine, "after_cursor_execute", after)
        into.update(ms=round((time.perf_counter() - t0) * 1e3), sql_ms=round(sum(x[1] for x in sql.values())), sql=[[k, x[0], round(x[1])] for k, x in sorted(sql.items(), key=lambda i: -i[1][1])[:8]], places=lines.most_common(12), samples=sum(lines.values()))
