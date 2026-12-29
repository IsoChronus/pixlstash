"""Text search: one search compares each tag word with the query once, not once per picture, and takes the length of a vector in a cheaper way.

The case *many* is the shape in which the change does worst: 100,000 pictures with about 40,000 different tag words. The search stops
remembering at about 23,000 different words for a search of one word and 13,000 for ten words. Here that happens after about 7,300 and
2,400 pictures, so the search pays for remembering and then compares nearly every picture in full, like develop. No gain is claimed for this case.
Its searches are guards (one_guard_ms ...): they must not get slower.

Its tags follow Zipf's law: the tag in place r of the popularity list is chosen 1/r as often as the first one. Tags that people type are
spread like that, with a few very common tags and a long tail of rare ones:
- Sigurbjornsson and van Zwol, "Flickr Tag Recommendation based on Collective Knowledge", WWW 2008, section 3: 52 million photos with 188
  million tags, 3.7 million of them different. The spread "can be modeled quite accurately by a power law".
- Cattuto, Loreto and Pietronero, "Collaborative Tagging and Semiotic Dynamics", arXiv cs/0605015, section 3: the tail for tags on
  del.icio.us follows a generalized Zipf's law with an exponent between 1 and 2.
The exponent is 1, the flat end of that range. A steeper spread repeats its common words more and reaches the limit later, which would help
the change. The papers count tags, not the words in them. How many words a tag has is my own choice, the same as in the other cases.
The number of different words is chosen, not measured in a real library. It is above the limit, but far below "every word once" (*varied*).
"""
import ctypes, random, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from itertools import accumulate
from _b import digest, extras, put, server, stand_in
CLAIM = "a text search compares each tag word of the library once"
KW = dict(tags=0, faces=0)
# *each*: how often every search is timed in one run. A search of 100,000 pictures takes seconds, so once is enough.
CASES = {
    "small": dict(pictures=2000, **KW, varied=False, each=5, runs=6),
    "varied": dict(pictures=20_000, **KW, varied=True, each=1, runs=8),
    "large": dict(pictures=100_000, **KW, varied=False, each=1, runs=10),
    "many": dict(pictures=100_000, **KW, varied=False, many=True, each=1, runs=10),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=200), dict(role="guard", unit="ms", floor=100)
METRICS = {"one_ms": C, "three_ms": C, "ten_ms": C, "nothing_ms": C, "pair_ms": C, "first_ms": G, "peak": dict(role="guard", unit="MiB", floor=16)}
SEARCHES = ("one", "three", "ten", "nothing", "pair")
METRICS.update({f"{name}_guard_ms": G for name in SEARCHES})  # the same searches in the case *many*


def word(rnd): return "".join(rnd.choices("etaoinshrdlucmfwypvbgk", k=rnd.randint(3, 10)))


def vocabulary(many=False):
    """Words and the tags made of them: half of the tags are one word, the others two or three. 350 words and 400 tags, or many."""
    rnd = random.Random(3); words = [word(rnd) for _ in range(53_000 if many else 350)]
    return words, list(dict.fromkeys(" ".join(rnd.choices(words, k=rnd.choice((1, 1, 1, 2, 2, 3)))) for _ in range(48_000 if many else 400)))


def tagged(pictures, varied, many=False):
    """(picture id, tag) for 8 to 15 different tags in each picture.

    The most used tag is in about four pictures of ten, the least used in one of about 230. In the *varied* library a tag is two
    made-up words that no other picture is likely to hold, and only one picture in a hundred also has a tag of the vocabulary.
    With *many* tags the most used one is in two pictures of three, number 100 in about one of a hundred, number 1,000 in one of a thousand.
    """
    rnd = random.Random(5); tags = vocabulary(many)[1]; weights = list(accumulate(1 / (i + (1 if many else 5)) for i in range(len(tags))))
    for p in range(1, pictures + 1):
        want, mine = rnd.randint(8, 15), {}
        if varied and p % 100 == 7: mine[rnd.choice(tags)] = 1
        while len(mine) < want: mine[f"{word(rnd)} {word(rnd)}" if varied else rnd.choices(tags, cum_weights=weights)[0]] = 1
        for tag in mine: yield p, tag


def queries(many=False):
    """Words of the vocabulary, in the middle of its popularity, and one word that is like no tag."""
    words, tags = vocabulary(many)
    if many: words = [tag.split()[0] for tag in tags]  # a word by its place in the vocabulary would be a rare one here
    return {"one": words[200], "three": " ".join(words[201:204]), "ten": " ".join(words[210:220]), "nothing": "zzxqzzj"}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], people=0)
    put(db, "tag", ("picture_id", "tag"), tagged(case["pictures"], case["varied"], case.get("many", False)))


def run(ctx):
    import sqlite3
    from fastapi.testclient import TestClient
    out, check, each, many = {}, {}, ctx.case["each"], ctx.case.get("many", False)
    with server(ctx) as (srv, c):
        # The text models are not part of the change: both arms get the same fixed query embeddings.
        db = sqlite3.connect(ctx.vault_file()); stand_in(srv, db, [11, 401, 777, 1203], list(range(21, 1221, 100)))
        words = {w for (t,) in db.execute("SELECT DISTINCT tag FROM tag") for w in t.split()}; db.close()

        def ask(text, client=c):
            """The request of searchPictures in frontend/src/api/pictures.js, sent by the grid for a text without a filter."""
            q = urllib.parse.quote(text); r = client.get(f"{ctx.api}/pictures/search?query={q}&top_n=10000&query={q}&fields=grid")
            assert r.status_code == 200, (text, r.status_code, r.text[:300]); return r.json()

        texts = queries(many); sizes = {}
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
        if many:
            assert 38_000 < len(words) < 42_000, len(words)
            out = {k.replace("_ms", "_guard_ms") if k[:-3] in SEARCHES else k: v for k, v in out.items()}
    return {**out, "_check": check}
