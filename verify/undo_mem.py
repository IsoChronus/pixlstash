"""Peak memory and file checks of one undo of N moved pictures. args: LABEL BASE JSON-cases
case: [N, viewed, taken, rest]; viewed of them have a prepared copy, the last `taken` own a name that looks like a copy and is taken; rest: other pictures in the library."""
import gc, hashlib, json, logging, os, shutil, sys, tracemalloc
logging.disable(logging.CRITICAL)
from sqlalchemy import event, insert
from sqlmodel import Session, SQLModel, create_engine, select
from pixlstash.db_models import Picture
from pixlstash.services import layout_move_service as e, operation_log_service as ops
from pixlstash.utils.image_processing.image_utils import ORIENTED_CACHE_SUFFIX as O
label, base, cases = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
n = {"stat": 0, "lstat": 0}
def wrap(name):
    f = getattr(os, name)
    def g(*a, **k):
        n[name] += 1
        return f(*a, **k)
    setattr(os, name, g)
for x in list(n): wrap(x)
def tree(root):
    out = []
    for d, _, fs in os.walk(root):
        for f in fs: out.append((os.path.relpath(os.path.join(d, f), root), open(os.path.join(d, f)).read()))
    return hashlib.sha256(json.dumps(sorted(out)).encode()).hexdigest()[:8]
def run(N, viewed, taken, rest=0, say=True):
    root = os.path.join(base, "r"); shutil.rmtree(root, ignore_errors=True)
    eng = create_engine("sqlite://"); SQLModel.metadata.create_all(eng)
    for d in ("new", "old"): os.makedirs(os.path.join(root, d))
    with Session(eng) as s:
        rows = []
        for i in range(1, N + 1):
            name = f"{i:06}" + (O if i > N - taken else "") + ".png"
            open(os.path.join(root, "new", name), "w").write(str(i))
            rows.append(dict(id=i, file_path=f"new/{name}", original_file_name=name, size_bytes=5, pixel_sha=f"{i:064x}"))
            if i <= viewed: open(os.path.join(root, "new", f"{i:06}{O}.png"), "w").write("render")
            if i > N - taken: open(os.path.join(root, "old", name), "w").write("somebody else")
        s.execute(insert(Picture), rows); s.commit()
        for a in range(0, rest, 5000):
            s.execute(insert(Picture), [dict(id=i, file_path=f"rest/{i:06}.png", original_file_name=f"{i:06}.png", size_bytes=5, pixel_sha=f"{i:064x}") for i in range(N + 1 + a, N + 1 + min(a + 5000, rest))])
        s.commit()
        before = {str(r["id"]): {ops.FACET_LOCATION: r["file_path"].replace("new/", "old/")} for r in rows}
        after = {str(r["id"]): {ops.FACET_LOCATION: r["file_path"]} for r in rows}
        op = ops.record_operation_in_session(s, op_type=e.OP_LAYOUT_MOVE, before=before, after=after); s.commit(); oid = op.id
        del rows, before, after, op; s.expire_all()
        st = [0, 0]
        def c(conn, cur, sql, *a):
            st[0] += 1; st[1] += "lower(picture.file_path)" in sql
        event.listen(eng, "before_cursor_execute", c)
        gc.collect(); n.update(stat=0, lstat=0)
        tracemalloc.start()
        ops.undo_in_session(s, oid, image_root=root)
        peak = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
        s.commit(); s.expire_all()
        h = hashlib.sha256(json.dumps([tuple(r) for r in s.exec(select(Picture.id, Picture.file_path).order_by(Picture.id)).all()]).encode()).hexdigest()[:8]
        if say: print(json.dumps(dict(v=label, N=N, viewed=viewed, taken=taken, rest=rest, peak=peak, **n, statements=st[0], scans=st[1], hash=h + tree(root))), flush=True)
    eng.dispose(); shutil.rmtree(root)
run(10, 5, 1, 0, False); run(10, 5, 1, 0, False)
for a in cases: run(*a)
