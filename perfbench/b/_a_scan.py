"""A library in which a tag scan has something to find, and the list of what it found."""
from _a import DAY, ok


def seed(db, rng, case):
    """Fifty groups of ten equal pictures. In half of them eight carry "scan me" and two lack it, in the other half two carry it.

    One picture in five of the rest carries it too. Nobody uses the tag "never used"; the tagger is sure of it on 300 pictures.
    """
    n = case["pictures"]
    for g in range(50):
        first = 1 + g * 10
        db.execute("UPDATE picture SET image_embedding=(SELECT image_embedding FROM picture WHERE id=?) WHERE id BETWEEN ? AND ?", (first, first + 1, first + 9))
        have = range(first, first + 8) if g % 2 else range(first + 4, first + 6)
        db.executemany("INSERT INTO tag(picture_id, tag) VALUES(?, 'scan me')", ((p,) for p in have))
    db.executemany("INSERT INTO tag(picture_id, tag) VALUES(?, 'scan me')", ((p,) for p in range(501, n + 1, 5)))
    db.executemany("INSERT INTO tag_prediction(picture_id, tag, confidence, model_version, status, predicted_at, label_state) VALUES(?, 'never used', .99, 'tagger-v1', 'PENDING', ?, 'UNKNOWN')", ((p, DAY) for p in range(601, 901)))


def start(c, api, tag): return ok(c.post(api + "/tag_suggestions/scan", json={"tag": tag, "project": None}))


def listed(c, api, tag):
    """What the scan proposes, without its row ids and dates."""
    got = ok(c.get(api + "/tag_suggestions", params={"tag": tag, "limit": 1000})); rows = got if isinstance(got, list) else got.get("suggestions", got.get("items", []))
    return sorted(([r.get(k) for k in ("picture_id", "direction", "score", "twin_picture_id", "twin_sim", "pos_frac", "reason")] for r in rows), key=str)
