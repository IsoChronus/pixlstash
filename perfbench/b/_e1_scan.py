"""--patch=_e1_scan: every model folder reads as "being scanned" until the file scan-done is in the library folder, so the page keeps
polling for as long as the bench wants. The real scan runs as usual."""
import os, sys


def patch(srv, code):
    from pixlstash.routes import model_folders as m
    real, done = m.scan_state, os.path.join(sys.argv[3], "scan-done")
    m.scan_state = lambda i: real(i) if os.path.exists(done) else ("running", None, None)
