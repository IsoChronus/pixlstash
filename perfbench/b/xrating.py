"""The sidebar and the statistics beside the grid: a star, ten stars, a heart, a tag behind a picture, batches of text recognition.

Reached by: the owner in the app or a browser, "All pictures" sorted by date, stars and hearts by key on the selected picture. A real
headless Chromium on the arm's built page (Vue in production mode) and the arm's own server; b/xrating.mjs acts, b/_xrating_events.py
sends the event of a finished text-recognition batch.
Claim: ten_page_ms, the time the page is busy during ten stars with 200 people, because each refresh drew every face again.
Every other metric is a guard: a rating, a tag, text recognition and the statistics must cost the same as on develop. The needs and floors are those of the first run.
star_*, ten_*, fast_*: the requests and the server's processor time of one star, ten at one per second, ten at three per second.
other_ms: the page asks for another picture's details 50 ms after each of the ten stars is stored.
later_ms asks 880 ms after it, when both arms refresh the sidebar. heart_ms ends when the Favourites number is right.
tag_*: a tag on another picture while the side panel shows the selected one; back_ms: until its statistics are right again on screen.
text_*: five batches, 1.7 s apart. filed_ms: a picture goes into a set, until the Inbox number is right; filed_busy_ms: the same during
eight batches, one every 0.5 s. That number says that the Inbox waits for the end of the batches, not how long they last in daily use.
follow_ms: three stars for a picture, one second later five for another one of the same set and person, which now leads: from the stored
second rating until the set's row and the person's face draw it. smart_row_ms: five stars for ten pictures, one per second: mean time from
a stored rating until the number of the smart set holds it. Both say whether a row of ratings shows later than on develop.
settled_ms is no time that a person notices: on develop it ends with a second refresh that often reads the same again.
The answer compares every number of the sidebar after each step, the stars and hearts the server holds, and the statistics tiles.
The numbers of requests can differ between the arms, because a page that is not busy joins fewer refreshes, so they are not in the answer.
"""
import json, os, sqlite3
import _b, _web

CLAIM = "a person's face in the sidebar is drawn again only when it changed"
FRONTEND = WRITES = True
S = dict(tags=6, sets=2, embeddings=False, runs=6)
STAR, ALL, ROW = ["star", "stats", "text"], ["star", "ten"], dict(parts=["follow"], follow=True)
CASES = {"2,000 pictures, 20 people": dict(pictures=2000, people=20, parts=STAR, **S), "2,000 pictures, 200 people": dict(pictures=2000, people=200, parts=ALL, **S),
         "20,000 pictures, 20 people": dict(pictures=20_000, people=20, parts=STAR, **S), "20,000 pictures, 200 people": dict(pictures=20_000, people=200, parts=ALL, **S),
         "100,000 pictures, 20 people": dict(pictures=100_000, people=20, parts=STAR, **S), "100,000 pictures, 200 people": dict(pictures=100_000, people=200, parts=ALL, **S),
         "2,000 pictures, 20 people, a row of stars": dict(pictures=2000, people=20, **ROW, **S), "2,000 pictures, 200 people, a row of stars": dict(pictures=2000, people=200, **ROW, **S),
         "20,000 pictures, 20 people, a row of stars": dict(pictures=20_000, people=20, **ROW, **S), "100,000 pictures, 20 people, a row of stars": dict(pictures=100_000, people=20, **ROW, **S), "100,000 pictures, 20 people, a row of stars, person 20": dict(pictures=100_000, people=20, who=20, **ROW, **S)}
TEN = dict(parts=["people"], ten=True)
CASES.update({f"{n:,} pictures, 200 people, memory{t}": dict(pictures=n, people=200, parts=q, snap=True, **S) for n in (2000, 20_000, 100_000) for t, q in (("", ALL), (" after a star", ["star"]))})
CASES.update({f"{n:,} pictures, {k} people, stars for ten people": dict(pictures=n, people=k, **TEN, **S) for n in (2000, 20_000, 100_000) for k in (20, 200)})
TOP = 60  # the newest pictures, which the script acts on: no star, no heart, no set, no person, so all are in the Inbox


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {"ten_page_ms": C(1.2, 100), "text_api": G(8, "requests"), "text_cpu_ms": G(100),
           "star_api": G(20, "requests"), "star_cpu_ms": G(100), "ten_api": G(100, "requests"), "ten_cpu_ms": G(200), "other_ms": G(50), "fast_cpu_ms": G(200), "heart_ms": G(100),
           "tag_stats": G(1, "requests"), "tag_cpu_ms": G(100), "filed_busy_ms": G(1000),
           "later_ms": G(50), "smart_ms": G(300), "settled_ms": G(200), "back_ms": G(500), "first_ms": G(100), "filed_ms": G(200), "heap_mib": G(20, "MiB"),
           "follow_ms": G(100), "smart_row_ms": G(300)}
