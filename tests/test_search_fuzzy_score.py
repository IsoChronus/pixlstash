"""The fuzzy tag score that free-text search runs once per picture (#3033).

It runs inside SQLite for every picture in the library, so its cost is
per-request cost times the library size: one distance per tag/word pair, and
no log line above DEBUG. Pictures share their tags, so a search compares a tag
word once and remembers it until its statement ends.
"""

import logging
import math
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from sqlmodel import Session, SQLModel

from pixlstash import database
from pixlstash.database import (
    create_configured_engine,
    levenshtein_with_id,
    remembered_tag_distances,
)
from pixlstash.db_models import Picture, Tag
from pixlstash.utils.image_processing.image_utils import ImageUtils

# Scores recorded from the code before #3033; the rewrite must not move them.
GOLDEN = [
    (
        "woman beach sunset ocean blonde smiling",
        "blonde woman on the beach",
        0.029407438437717367,
    ),
    ("cat sofa indoor kitten window light", "kitten sitting", 0.27501660697105046),
    (
        "portrait studio lighting woman face",
        "a portrait of the sea",
        0.41718252631679004,
    ),
    ("dog park grass running tree sky clouds", "dgo", 0.8251976853057585),
    ("Red CAR street night rain city", "of", 1.15),
    ("Café naïve résumé tag five", "cafe resume", 0.3510821731137636),
    ("", "cat", 1.15),
    ("cat dog bird fish frog", "", 1.15),
    # Odd input, recorded while every picture was still compared in full.
    (None, "cat", 1.0),
    ("  \t ", "cat", 1.15),
    ("cat dog bird fish frog", "   ", 1.15),
    ('Cat, "dog" it\'s-here bird fish', 'cat "dog", bird', 0.13533783338950878),
    ("İstanbul ΣΑΣ 漢字 naïve sky", "istanbul σας 漢字", 0.09793830027976767),
    ("x" * 3000 + " cat dog bird fish", "x" * 500 + " cat", 0.4365518887203094),
    ("Cat CAT cat dog bird", "cat cat dog", 0.017216184486287325),
]

# The tags of the test library. No word is in two of them.
TAGS = ["blonde woman", "beach", "Red CAR", "sunset sky", "ocean", "smiling"]


@pytest.fixture
def session(tmp_path):
    """An empty library without a server, with the SQL functions of a search."""
    engine = create_configured_engine(tmp_path / "search.db")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def compared(monkeypatch):
    """The tag words handed to the distance function so far."""
    words = []
    real = database.process.cdist

    def counting(tag_words, *args, **kwargs):
        words.extend(tag_words)
        return real(tag_words, *args, **kwargs)

    monkeypatch.setattr(database.process, "cdist", counting)
    return words


def _add_tagged_pictures(session, count):
    """Add pictures that each hold all of TAGS but one."""
    for n in range(count):
        picture = Picture(file_path=f"{n}.jpg")
        session.add(picture)
        session.flush()
        for tag in TAGS:
            if tag != TAGS[-1 - n % len(TAGS)]:
                session.add(Tag(picture_id=picture.id, tag=tag))
    session.commit()


def _search(session, query):
    return Picture.semantic_search(
        session, query=query, query_words=query.split(), query_embedding=None
    )


@pytest.mark.parametrize("tags,query,expected", GOLDEN)
def test_score_is_unchanged(tags, query, expected):
    assert levenshtein_with_id(tags, query, 1) == expected


def test_repeated_query_word_still_counts_twice():
    """A repeated word is two query words to the score, as it always was."""
    tags = "cat sofa indoor kitten window light"
    assert levenshtein_with_id(tags, "kitten kitten", 1) != levenshtein_with_id(
        tags, "kitten", 1
    )


