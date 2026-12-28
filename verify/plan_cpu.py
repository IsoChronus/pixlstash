"""CPU time of the layout planners: LABEL BASE CASES REPEATS. Cases as in plan_mem.py. The first round is thrown away."""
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
for name in ():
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
repeats = int(sys.argv[4])
libs = [(c, *library(*c[:5], c[5] if len(c) > 5 else 0, f"lib{i}")) for i, c in enumerate(cases)]
gc.collect(); gc.freeze()
for r in range(repeats + 1):
    for c, s, root in libs:
        w, t = time.perf_counter(), time.process_time()
        out = go(s, root, c[0], c[4])
        t, w = time.process_time() - t, time.perf_counter() - w
        s.expire_all(); s.expunge_all(); k = len(out[0]) if not isinstance(out, dict) else out["picture_count"]; del out; gc.collect()
        if r: print(json.dumps(dict(v=label, case=c, cpu=round(t * 1e3, 2), ms=round(w * 1e3, 2), moves=k)), flush=True)
for c, s, root in libs: s.close(); shutil.rmtree(root)
