"""Text search: one search compares each tag word with the query once, not once per picture, and takes the length of a vector in a cheaper way."""
import ctypes, random, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from _b import digest, extras, put, server, stand_in
CLAIM = "a text search compares each tag word of the library once"
KW = dict(tags=0, faces=0)
# *each*: how often every search is timed in one run. A search of 100,000 pictures takes seconds, so once is enough.
CASES = {
    "small": dict(pictures=2000, **KW, varied=False, each=5, runs=6),
    "varied": dict(pictures=20_000, **KW, varied=True, each=1, runs=8),
    "large": dict(pictures=100_000, **KW, varied=False, each=1, runs=10),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=200), dict(role="guard", unit="ms", floor=100)
METRICS = {"one_ms": C, "three_ms": C, "ten_ms": C, "nothing_ms": C, "pair_ms": C, "first_ms": G, "peak": dict(role="guard", unit="MiB", floor=16)}


def word(rnd): return "".join(rnd.choices("etaoinshrdlucmfwypvbgk", k=rnd.randint(3, 10)))


def vocabulary():
    """350 words and the 400 tags made of them: half of the tags are one word, the others two or three."""
    rnd = random.Random(3); words = [word(rnd) for _ in range(350)]
    return words, list(dict.fromkeys(" ".join(rnd.choices(words, k=rnd.choice((1, 1, 1, 2, 2, 3)))) for _ in range(400)))


def tagged(pictures, varied):
    """(picture id, tag) for 8 to 15 different tags in each picture.

    The most used tag is in about four pictures of ten, the least used in one of about 230. In the *varied* library a tag is two
    made-up words that no other picture is likely to hold, and only one picture in a hundred also has a tag of the vocabulary.
    """
    rnd = random.Random(5); tags = vocabulary()[1]; weights = [1 / (i + 5) for i in range(len(tags))]
    for p in range(1, pictures + 1):
        want, mine = rnd.randint(8, 15), {}
        if varied and p % 100 == 7: mine[rnd.choice(tags)] = 1
        while len(mine) < want: mine[f"{word(rnd)} {word(rnd)}" if varied else rnd.choices(tags, weights)[0]] = 1
        for tag in mine: yield p, tag


def queries():
    """Words of the vocabulary, in the middle of its popularity, and one word that is like no tag."""
    words = vocabulary()[0]
    return {"one": words[200], "three": " ".join(words[201:204]), "ten": " ".join(words[210:220]), "nothing": "zzxqzzj"}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], people=0)
    put(db, "tag", ("picture_id", "tag"), tagged(case["pictures"], case["varied"]))


def run(ctx):
    import sqlite3
    from fastapi.testclient import TestClient
    out, check, each = {}, {}, ctx.case["each"]
    with server(ctx) as (srv, c):
        # The text models are not part of the change: both arms get the same fixed query embeddings.
        db = sqlite3.connect(ctx.vault_file()); stand_in(srv, db, [11, 401, 777, 1203], list(range(21, 1221, 100)))
        words = {w for (t,) in db.execute("SELECT DISTINCT tag FROM tag") for w in t.split()}; db.close()

        def ask(text, client=c):
            """The request of searchPictures in frontend/src/api/pictures.js, sent by the grid for a text without a filter."""
            q = urllib.parse.quote(text); r = client.get(f"{ctx.api}/pictures/search?query={q}&top_n=10000&query={q}&fields=grid")
            assert r.status_code == 200, (text, r.status_code, r.text[:300]); return r.json()

        texts = queries(); sizes = {}
        def note(name, rows): check[name] = digest(rows); sizes[name] = len(rows)

        out["first_ms"], rows = ctx.once(lambda: ask(texts["one"])); note("one", rows); del rows
        # Give back what the first search left behind, or the level that the peak starts from holds part of it.
        ctypes.CDLL(None).malloc_trim(0)
        with ctx.peak() as p: rows = ask(texts["ten"])
        out["peak"] = p.mib; note("ten", rows); del rows
        for name in ("one", "three", "ten", "nothing"):
            last = []
            out[name + "_ms"] = ctx.time(lambda: last.append(ask(texts[name])), n=each, warm=0)
            for rows in last: note(name + " again", rows)
            del last, rows

        # Two people search for different words at the same moment.
        other = TestClient(srv.api); r = other.post(ctx.api + "/login", json={"username": ctx.user, "password": ctx.pw}); assert r.status_code == 200, r.text
        with ThreadPoolExecutor(2) as pool:
            both = []
            def two():
                jobs = [pool.submit(ask, texts["one"], c), pool.submit(ask, texts["three"], other)]; both.append([j.result() for j in jobs])
            out["pair_ms"] = ctx.time(two, n=each, warm=0)
        for a, b in both: note("one of two", a); note("three of two", b)
        assert check["one"] == check["one again"] == check["one of two"] and check["three again"] == check["three of two"] and check["ten"] == check["ten again"], check
        assert sizes["one"] and sizes["three again"], sizes
        ctx.notes.update(sizes=sizes, tag_words=len(words))
    return {**out, "_check": check}
