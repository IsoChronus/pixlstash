"""Paired timings: the same app functions on two copies of one library, A without and B with the index."""
import json, logging, os, random, statistics as st, sys, time, uuid
W = os.path.expanduser("~/.cache/pixlstash-work/fpi"); sys.path.insert(0, f"{W}/dev"); logging.disable(logging.CRITICAL)
from sqlalchemy import delete, text, update
from sqlmodel import Session, select
import pixlstash.server
from pixlstash.database import create_configured_engine
from pixlstash.db_models.picture import Picture
from pixlstash.services import import_dedup_service as ids, scrapheap_service as sc
from pixlstash.utils.sql_chunking import chunked
R = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1); ROUNDS = 9
E = {a: create_configured_engine(f"{W}/{a}/vault.db") for a in "AB"}
with Session(E["A"]) as s:
    known = s.exec(select(Picture.file_path).where(Picture.deleted.is_(False)).order_by(Picture.id)).all()
    heap = s.exec(select(Picture.id).where(Picture.deleted.is_(True))).all()
R.shuffle(heap)
def once(n): x = heap[:n]; del heap[:n]; return x
def new(n): return [Picture(file_path=f"{uuid.UUID(int=R.getrandbits(128), version=4)}.jpg", pixel_sha=f"{R.getrandbits(256):064x}", size_bytes=1000 + i) for i in range(n)]
def check(paths):          # the read of insert_or_adopt_in_session, on its own
    def f(s):
        for c in chunked(paths):
            s.exec(select(Picture.file_path, Picture.pixel_sha, Picture.size_bytes, Picture.id).where(Picture.file_path.in_(c), Picture.deleted.is_(False))).all()
    return f
def scan(paths): return lambda s: s.exec(select(Picture.file_path).where(Picture.file_path.in_(paths))).all()
def existing(paths):
    def f(s):
        for c in chunked(paths): s.exec(select(Picture.file_path, Picture.id).where(Picture.file_path.in_(list(c)))).all()
    return f
def adopt(rows):           # whole function: look-up and insert
    d = [r.model_dump(exclude={"id"}) for r in rows]
    return lambda s: (ids.insert_or_adopt_in_session(s, [Picture(**x) for x in d]), s.flush())
def raw_insert(rows):
    d = [r.model_dump(exclude={"id"}) for r in rows]
    return lambda s: (s.add_all([Picture(**x) for x in d]), s.flush())
def purge(i): return lambda s: sc.purge_rows_in_session(s, i, [])
def move(i, tag): return lambda s: [s.execute(update(Picture).where(Picture.id == k).values(file_path=f"/home/me/pictures/moved{tag}/{k}.jpg")) for k in i]
def case(k):
    if k == "import, 1 new picture": return adopt(new(1))
    if k == "import, 500 new pictures": return adopt(new(500))
    if k == "folder scan check, 500 files": return scan([p.file_path for p in new(250)] + R.sample(known, 250))
    if k == "folder import check, 5000 files": return existing([p.file_path for p in new(2500)] + R.sample(known, 2500))
    if k == "delete 1 for good": return purge(once(1))
    if k == "delete 200 for good": return purge(once(200))
    if k == "write: plain insert of 1000": return raw_insert(new(1000))
    if k == "write: new path for 1000": return move(R.sample(range(1, 100001), 1000), R.random())
CASES = ["import, 1 new picture", "import, 500 new pictures", "folder scan check, 500 files", "folder import check, 5000 files", "delete 1 for good", "delete 200 for good", "write: plain insert of 1000", "write: new path for 1000"]
out = {}; t0 = time.time()
for k in CASES:
    T = {"A": [], "B": []}
    for r in range(ROUNDS):
        f = case(k)
        for a in ("AB" if r % 2 else "BA"):
            with Session(E[a]) as s:
                s.execute(text("select 1")); t = time.perf_counter(); f(s); T[a].append((time.perf_counter() - t) * 1e3); s.rollback()
    A, B = T["A"][1:], T["B"][1:]
    out[k] = [round(st.median(A), 2), round(st.median(B), 2), sum(b < a for a, b in zip(A, B)), len(A)]
    print(f"{k:34} without {out[k][0]:9.2f} ms   with {out[k][1]:9.2f} ms   faster in {out[k][2]}/{out[k][3]}", flush=True)
json.dump(out, open(f"{W}/pair-{sys.argv[1] if len(sys.argv) > 1 else 1}.json", "w")); print(f"{time.time() - t0:.0f} s")