def test_distance_matrix_is_computed_once(monkeypatch):
    """Both minima read one matrix; develop built it twice, pair by pair."""
    calls = []
    real = database.process.cdist

    def counting(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(database.process, "cdist", counting)
    levenshtein_with_id("woman beach sunset ocean", "blonde woman beach", 1)
    assert calls == [
        (["woman", "beach", "sunset", "ocean"], ["blonde", "woman", "beach"])
    ]


def test_nothing_logged_above_debug(caplog):
    caplog.set_level(logging.INFO, logger=database.logger.name)
    levenshtein_with_id("woman beach sunset ocean", "blonde woman beach", 7)
    assert [r for r in caplog.records if r.name == database.logger.name] == []


def test_debug_still_explains_the_score(caplog):
    caplog.set_level(logging.DEBUG, logger=database.logger.name)
    levenshtein_with_id("woman beach sunset ocean", "blonde woman beach", 7)
    messages = [
        r.getMessage() for r in caplog.records if r.name == database.logger.name
    ]
    assert len(messages) == 2
    assert all("picture_id=7" in m for m in messages)


@pytest.mark.parametrize("pictures", [20, 200])
def test_a_search_compares_each_tag_word_once(session, compared, pictures):
    """The number of comparisons follows the tags, not the pictures."""
    _add_tagged_pictures(session, pictures)

    found = _search(session, "woman beach")

    assert len(found) == pictures
    assert sorted(compared) == sorted(" ".join(TAGS).lower().split())


def test_a_search_scores_each_picture_by_its_own_tags(session):
    _add_tagged_pictures(session, 12)

    found = _search(session, "woman beach")

    assert len(found) == 12
    for picture, score in found:
        tags = " ".join(tag.tag for tag in picture.tags)
        match = 1.0 - levenshtein_with_id(tags, "woman beach", picture.id)
        assert score == pytest.approx(0.5 * match**1.5, abs=1e-12)


@pytest.mark.parametrize("room", [database.TAG_DISTANCES_BYTES, 2000])
def test_remembering_does_not_change_a_score(monkeypatch, room):
    """A tag list scores the same whichever lists came before it."""
    monkeypatch.setattr(database, "TAG_DISTANCES_BYTES", room)
    lists = [tags for tags, _, _ in GOLDEN]
    for query in {query for _, query, _ in GOLDEN}:
        alone = [levenshtein_with_id(tags, query, 1) for tags in lists]
        with remembered_tag_distances(query):
            first = [levenshtein_with_id(tags, query, 1) for tags in lists]
            again = [levenshtein_with_id(tags, query, 1) for tags in lists]
        assert first == alone
        assert again == alone


def test_nothing_of_a_search_is_remembered_after_it(session, compared):
    _add_tagged_pictures(session, 3)
    _search(session, "woman beach")
    compared.clear()

    levenshtein_with_id("sunset", "woman beach", 1)

    assert compared == ["sunset"]


def test_nothing_is_remembered_after_a_search_that_failed(compared):
    with pytest.raises(RuntimeError):
        with remembered_tag_distances("woman beach"):
            levenshtein_with_id("sunset", "woman beach", 1)
            raise RuntimeError("the statement failed")
    compared.clear()

    levenshtein_with_id("sunset", "woman beach", 1)

    assert compared == ["sunset"]


def test_distances_are_used_for_their_own_query_only():
    tags, query, expected = GOLDEN[0]
    with remembered_tag_distances("kitten"):
        levenshtein_with_id(tags, "kitten", 1)
        assert levenshtein_with_id(tags, query, 1) == expected


@pytest.mark.parametrize("query_words,most", [(1, 60), (100, 6)])
def test_remembered_words_stay_within_their_room(
    monkeypatch, compared, query_words, most
):
    """A long query leaves room for fewer tag words."""
    monkeypatch.setattr(database, "TAG_DISTANCES_BYTES", 20_000)
    query = " ".join(["kitten"] * query_words)
    tag_words = [f"word{n}" for n in range(500)]
    with remembered_tag_distances(query):
        for word in tag_words:
            levenshtein_with_id(word, query, 1)
            levenshtein_with_id(word, query, 1)

    # A word that was compared only once had been remembered.
    remembered = 2 * len(tag_words) - len(compared)
    assert 0 < remembered <= most


def test_two_searches_at_once_keep_their_distances_apart(compared):
    tags = GOLDEN[0][0]
    queries = [GOLDEN[0][1], "kitten sitting"]
    alone = [levenshtein_with_id(tags, query, 1) for query in queries]
    compared.clear()
    both_run = threading.Barrier(2, timeout=30)

    def search(query):
        with remembered_tag_distances(query):
            both_run.wait()
            scores = {levenshtein_with_id(tags, query, 1) for _ in range(50)}
            both_run.wait()
            return scores

    with ThreadPoolExecutor(max_workers=2) as pool:
        scores = list(pool.map(search, queries))

    assert scores == [{alone[0]}, {alone[1]}]
    # Each search compared each word once.
    assert Counter(compared) == dict.fromkeys(tags.split(), 2)


def test_cosine_similarity_keeps_every_bit():
    """A search sorts by this value, so its last digits must not move."""
    rng = np.random.default_rng(3033)
    for size in (384, 512):
        for a, b in rng.standard_normal((500, 2, size)).astype(np.float32):
            expected = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
            found = ImageUtils.cosine_similarity(a.tobytes(), b.tobytes())
            assert found == float(expected)


def test_cosine_similarity_of_odd_vectors():
    one = np.ones(384, dtype=np.float32).tobytes()
    zero = np.zeros(384, dtype=np.float32).tobytes()
    longer = np.ones(512, dtype=np.float32).tobytes()
    not_a_number = np.full(384, np.nan, dtype=np.float32).tobytes()
    for other in (None, b"", b"abc", zero, longer):
        assert ImageUtils.cosine_similarity(one, other) == 0.0
        assert ImageUtils.cosine_similarity(other, one) == 0.0
    assert math.isnan(ImageUtils.cosine_similarity(one, not_a_number))
    assert ImageUtils.cosine_similarity(one, one) == pytest.approx(1.0)
