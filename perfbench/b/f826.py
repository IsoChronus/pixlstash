"""Search by text: a prompt is cleaned of file names only when it holds the search words."""
import sqlite3
from _b import Reads, extras, server, stand_in
CLAIM = "30,000 prompts of 930 characters are checked in 79 ms instead of 426 ms (rare word), 291 instead of 454 ms (word in half of them)"
CASES = {
    "small": dict(pictures=2000, tags=10, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=10, faces=0, runs=8),
}
C, G = dict(role="claim", unit="ms", need=1.1, floor=100), dict(role="guard", unit="ms", floor=100)
# search_*: the whole request. check_*: only the test of every prompt, which the PR's table shows.
METRICS = {"search_rare": C, "check_rare": dict(role="claim", unit="ms", need=2.5, floor=100), "check_half": dict(role="claim", unit="ms", need=1.2, floor=100),
           "check_every": G, "check_two_words": G, "search_every": G, "visitor": G}


def seed(db, rng, case):
    extras(db, rng, case["pictures"], faces=False)
    # A word in every prompt, one in half, one in 0.5 %; LoRA tags in a third, embeddings in a sixth, some of them named like a search word.
    db.execute("""UPDATE picture SET comfyui_positive_prompt='masterpiece, ' || comfyui_positive_prompt || CASE WHEN id % 2 = 0 THEN ', meadow' ELSE '' END || CASE WHEN id % 200 = 11 THEN ', zebra' ELSE '' END
        || CASE WHEN id % 3 = 0 THEN ' <lora:style_' || (id % 50) || ':0.8>' ELSE '' END || CASE WHEN id % 6 = 1 THEN ', embedding:bad-hands-' || (id % 9) ELSE '' END || CASE WHEN id % 300 = 7 THEN ' <lora:zebra:1>, embedding:zebra' ELSE '' END
        WHERE comfyui_positive_prompt IS NOT NULL""")


def run(ctx):
    from sqlalchemy import text
    with server(ctx) as (srv, c):
        db = sqlite3.connect(ctx.vault_file()); stand_in(srv, db, [11, 401, 777, 1203], list(range(21, 1221, 100))); db.close()
        r = Reads(ctx, c); q = lambda words, more="": f"/pictures/search?query={words}&top_n=10000&fields=grid{more}"
        r.add("search_rare", q("zebra"), n=3); r.add("search_every", q("masterpiece", "&limit=200"), n=2); r.add("visitor", q("zebra"), client=ctx.visitor(srv, c, "picture_set", 12), n=3)
        check = lambda words: srv.vault.db.run_immediate_read_task(lambda s: [x[0] for x in s.execute(text("SELECT id FROM picture WHERE prompt_text_match(comfyui_positive_prompt, :q) ORDER BY id"), {"q": words})])
        from _b import digest
        for name, words in (("rare", "zebra"), ("half", "meadow"), ("every", "masterpiece"), ("two_words", "masterpiece meadow")):
            v = check(words); r.check["check_" + name] = digest(v); r.size["check_" + name] = len(v); r.out["check_" + name] = ctx.time(lambda: check(words), n=3)
        return r.done()
