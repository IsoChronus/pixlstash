"""For seed(): keep only the `labels` most used tags, as in a library whose pictures share their tags. The fixture alone gives 2,000
pictures 1,834 different tags (the tagger knows 1,876), and the side panel's work grows with the square of that number."""


def keep(db, labels):
    db.execute("CREATE TEMP TABLE keep_tag AS SELECT tag FROM tag GROUP BY tag ORDER BY count(*) DESC, tag LIMIT ?", (labels,))
    for t in ("tag", "tag_prediction"): db.execute(f"DELETE FROM {t} WHERE tag NOT IN (SELECT tag FROM keep_tag)")
    db.execute("DROP TABLE keep_tag")
