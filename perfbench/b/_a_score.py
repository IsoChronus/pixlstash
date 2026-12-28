"""Smart scores: put pictures back to waiting, and wait until the scoring task has done them."""
import sqlite3, time


def look(ctx):
    """A connection of its own that only reads, so that the waiting itself takes no turn on the server."""
    db = sqlite3.connect(f"file:{ctx.vault_file()}?mode=ro", uri=True, timeout=30, check_same_thread=False)
    return lambda q, *a: db.execute(q, a).fetchall()


def until(done, t0, limit=1500, every=.02):
    """Milliseconds from t0 until done() is true."""
    while not done():
        assert time.perf_counter() - t0 < limit, "the scoring did not finish"
        time.sleep(every)
    return (time.perf_counter() - t0) * 1e3


def waiting(q): return q("SELECT count(*) FROM picture INDEXED BY ix_picture_smart_score_missing WHERE smart_score IS NULL AND deleted=0")[0][0]


def clear(srv, where="1"):
    """Take the scores away and start the scoring; returns the moment."""
    from sqlalchemy import text
    def go(session): session.exec(text(f"UPDATE picture SET smart_score=NULL WHERE {where}")); session.commit()
    srv.vault.db.run_task(go); t0 = time.perf_counter(); srv.vault.wake(); return t0


def score_all(ctx):
    """For prepare(): every picture gets the score that the product itself computes."""
    with ctx.server(keep=("SMART_SCORE",)) as (srv, c):
        q = look(ctx); until(lambda: waiting(q) == 0, clear(srv))


def scores(q, where="1"): return [r[0] for r in q(f"SELECT smart_score FROM picture WHERE {where} ORDER BY id")]
