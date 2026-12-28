"""CPU time of one undo of 200 pictures where K old names are held by a prepared copy. args: LABEL BASE REPEATS"""
import json, logging, os, shutil, sys, time
logging.disable(logging.CRITICAL)
from sqlalchemy import insert
from sqlmodel import Session, SQLModel, create_engine, select
from pixlstash.db_models import Picture
from pixlstash.services import layout_move_service as e, operation_log_service as ops
from pixlstash.utils.image_processing.image_utils import ORIENTED_CACHE_SUFFIX as O
label, base, repeats = sys.argv[1], sys.argv[2], int(sys.argv[3])
N, NAMED, REST = 200, 20, 1800
def run(k):
    root = os.path.join(base, "r"); shutil.rmtree(root, ignore_errors=True)
    eng = create_engine("sqlite://"); SQLModel.metadata.create_all(eng)
    for d in ("new", "old", "other"): os.makedirs(os.path.join(root, d))
    with Session(eng) as s:
        rows, before, after = [], {}, {}
        for i in range(1, N + REST + 1):
            named = N - NAMED < i <= N
            name = (f"{i - N + NAMED:06}{O}" if named else f"{i:06}") + ".png"
            now, was = (f"other/{name}", f"new/{name}") if named else (f"new/{name}", f"old/{name}")
            rows.append(dict(id=i, file_path=now, original_file_name=name, size_bytes=5, pixel_sha=f"{i:064x}"))
            if i <= N:
                open(os.path.join(root, now), "w").write(str(i))
                before[str(i)], after[str(i)] = {ops.FACET_LOCATION: was}, {ops.FACET_LOCATION: now}
            if i <= k: open(os.path.join(root, "new", f"{i:06}{O}.png"), "w").write("render")
        s.execute(insert(Picture), rows); s.commit()
        oid = ops.record_operation_in_session(s, op_type=e.OP_LAYOUT_MOVE, before=before, after=after).id
        s.commit(); s.expire_all()
        c, w = time.process_time(), time.perf_counter()
        ops.undo_in_session(s, oid, image_root=root); s.commit()
        c, w = time.process_time() - c, time.perf_counter() - w
        paths = dict(s.exec(select(Picture.id, Picture.file_path)).all())
        assert all(paths[int(i)] == v[ops.FACET_LOCATION] and open(os.path.join(root, paths[int(i)])).read() == i for i, v in before.items())
    eng.dispose(); shutil.rmtree(root)
    return c * 1e3, w * 1e3
run(1); run(20)
for _ in range(repeats):
    for k in (0, 1, 20):
        c, w = run(k)
        print(json.dumps(dict(v=label, case=["undo 200", k], cpu=round(c, 2), ms=round(w, 2))), flush=True)
