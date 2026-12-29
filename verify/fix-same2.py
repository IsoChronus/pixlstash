"""same2.py: develop and the branch refresh the same random libraries; every state after every refresh must be equal."""
import json, os, random, subprocess, sys, types, tempfile, shutil, hashlib
S = os.path.dirname(os.path.abspath(__file__))
def child(code, a, b):
    sys.path.insert(0, code)
    import logging; logging.disable(logging.WARNING)
    from urllib.parse import parse_qsl
    from sqlmodel import select, delete, Session
    from pixlstash.database import VaultDatabase
    import pixlstash; assert pixlstash.__file__.startswith(code), pixlstash.__file__
    from pixlstash.db_models import Picture, PictureProjectMember as PPM, PictureSet, PictureSetMember as PSM, Project, PictureStack
    from pixlstash.utils.service import smart_set_refresher as R
    from pixlstash.services import smart_sets as SS
    d = tempfile.mkdtemp(dir=S); db = VaultDatabase(os.path.join(d, "v.db"))
    notes = []
    srv = types.SimpleNamespace(vault=types.SimpleNamespace(db=db, library_uuid="x", notify=lambda e, p: notes.append([p["picture_ids"], p.get("fields")])))
    def listing(server, query, project_ids):
        q = dict(parse_qsl(query)); pr = sorted(project_ids)
        def f(s):
            out = set()
            members = s.exec(select(PSM.set_id, PSM.picture_id)).all()
            inset = {p for _, p in members}; projects = {}
            for p, k in s.exec(select(PPM.picture_id, PPM.project_id)).all(): projects.setdefault(p, set()).add(k)
            for p in s.exec(select(Picture).where(Picture.deleted.is_(False))).all():
                if pr and not projects.get(p.id, set()) & set(pr): continue
                if "min_score" in q and (p.score or 0) < int(q["min_score"]): continue
                if "max_score" in q and (p.score or 0) > int(q["max_score"]): continue
                if "set_id" in q and (int(q["set_id"]), p.id) not in {tuple(m) for m in members}: continue
                if (q.get("character_id") == "UNASSIGNED" or q.get("inbox") == "all") and p.id in inset: continue
                out.add(p.id)
            return out
        return db.run_immediate_read_task(f)
    R.rule_picture_ids = listing
    def state(s):
        return [sorted([m.set_id, m.picture_id, bool(m.smart_auto)] for m in s.exec(select(PSM)).all()),
                sorted([m.picture_id, m.project_id] for m in s.exec(select(PPM)).all()),
                sorted([p.id, p.metadata_hash] for p in s.exec(select(Picture)).all()),
                sorted([x.id, x.smart] for x in s.exec(select(PictureSet)).all())]
    for seed in range(a, b):
        r = random.Random(seed); out = []
        def build(s):
            for m in (PSM, PPM, PictureSet, Picture, PictureStack, Project): s.exec(delete(m))
            s.commit()
            n = r.randint(3, 25); np = r.randint(0, 3); ns = r.randint(1, 5); nk = r.randint(0, 5)
            for i in range(np): s.add(Project(id=i + 1, name=f"p{i}"))
            for i in range(nk): s.add(PictureStack(id=i + 1))
            s.commit()
            for i in range(1, n + 1): s.add(Picture(id=i, file_path=f"{i}.png", score=r.randint(0, 5), deleted=r.random() < .12, stack_id=r.randint(1, nk) if nk and r.random() < .5 else None))
            s.commit()
            def rule():
                k = r.random()
                if k < .45: return f"min_score={r.randint(0, 6)}"
                if k < .6: return f"max_score={r.randint(-1, 5)}"
                if k < .8: return f"set_id={r.randint(1, ns)}"
                return r.choice(["character_id=UNASSIGNED", "inbox=all", f"character_id=UNASSIGNED&min_score={r.randint(1, 4)}"])
            for i in range(1, ns + 1):
                smart = {"filter": rule(), "removed": r.sample(range(1, n + 1), r.randint(0, 3))} if r.random() < .8 else None
                s.add(PictureSet(id=i, name=f"s{i}", smart=smart, locked=r.random() < .12, project_id=r.randint(1, np) if np and r.random() < .4 else None))
            s.commit()
            for i in range(1, ns + 1):
                for p in range(1, n + 1):
                    if r.random() < .25: s.add(PSM(set_id=i, picture_id=p, smart_auto=r.random() < .5))
            for p in range(1, n + 1):
                for k in range(1, np + 1):
                    if r.random() < .4: s.add(PPM(picture_id=p, project_id=k))
            s.commit(); return n, ns, nk
        n, ns, nk = db.run_task(build)
        def change(s):
            for p in s.exec(select(Picture)).all():
                if r.random() < .25: p.score = r.randint(0, 5)
                if r.random() < .06: p.deleted = not p.deleted
                if nk and r.random() < .08: p.stack_id = r.choice([None, r.randint(1, nk)])
                s.add(p)
            s.commit()
        for step in range(4):
            notes.clear(); ids = None if r.random() < .5 else r.sample(range(1, ns + 1), r.randint(1, ns))
            got = R.refresh_smart_sets(srv, ids)
            out.append([sorted(got), sorted(set(got)), notes[:], db.run_immediate_read_task(state)])
            if step == 2: continue
            db.run_task(change)
            if r.random() < .4:
                pid, sid = r.randint(1, n), r.randint(1, ns); db.run_task(lambda s: (SS.claim_rows_in_session(s, s.get(PictureSet, sid), [pid]), s.commit()))
        print("R" + json.dumps([seed, hashlib.sha1(json.dumps(out).encode()).hexdigest(), [bool(o[0]) for o in out], out]), flush=True)
    db.close(); shutil.rmtree(d, ignore_errors=True)
if sys.argv[1] == "--child": child(sys.argv[2], int(sys.argv[3]), int(sys.argv[4])); sys.exit()
res = {}
for arm in sys.argv[1].split(","):
    o = subprocess.run([sys.executable, __file__, "--child", f"{S}/{arm}", sys.argv[2], sys.argv[3]], capture_output=True, text=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": ""})
    rows = [json.loads(l[1:]) for l in o.stdout.splitlines() if l.startswith("R[")]
    if o.returncode or not rows: print(arm, o.returncode, o.stderr[-1800:]); sys.exit(1)
    res[arm] = {x[0]: x for x in rows}
A, B = list(res.values()); bad = [k for k in A if A[k][1] != B.get(k, [0, 0])[1]]
print("libraries", len(A), len(B), "different", len(bad), bad[:5], "refreshes with a change", sum(sum(x[2]) for x in A.values()), "without", sum(len(x[2]) - sum(x[2]) for x in A.values()))
for k in bad[:2]:
    for i, (p, q) in enumerate(zip(A[k][3], B[k][3])):
        if p != q: print(k, "step", i, [(j, str(u)[:300], str(v)[:300]) for j, (u, v) in enumerate(zip(p, q)) if u != v]); break
