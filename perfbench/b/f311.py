"""Saving a rating or a setting while the library is busy with a large change: what everybody else waits."""
from _c import digest, hold_writer, launch, now, others, people, rows, settled, together

CLAIM = "Saving a picture or a setting no longer holds up other requests while the database is busy. Two saves still wait for each other, as before."
WRITES = True
C, G = dict(role="claim", unit="ms", need=5, floor=100), dict(role="guard", unit="ms", floor=2)
METRICS = {
    # The longest wait of an unrelated request (/version) while one save waits a second for the database.
    "others_during_rating": C, "others_during_setting": C,
    # The same with a real large change: many pictures go into a set while ratings arrive.
    "others_during_bulk": dict(role="claim", unit="ms", need=2, floor=50),
    "rating": G, "setting": G,
    # 60 ratings over six connections, and 50 ratings at once while the database is busy: when does a normal read get its answer?
    "ratings_60": dict(role="guard", unit="ms", floor=50), "read_in_burst": dict(role="guard", unit="ms", floor=100),
    # A rating that waits must not wait longer than before.
    "rating_in_bulk": dict(role="guard", unit="ms", floor=50),
}
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, pick=500, runs=6),
    # What a save costs does not depend on the library; the large change does.
    "large": dict(pictures=100000, tags=5, faces=0, pick=20000, runs=8),
}


def seed(db, rng, c):
    settled(db); people(db, 3)
    db.execute("INSERT INTO pictureset(id, name, locked) VALUES(90, 'New', 0)")


def run(ctx):
    n, out, chk = ctx.case["pick"], {}, []; top = ctx.case["pictures"]
    with launch(ctx, "f311") as s:
        c = ctx.login(s); api = ctx.api
        def patch(path, body):
            r = c.patch(api + path, json=body); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()
        def rate(i, v): return patch(f"/pictures/{i}", {"score": v})
        def person(i): return patch("/users/me/config", {"similarity_character": i})
        k = [0]
        def next_rating(): k[0] += 1; rate(1 + k[0] % 5, 1 + k[0] // 5 % 5)
        def next_setting(): k[0] += 1; person(1 + k[0] % 3)
        out["rating"] = ctx.time(next_rating, n=25, warm=5)
        out["setting"] = ctx.time(next_setting, n=25, warm=5)
        out["ratings_60"], _ = together([lambda i=i: rate(100 + i, 1 + i % 5) for i in range(60)], 6)
        with others(s) as w: s.ask("hold_writer", 1); chk.append(rate(10, 4))
        out["others_during_rating"] = w.longest
        with others(s) as w: s.ask("hold_writer", 1); chk.append(person(2))
        out["others_during_setting"] = w.longest

        def add():
            r = c.post(api + "/picture_sets/90/members", json={"picture_ids": list(range(top - n + 1, top + 1))}); assert r.status_code == 200, r.text[:300]; return r.json()
        slow = []
        def timed(i): t = now(); rate(20 + i, 1 + i % 5); slow.append((now() - t) * 1e3)
        with others(s) as w: ctx.notes["bulk_ms"], r = together([add] + [lambda i=i: timed(i) for i in range(6)], 7)
        chk.append(r[0]); out["others_during_bulk"], out["rating_in_bulk"] = w.longest, max(slow)

        # Fifty clients save at once, two of them different fields of one picture.
        s.ask("hold_writer", 1); t = now(); seen = []
        def read(): r = c.get(api + "/pictures/7/score"); seen.append((now() - t) * 1e3); assert r.status_code == 200, r.text[:300]; return r.json()
        jobs = [lambda i=i: rate(200 + i, 1 + i % 5) for i in range(48)] + [lambda: rate(300, 5), lambda: patch("/pictures/300", {"description": "two saves at once"}), read]
        ctx.notes["burst_ms"], r = together(jobs, len(jobs)); chk.append(r[-1]); out["read_in_burst"] = seen[0]
        chk.append(c.get(api + "/users/me/config").json().get("similarity_character"))
    out["_check"] = chk + [digest(rows(ctx, "SELECT id, score, description FROM picture WHERE id < 400 ORDER BY id")), rows(ctx, "SELECT score, description FROM picture WHERE id=300"),
                           rows(ctx, "SELECT count(*) FROM picturesetmember WHERE set_id=90")]
    return out
