"""--patch=_xfirstpage_onereader: while the file "one-reader" is in the library folder, the server runs one database read at a time.

It stands for a machine with one slow core or a slow disk. b/xfirstpage.mjs makes the file and takes it away. The lock may be
taken twice by one thread, because a read may start another one.
"""
import os, sys, threading


def patch(srv, code):
    flag = os.path.join(sys.argv[3], "one-reader")  # argv is ["one.py", "--none", code, lib] here
    if os.path.exists(flag): os.unlink(flag)  # left by a run that failed: the library is not copied between runs
    real, one = srv.vault.db.run_immediate_read_task, threading.RLock()

    def read(*a, **k):
        if not os.path.exists(flag): return real(*a, **k)
        with one: return real(*a, **k)

    srv.vault.db.run_immediate_read_task = read
