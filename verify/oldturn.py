import sys
p='tests/test_restore.py'
s=open(p).read()
a='''def test_full_restore_is_not_refused_when_the_whole_library_moved(server):'''
assert s.count(a)==1
t='''def test_full_restore_keeps_a_picture_of_the_first_versions_after_a_turn(server):
    """The first versions stored no import time. A turn gives the file other
    content, so nothing but the id was left to know the picture by, and the
    restore dropped it as another picture's file."""
    _create_file(server, "early.jpg")
    pid = _add_picture(server, "early.jpg", "before", pixel_sha="sha-upright").id
    cp = server.vault.snapshot_service.create_snapshot("MANUAL")

    def _turn(session):
        pic = session.get(Picture, pid)
        pic.description, pic.pixel_sha = "after", "sha-turned"
        session.commit()

    server.vault.db.run_task(_turn)

    report = server.vault.restore_service.restore_full(cp.id)

    assert report.missing_files_count == 0
    assert _get_picture(server, pid).description == "before"


'''
open(p,'w').write(s.replace(a,t+a))
