"""100k generated library: half with random file names in the library root, half in reference folders."""
import os, random, sys, uuid
sys.path.insert(0, os.path.expanduser("~/.local/share/pixlstash-perf-evidence/2026-12-26/perfbench"))
import fixture
W = os.path.expanduser("~/.cache/pixlstash-work/fpi")
def seed(db, rng):
    r = random.Random(7)
    def path(p):
        k = p % 1000
        if k < 500: return f"{uuid.UUID(int=r.getrandbits(128), version=4)}.jpg"
        if k < 510: return f"/home/me/pictures/small/IMG_{p:07}.jpg"           # 1 %
        if k < 600: return f"/home/me/pictures/middle/IMG_{r.randrange(10**8):08}_{p}.jpg"  # 9 %
        return f"/home/me/pictures/big/{2010 + p % 15}/{p % 12 + 1:02}/IMG_{r.randrange(10**8):08}_{p}.jpg"  # 40 %
    n = db.execute("SELECT max(id) FROM picture").fetchone()[0]
    db.executemany("UPDATE picture SET file_path=? WHERE id=?", [(path(p), p) for p in range(1, n + 1)])
    # One picture in fifty lies in the Scrapheap.
    db.execute("UPDATE picture SET deleted=1, deleted_at='2025-01-01 08:00:00.000000' WHERE id % 50 = 0")
fixture.build(f"{W}/base", f"{W}/live", f"{W}/dev", int(sys.argv[1]), tags=6, sets=40, projects=5, faces=1, seed=seed)
