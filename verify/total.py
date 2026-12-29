"""Highest total and kept bytes over a run of openings, one version per process (tracemalloc, exact bytes).

total.py VERSION_DIR SHAPE FACES MODE [PERSONS]   MODE: window | both (window, grid's first page, grid's next page) | grid (first page only)

Whole requests: the route function with its database read (an in-memory SQLite the tool does not count), then the answer as JSON for the window.
A run opens PERSONS (6) different persons one after the other. Before the count starts one request of a person of the same size runs once, so that
compiled statements and other one-time things are not counted, and the kept groups are cleared. Printed after 1, 2, 4 and 6 persons: the highest total
since the start of the count, and what is kept once the request is over and collected. The count starts at 0 with nothing kept in either version."""
import gc, importlib.util, os, sys, tracemalloc
from types import SimpleNamespace
import numpy as np
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine
import pixlstash.services
from pixlstash.db_models import Character, Face, Picture
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from shapes5 import SHAPES
version, shape, n, mode = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
persons = int(sys.argv[5]) if len(sys.argv) > 5 else 6

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m); return m
fc = load("pixlstash.services.face_clusters", f"{HERE}/{version}_fc.py"); pixlstash.services.face_clusters = fc
route = load("route_under_test", f"{HERE}/{version}_route.py"); assert route.face_clusters is fc

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool); SQLModel.metadata.create_all(engine)
with Session(engine) as s:
    for p in range(persons + 1):
        v = SHAPES[shape](np.random.default_rng(100 * n + p), n)
        first = 20000 + p * 5000
        s.add(Character(id=p + 1, name=f"P{p}")); s.flush()
        for i in range(n): s.add(Picture(id=first + i, score=i % 6 or None, format="png", width=832, height=1216))
        s.flush()
        for i in range(n): s.add(Face(picture_id=first + i, character_id=p + 1, features=v[i].tobytes(), model_pack="buffalo_l"))
        s.commit()
def read(func, *args):
    with Session(engine) as session: return func(session, *args)
vault = SimpleNamespace(db=SimpleNamespace(run_immediate_read_task=read), _insightface_model_pack="buffalo_l")
router = route.create_router(SimpleNamespace(vault=vault)); window = next(r.endpoint for r in router.routes if "GET" in r.methods)
def view(person): return len(window(character_id=person, threshold=.45, centre=None, seed=[]).model_dump_json())
def grid(person): return len(fc.person_cluster_ids(vault, person))
STEPS = {"window": [view], "both": [view, grid, grid], "grid": [grid]}[mode]
def forget():
    for name in ("_PERSON_LABELS", "_PERSON_CLUSTER_IDS", "_PERSON_CLUSTERS"):
        if hasattr(fc, name): getattr(fc, name).clear()
for person in (persons + 1, persons + 1):
    for step in STEPS: step(person)
forget(); gc.collect(); gc.disable()
tracemalloc.start(); base = tracemalloc.get_traced_memory()[0]
tracemalloc.reset_peak()
for person in range(1, persons + 1):
    for step in STEPS:
        step(person); gc.collect()
    if person in (1, 2, 4, 6):
        now, top = tracemalloc.get_traced_memory()
        print(f"TOTAL {version} {shape} {n} {mode} {person} top {top - base} kept {now - base}", flush=True)
before = tracemalloc.get_traced_memory()[0]; forget(); gc.collect()
print(f"HELD {version} {shape} {n} {mode} {persons} places {before - tracemalloc.get_traced_memory()[0]}", flush=True)
