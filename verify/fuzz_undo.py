"""Random moves with cached renders, undone and redone; the disk and rows after each."""
import json, os, random, shutil, sys, logging
logging.disable(logging.CRITICAL)
from sqlalchemy import delete
from sqlmodel import Session, SQLModel, create_engine, select
from pixlstash.db_models import Picture
from pixlstash.db_models.library_settings import LibrarySettings
from pixlstash.db_models.operation import Operation
from pixlstash.db_models.picture_move import PictureMove
from pixlstash.services import layout_move_service as e, operation_log_service as ops
from pixlstash.utils.image_processing.image_utils import ImageUtils, ORIENTED_CACHE_SUFFIX as O, WATERMARK_CACHE_SUFFIX as M
base, out, rounds, mode = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
branch = hasattr(e, "drop_left_renders")
if len(sys.argv) > 5: assert e.RENDER_DROP_BATCH; e.RENDER_DROP_BATCH = int(sys.argv[5])
eng = create_engine("sqlite://"); SQLModel.metadata.create_all(eng)
def tree(root):
    d = {}
    for p, _, fs in os.walk(root):
        for f in fs:
            q = os.path.join(p, f); d[os.path.relpath(q, root)] = open(q, "rb").read().decode()
    return d
log = []; bad = []
for seed in range(rounds):
    r = random.Random(seed)
    root = os.path.join(base, "root"); shutil.rmtree(root, ignore_errors=True); os.makedirs(root)
    with Session(eng) as s:
        for m in (Picture, PictureMove, Operation): s.exec(delete(m))
        s.commit()
        folders = ["A", "B", "C/D", ""]
        stems = ["1", "2", "1" + O, "1" + M, "1_watermarked", "1_oriented", "3", "1" + O + O]
        exts = [".png", ".png", ".jpg"]
        def rnd(): return os.path.join(r.choice(folders), r.choice(stems) + r.choice(exts))
        pics = {}
        for _ in range(r.randint(2, 9)):
            p = rnd(); a = os.path.join(root, p)
            if os.path.exists(a): continue
            os.makedirs(os.path.dirname(a), exist_ok=True)
            data = f"pic {len(pics)} {seed}"; open(a, "w").write(data)
            pic = Picture(file_path=p, original_file_name=os.path.basename(p), size_bytes=len(data) if r.random() < .8 else None,
                          pixel_sha=ImageUtils.calculate_hash_from_file_path(a) if r.random() < .8 else None)
            s.add(pic); s.commit(); pics[pic.id] = data
            if r.random() < .4:
                t = ImageUtils.get_thumbnail_path(root, p) if r.random() < .5 else ImageUtils.legacy_thumbnail_paths(root, p)[0]
                os.makedirs(os.path.dirname(t), exist_ok=True)
                if not os.path.exists(t): open(t, "w").write(f"thumb {pic.id}")
        ids = list(pics)
        def capture(): return ops.capture_state_in_session(s, ids)
        def shuffle(n):
            for _ in range(n):
                pic = s.get(Picture, r.choice(ids)); new = rnd(); a = os.path.join(root, new)
                if os.path.exists(a): continue
                os.makedirs(os.path.dirname(a), exist_ok=True)
                old = pic.file_path
                os.rename(os.path.join(root, old), a)
                # what every committed move does: renders at the old path go
                for st, path in ImageUtils.cached_renders(root, old):
                    if open(path).read().startswith("render"): os.remove(path)
                ImageUtils.carry_derived_media(root, old, new)
                pic.file_path = new; s.add(pic)
            s.commit()
        def renders():
            for i in ids:
                p = s.get(Picture, i).file_path
                for suf in (O, M):
                    c = ImageUtils.render_cache_path(root, p, suf)
                    if c and r.random() < .5 and not os.path.exists(c): open(c, "w").write(f"render {i}")
        def strangers():
            for _ in range(r.randint(0, 2)):
                p = os.path.join(root, rnd())
                if not os.path.exists(p) and r.random() < .4:
                    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write("stranger")
        before = capture(); shuffle(r.randint(1, 8)); after = capture()
        op = ops.record_operation_in_session(s, op_type=e.OP_LAYOUT_MOVE, before=before, after=after); s.commit()
        if op is None: continue
        opid = op.id
        for step in ("undo", "redo", "undo2"):
            renders(); strangers()
            if r.random() < .15:   # the owner renamed a picture's file by hand to a render's name
                pic = s.get(Picture, r.choice(ids)); c = ImageUtils.render_cache_path(root, pic.file_path, O)
                src = os.path.join(root, pic.file_path)
                if c and os.path.exists(src): os.replace(src, c)
            pre = tree(root)
            fail = mode == "fail"
            if fail:
                keep = ops.delete_emptied_stacks
                def boom(*a, **k): raise RuntimeError("late")
                ops.delete_emptied_stacks = boom
            try:
                (ops.redo_in_session if step == "redo" else ops.undo_in_session)(s, opid, image_root=root)
                s.commit(); err = None
            except RuntimeError as x: s.rollback(); err = str(x)
            except Exception as x: s.rollback(); err = f"{type(x).__name__} {x}"
            finally:
                if fail: ops.delete_emptied_stacks = keep
            t = tree(root); rows = {str(i): s.get(Picture, i).file_path for i in ids}
            log.append([seed, step, err, t, rows, pre])
            # a render must lie beside the picture it renders
            at = {v: k for k, v in rows.items()}
            for path, c in t.items():
                if c.startswith("render "):
                    for suf in (O, M):
                        st, ex = os.path.splitext(path)
                        if st.endswith(suf):
                            owner = at.get(st[:-len(suf)] + ex)
                            if owner is not None and owner != c.split()[1]: bad.append([seed, step, path, c, owner])
json.dump({"log": log, "bad": bad}, open(out, "w"))
print("branch" if branch else "develop", mode, "steps", len(log), "stale renders beside another picture", len(bad))
shutil.rmtree(os.path.join(base, "root"))
