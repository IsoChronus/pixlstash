"""The product started through its own Server.run(), in its own process: _c_serve.py CODE LIB PORT BENCH.

one.py --serve starts uvicorn itself, so nothing that Server.run() does happens there. Every line of standard input is
a JSON list [name, arg...]: the function of that name in b/BENCH.py is called as name(srv, arg...), its result goes back
as one line. Benches use it through _c.launch().
"""
import json, os, sys, threading

code, lib, port, name = sys.argv[1:5]
sys.argv = ["one.py", "--none", code, lib]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import logging  # noqa: E402
import one  # noqa: E402

os.environ.update(PIXLSTASH_HOST="127.0.0.1", PIXLSTASH_PORT=port)
logging.disable(logging.INFO)
out = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)  # what the product prints goes to the log
bench = one.bench(name)


def answer(srv):
    for line in sys.stdin:
        fn, *args = json.loads(line)
        try: r = {"ok": getattr(bench, fn)(srv, *args)}
        except Exception as e: r = {"error": repr(e)}
        out.write(json.dumps(r) + "\n")


def start():
    """What one.Ctx.server() does, without its open generator: that keeps the first vault alive after a library switch."""
    from pixlstash.server import Server
    from pixlstash.tasks import TaskType
    conf = os.path.join(lib, "server-config.json"); d = json.load(open(conf))
    # The product answers "too many requests" after 120 public requests (such as /version) in a minute; its own switch for tests.
    d["disable_rate_limit"] = True; json.dump(d, open(conf, "w"))
    srv = Server(conf); v = srv.vault
    v._planner_work_finders[TaskType.FACE_EXTRACTION].find_task = lambda: None
    kinds = tuple(k for k in v._planner_work_finders if k != TaskType.FACE_EXTRACTION)
    for k in kinds: v._planner_work_finders.pop(k)
    v._work_planner.detach_finders(kinds)
    return srv


srv = start()
threading.Thread(target=answer, args=(srv,), daemon=True).start()
try: srv.run()
finally: srv.close()
