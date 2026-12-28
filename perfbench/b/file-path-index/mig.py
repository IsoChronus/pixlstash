"""Upgrade copy B with the real migration, first with the file out of the page cache, then again warm."""
import logging, os, shutil, sys, time
W = os.path.expanduser("~/.cache/pixlstash-work/fpi"); sys.path.insert(0, os.path.expanduser("~/.cache/pixlstash-work/m-fs"))
import pixlstash.server
from pixlstash.database import create_configured_engine, _run_migrations
from sqlalchemy import text
logging.disable(logging.CRITICAL)
def drop(p):
    fd = os.open(p, os.O_RDONLY); os.fsync(fd); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
p = f"{W}/B/vault.db"
for arm in ("warm", "cold"):
    e = create_configured_engine(p)
    with e.connect() as c:
        print("at", c.execute(text("select version_num from alembic_version")).all(), end=" ")
        c.execute(text("PRAGMA wal_checkpoint(TRUNCATE)")); c.commit()
    e.dispose(); before = os.path.getsize(p)
    if arm == "cold": drop(p)
    else:
        with open(p, "rb") as f:
            while f.read(1 << 24): pass
    e = create_configured_engine(p)
    with e.connect() as c:
        t = time.perf_counter(); _run_migrations(c, p, True); t = time.perf_counter() - t
        c.execute(text("PRAGMA wal_checkpoint(TRUNCATE)")); c.commit()
        print(arm, f"{t:.2f} s", "file", before, "->", os.path.getsize(p), c.execute(text("select name from sqlite_master where name='ix_picture_file_path_deleted'")).all())
    e.dispose()
    if arm != "warm" or not globals().get("last"):
        pass
    n = globals().get("n", 0) + 1
    if n < 2: shutil.copy(f"{W}/base/lib/images/vault.db", p)
