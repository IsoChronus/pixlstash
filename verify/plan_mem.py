"""Peak memory and folder checks of the layout planners. One case per process."""
import gc, hashlib, json, logging, os, random, shutil, sys, time, tracemalloc
logging.disable(logging.CRITICAL)
from sqlalchemy import insert
from sqlmodel import Session, SQLModel, create_engine
import pixlstash
from pixlstash.db_models import Character, Face, Picture, PictureProjectMember, Project
from pixlstash.db_models.library_settings import LibrarySettings
from pixlstash.services import layout_move_service as e, layout_migration_service as m
from pixlstash.utils.library_layout import DEFAULT_LAYOUT, format_layout
label, base, cases = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
n = {"stat": 0, "lstat": 0, "resolve": 0}
for name in ("stat", "lstat"):
    def w(f, name):
        def g(*a, **k):
            n[name] += 1
            return f(*a, **k)
        return g
    setattr(os, name, w(getattr(os, name), name))
f0 = e.resolve_path_within
def rp(*a, **k):
    n["resolve"] += 1
    return f0(*a, **k)
e.resolve_path_within = rp
WHERE = {"match": "{p}", "moves": "{p}/Old"}
def library(N, F, exist, block, what, pad, tag):
    root = os.path.join(base, tag); shutil.rmtree(root, ignore_errors=True); pn = "P" + "x" * pad; src = WHERE.get(what, "flat").format(p=pn); os.makedirs(os.path.join(root, src))
    eng = create_engine("sqlite://"); SQLModel.metadata.create_all(eng)
    s = Session(eng)
    s.add(LibrarySettings(layout=format_layout(DEFAULT_LAYOUT)))
    p = Project(name=pn); s.add(p); s.commit(); pid = p.id
    people = [Character(name=f"Person {i}" + "y" * pad) for i in range(F)]; s.add_all([*people, Character(name="Old")]); s.commit()
    cids = [c.id for c in people]; del people
    s.execute(insert(Picture), [dict(id=i, file_path=f"{src}/{i:06}.png", project_id=pid) for i in range(1, N + 1)])
    s.execute(insert(PictureProjectMember), [dict(picture_id=i, project_id=pid) for i in range(1, N + 1)])
    s.execute(insert(Face), [dict(picture_id=i, character_id=cids[(i // block) % F]) for i in range(1, N + 1)])
    s.commit()
    for i in range(1, N + 1): open(os.path.join(root, src, f"{i:06}.png"), "w").close()
    if exist == "there":
        for i in range(F): os.makedirs(os.path.join(root, pn, f"Person {i}" + "y" * pad))
    s.expire_all(); s.expunge_all()
    return s, root
def go(s, root, N, what):
    if what == "preview": return m.preview_in_session(s, root)
    f = {"match": e.plan_match_moves, "moves": e.plan_moves}.get(what)
    if f: return f(s, list(range(1, N + 1)), root)
    return m.plan_migration(s, root, limit=N)
def one(N, F, exist, block, what, pad=0, show=True):
    s, root = library(N, F, exist, block, what, pad, "lib"); gc.collect()
    for k in n: n[k] = 0
    tracemalloc.start()
    out = go(s, root, N, what)
    now, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
    h = hashlib.sha256(repr(out if isinstance(out, dict) else [[(x.picture_id, x.stored_path) for x in out[0]], out[1]]).encode()).hexdigest()[:8]
    if show: print(json.dumps(dict(v=label, what=what, N=N, F=F, ex=exist, block=block, pad=pad, moves=len(out[0]) if not isinstance(out, dict) else out["picture_count"], peak=peak, now=now, **n, hash=h)), flush=True)
    s.close(); shutil.rmtree(root)
for what in sorted({c[4] for c in cases}): one(12, 3, "new", 1, what, 0, False)
for c in cases: one(*c)
