"""Only to look, not to judge: where the time and the memory of a watch import go. Used by xwatch_where.py and its variants."""
import contextlib, os, threading, time
import xwatch
from _b import repair, where_time_goes
from xwatch import BUSY, FREE, METRICS, WRITES, prepare, seed  # noqa: F401
TASK = "pixlstash/tasks/watch_folder_import_task.py"
CASES = {k: dict(xwatch.CASES[k], runs=3) for k in ("100,000: 250 files", "100,000: 1,000 files", "2,000: 1,000 files", "2,000: 250 files", "100,000: 150 large", "2,000, analysis", "1,000, page open")}
LOOK = {"look: " + k: dict(xwatch.CASES[k], runs=1, look=True) for k in ("100,000: 1,000 files", "2,000: 1,000 files", "100,000: 150 large", "2,000, analysis")}


@contextlib.contextmanager
def levels(into):
    """The highest private and file-backed memory of the process, read every 20 ms, above the level at the start."""
    def read(): return {l.split(":")[0]: int(l.split()[1]) / 1024 for l in open("/proc/self/status") if l.startswith(("RssAnon", "RssFile"))}
    a, top, stop = read(), {}, threading.Event()
    def loop():
        while not stop.wait(.02):
            for k, v in read().items(): top[k] = max(top.get(k, 0), v)
    t = threading.Thread(target=loop, daemon=True); t.start()
    try: yield
    finally: stop.set(); t.join(); into.update({k: round(top.get(k, a[k]) - a[k], 1) for k in a})


def run(ctx):
    from pixlstash.database import VaultDatabase
    peak, opened = ctx.peak, []
    start = VaultDatabase.__init__
    def keep_db(self, *a, **k): start(self, *a, **k); opened.append(self)
    VaultDatabase.__init__ = keep_db
    @contextlib.contextmanager
    def peak_and_look():
        where, level = {}, {}
        with levels(level), (where_time_goes(where) if ctx.case.get("look") else contextlib.nullcontext()), peak() as p: yield p
        ctx.notes.update(where=where, level=level, pool=[getattr(getattr(d, a), "pool").status() for d in opened for a in ("_engine", "engine") if hasattr(d, a)])
    ctx.peak = peak_and_look
    return xwatch.run(ctx)
