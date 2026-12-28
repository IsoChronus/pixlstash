p='tests/test_restore.py'
s=open(p).read()
s+='''

@pytest.mark.parametrize("deletions", [0, 5])
@pytest.mark.parametrize("n", [1, 20, 100])
def test_count_statements(server, n, deletions):
    ids = []
    for i in range(n):
        name = f"count-{n}-{deletions}-{i}.jpg"
        _create_file(server, name)
        ids.append(_add_picture(server, name, "before", pixel_sha=f"c-{n}-{deletions}-{i}").id)
    server.vault.db.run_task(lambda s: (s.execute(text("DELETE FROM deleted_file_log")), s.commit()))
    for i in range(deletions):
        _add_deleted_log(server, f"unrelated-{n}-{i}.jpg", pixel_sha=f"u{n}-{i}", file_removed=True)
    cp = server.vault.snapshot_service.create_snapshot("MANUAL")
    seen = []
    items = [{"type": "picture", "id": pid} for pid in ids]
    me = threading.get_ident()

    def listen(conn, cursor, statement, params, context, many):
        if "task_" not in statement:
            seen.append(statement.split()[0])

    out = {}
    event.listen(Engine, "before_cursor_execute", listen)
    try:
        for what, call in (
            ("preview", lambda: server.vault.restore_service.preview_batch(cp.id, items)),
            ("restore", lambda: server.vault.restore_service.restore_batch(cp.id, items)),
        ):
            seen.clear()
            call()
            out[what] = len(seen)
    finally:
        event.remove(Engine, "before_cursor_execute", listen)
    print(f"COUNT passed n={n} deletions={deletions} {out}")
'''
open(p,'w').write(s)
