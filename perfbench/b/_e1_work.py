"""--patch=_e1_work: the tagger reads as working (4 more pictures at every look) until the file work-done is in the library folder.
The numbers themselves are counted by the product's own code, so a poll costs what it really costs."""
import os, sys


def patch(srv, code):
    real, done, n = srv.vault.get_worker_progress, os.path.join(sys.argv[3], "work-done"), [0]

    def progress():
        out = real()
        if not os.path.exists(done):
            n[0] += 4; t = out.setdefault("TagTask", {}); total = int(t.get("total") or 100000)
            t.update(active=True, running=True, status="running", current=min(n[0], total), total=total, remaining=max(0, total - n[0]))
        return out
    srv.vault.get_worker_progress = progress
