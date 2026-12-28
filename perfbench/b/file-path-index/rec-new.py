"""Record every picture statement the app sends: a sweep over its GET routes, the grid's filters and all finders."""
import json, os, re, sys, time, traceback
W = os.path.expanduser("~/.cache/pixlstash-work/fpi"); P = os.path.expanduser("~/.local/share/pixlstash-perf-evidence/2026-12-26/perfbench")
sys.argv = ["one.py", "--none", f"{W}/new", f"{W}/live/lib"]; ns = {"__file__": f"{P}/one.py", "__name__": "one"}
exec(open(f"{P}/one.py").read(), ns)
from sqlalchemy import event
from sqlalchemy.engine import Engine
import contextlib, logging; logging.disable(logging.CRITICAL)
seen, label = {}, ["start"]
@event.listens_for(Engine, "before_cursor_execute")
def rec(conn, cur, sql, params, ctx, many):
    if "picture" in sql and not many and not sql.lstrip().upper().startswith(("PRAGMA", "CREATE")): seen.setdefault(sql, [label[0], list(params) if isinstance(params, (list, tuple)) else dict(params)])
from pixlstash.server import Server
from fastapi.testclient import TestClient
API = "/api/v1"; t0 = time.time(); fails = []
srv = Server(f"{W}/live/lib/server-config.json"); v = srv.vault
finders = dict(v._planner_work_finders); face = finders.get(next(k for k in finders if k.name == "FACE_EXTRACTION")); real_face = face.find_task; face.find_task = lambda: None
kinds = tuple(k for k in finders if k.name != "FACE_EXTRACTION"); [v._planner_work_finders.pop(k, None) for k in kinds]; v._work_planner.detach_finders(kinds)
c = TestClient(srv.api, raise_server_exceptions=False); assert c.post(API + "/login", json={"username": ns["USER"], "password": ns["PW"]}).status_code == 200
def get(path):
    label[0] = path; t = time.time()
    try:
        r = c.get(API + path)
        if r.status_code >= 400: fails.append((r.status_code, path[:90]))
    except Exception as e: fails.append((repr(e)[:80], path[:90]))
    if time.time() - t > 4: print("slow", round(time.time() - t, 1), path[:100])
B = "/home/me/pictures"; folders = [f"{B}/small", f"{B}/middle", f"{B}/big", f"{B}/big/2012", f"{B}/big/2012/03", B, f"{B}/big/**"]
sorts = ["DATE", "SMART_SCORE", "SCORE", "IMPORTED_AT"]
flt = ["", "&tag=portrait", "&favourite=true", "&unscored=true", "&min_score=4", "&format=JPG", "&face_filter=with_face", "&project_id=1", "&character_id=UNASSIGNED", "&set_ids=3", "&only_deleted=true"]
for f in [""] + folders:
    q = f"&file_path_prefix={f}" if f else ""
    for s in sorts:
        for d in ("true", "false"): get(f"/pictures/stream?fields=grid&grid_lite=true&stack_leaders_only=true&sort={s}&descending={d}{q}&offset=0&batch_limit=200")
    for x in flt:
        get(f"/pictures/stream?fields=grid&grid_lite=true&stack_leaders_only=true&sort=DATE&descending=true{q}{x}&offset=0&batch_limit=200")
        get(f"/pictures/count?stack_leaders_only=true{q}{x}"); 
    get(f"/pictures/stats?x=1{q}"); get(f"/pictures?fields=grid&limit=100{q}"); get(f"/pictures/search?query=portrait&limit=50{q}"); get(f"/pictures/likeness-groups?limit=50{q}")
skip = re.compile(r"stream|comfyui|download|export|\.\{|login|logout|events|models|update|hardware|telemetry|openapi|docs|share|civitai|training|aitoolkit|metrics")
for r in srv.api.routes:
    if "GET" in getattr(r, "methods", ()) or ():
        p = r.path
        if not p.startswith(API) or skip.search(p) or time.time() - t0 > 85: continue
        get(re.sub(r"\{[^}]+\}", "1", p[len(API):]))
for k, f in finders.items():
    label[0] = "finder " + k.name
    try: (real_face if f is face else f.find_task)()
    except Exception as e: fails.append((repr(e)[:80], label[0]))
label[0] = "idle"; srv.close()
json.dump([[s, *x] for s, x in seen.items()], open(f"{W}/seen-new.json", "w"), default=lambda o: {"b": o.hex()} if isinstance(o, bytes) else str(o))
print(len(seen), "statements;", f"{time.time() - t0:.0f} s;", len(fails), "failed:", fails[:12])
