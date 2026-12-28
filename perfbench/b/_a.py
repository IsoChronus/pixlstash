"""Shared pieces of the area A benches (tags, statistics, scores, model counts)."""
import hashlib, json

DAY = "2024-06-01 08:00:00.000000"


def h(v): return hashlib.sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()[:12]


def without(v, *drop):
    """The value without the named keys, at every depth: only for what differs by design (times, ids of a task)."""
    if isinstance(v, dict): return {k: without(x, *drop) for k, x in v.items() if k not in drop}
    return [without(x, *drop) for x in v] if isinstance(v, list) else v


def person(db, id, pictures):
    """A person with one face on each of *pictures*."""
    db.execute("INSERT OR IGNORE INTO character(id, name) VALUES(?,?)", (id, f"Person {id}"))
    db.executemany("INSERT INTO face(picture_id, frame_index, face_index, bbox, character_id) VALUES(?,0,?,'[10, 10, 90, 90]',?)", ((p, 10 + id, id) for p in pictures))


def stack(db, start, count, size=3):
    """*count* stacks of *size* neighbouring pictures from picture *start* on."""
    for k in range(count):
        s = db.execute("INSERT INTO picturestack(created_at, updated_at) VALUES(?,?)", (DAY, DAY)).lastrowid
        db.executemany("UPDATE picture SET stack_id=?, stack_position=? WHERE id=?", ((s, q, start + k * size + q) for q in range(size)))


def ok(r):
    assert r.status_code == 200, (r.status_code, r.text[:600]); return r.json()


class Burst:
    """Requests sent from threads, each at its own moment; .ms[k] is how long request k took, .done when it ended."""

    def __init__(self, s, cookies, paths, gap=0.0):
        import threading, time
        self.ms, self.done, self.body, self.t0 = {}, {}, {}, time.perf_counter()

        def one(k, path):
            import httpx
            with httpx.Client(base_url=s.url, timeout=600, cookies=cookies) as c:
                time.sleep(max(0, self.t0 + k * gap - time.perf_counter()))
                t = time.perf_counter(); r = c.get(path); assert r.status_code == 200, r.text[:300]
                self.ms[k] = (time.perf_counter() - t) * 1e3; self.done[k] = time.perf_counter(); self.body[k] = r.json()
        self.n, self.threads = len(paths), [threading.Thread(target=one, args=x, daemon=True) for x in enumerate(paths)]
        for t in self.threads: t.start()

    def end(self):
        for t in self.threads: t.join()
        assert len(self.ms) == self.n, f"{self.n - len(self.ms)} of {self.n} requests failed"
        return (max(self.done.values()) - self.t0) * 1e3

    @property
    def busy(self): return any(t.is_alive() for t in self.threads)