METRICS.update({f"p{g}_{k}": G(100, "requests" if k == "api" else "ms") for g in (500, 700, 1000, 1300, 1500, 2000) for k in ("api", "cpu_ms", "mean_ms", "max_ms", "last_ms")})
METRICS.update({f"r{g}_{k}": G(100, "requests" if k == "api" else "ms") for g in (500, 700, 1000, 1300, 1500, 2000) for k in ("api", "cpu_ms", "face_ms", "face_last_ms", "set_ms", "set_last_ms")})


def seed(db, rng, case):
    """One picture in four shows one of *people*; a smart set holds the pictures with five stars, as its rule left it."""
    _web.seed(db, case); n, people, top = case["pictures"], case["people"], case["pictures"] - TOP
    db.execute("DELETE FROM tag WHERE tag NOT IN (SELECT tag FROM tag GROUP BY tag ORDER BY COUNT(*) DESC, tag LIMIT 300)")
    db.execute("UPDATE picture SET favourite=(id % 100 = 7 AND id <= ?)", (top,))
    db.execute("UPDATE picture SET score=NULL, imported_at='2099-01-01 08:00:00.000000' WHERE id > ?", (top,))
    db.execute("DELETE FROM picturesetmember WHERE picture_id > ?", (top,))
    _b.put(db, "character", ("id", "name"), [(i, f"Person {i}") for i in range(1, people + 1)])
    _b.put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
           [(p, 0, 0, 1 + p // 4 % people, f"[{100 + p % 200}, 120, {400 + p % 200}, 520]", rng.bytes(2048), "buffalo_l") for p in range(1, top + 1, 4)])
    smart = case["sets"] + 1
    db.execute("INSERT INTO pictureset(id, name, locked, smart) VALUES(?, 'Five stars', 0, ?)", (smart, json.dumps({"filter": "min_score=5", "summary": None, "removed": []})))
    db.execute("INSERT INTO picturesetmember(set_id, picture_id, smart_auto) SELECT ?, id, 1 FROM picture WHERE score = 5 OR stack_id IN (SELECT stack_id FROM picture WHERE score = 5)", (smart,))
    if case.get("follow"):  # one more set, and person 1, hold only two of the newest pictures: the one with more stars leads both (b/xrating.mjs takes the same two)
        pair = [i for i in range(n, top, -1) if (i - 1) % 18 > 3][2:4]
        db.execute("INSERT INTO pictureset(id, name, locked) VALUES(?, 'Two pictures', 0)", (smart + 1,))
        db.executemany("INSERT INTO picturesetmember(set_id, picture_id) VALUES(?, ?)", [(smart + 1, i) for i in pair])
        who = case.get("who", 1); db.execute("DELETE FROM face WHERE character_id = ?", (who,))
        _b.put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"), [(i, 0, 0, who, "[100, 120, 400, 520]", rng.bytes(2048), "buffalo_l") for i in pair])


    if case.get("ten"):  # ten of the newest pictures show ten people, one each: five stars make the picture lead, one star lets the older one lead again
        many = [i for i in range(n, top, -1) if (i - 1) % 18 > 3][:10]
        db.executemany("UPDATE picture SET score=4 WHERE id=(SELECT MAX(picture_id) FROM face WHERE character_id=?)", [(w,) for w in ten_people(people)])
        _b.put(db, "face", ("picture_id", "frame_index", "face_index", "character_id", "bbox", "features", "model_pack"),
               [(i, 0, 0, who, "[100, 120, 400, 520]", rng.bytes(2048), "buffalo_l") for i, who in zip(many, ten_people(people))])


def ten_people(people):
    """Ten people from the whole list, not in its order."""
    names = sorted(range(1, people + 1), key=lambda i: f"Person {i}")
    return [names[(k * 7 % 10) * (people - 1) // 9] for k in range(10)]


def prepare(ctx):
    """Files for the newest pictures, and the crop of each person's face that the server keeps after its first showing."""
    n = ctx.case["pictures"]; _web.prepare(ctx, originals=range(n - 99, n + 1))
    folder = os.path.join(os.path.dirname(ctx.vault_file()), "tmp", "face_thumbnails"); os.makedirs(folder, exist_ok=True)
    db = sqlite3.connect(ctx.vault_file())
    best = db.execute("""SELECT who, id, score FROM (SELECT f.character_id who, p.id, p.score, ROW_NUMBER() OVER (PARTITION BY f.character_id ORDER BY p.score IS NULL, p.score DESC, p.id DESC) place
        FROM face f JOIN picture p ON p.id = f.picture_id WHERE f.character_id IS NOT NULL) WHERE place = 1""").fetchall(); db.close()
    assert len(best) == ctx.case["people"], len(best)
    for who, pic, score in best:
        _web.photo(256, 256, who).save(f"{folder}/character_{who}.webp", quality=80)
        with open(f"{folder}/character_{who}.json", "w") as f:  # the record of routes/characters.py, version 14: another version would crop again
            json.dump(dict(picture_id=pic, score=score, pinned=False, pinned_picture_id=None, cropped_picture_id=pic, version=14), f)


def run(ctx):
    ctx.case["persons"] = ten_people(ctx.case["people"])
    return _web.web(ctx, "xrating.mjs", flags=("--patch=_xrating_events",))
