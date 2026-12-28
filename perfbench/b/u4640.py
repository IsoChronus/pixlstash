"""Watch folders: the list of folders is read beside a running write, not after it."""
import _areaD as D
CLAIM = "That read had to wait until the current write to the library was done. All later checks for work waited too. The server now reads the list at once"
WRITES = True
SIZE = dict(pictures=2000, tags=5, faces=0, embeddings=False)
CASES = {
    "no_folder": dict(**SIZE, folders=0, runs=6),       # most installs: the feature is not used
    "one_folder": dict(**SIZE, folders=1, runs=6),      # worst for the claim: a scan of a folder also saves the time of the check
}
METRICS = {
    "check": dict(role="claim", unit="ms", need=2, floor=100),          # one check for new files, asked in the middle of a 1 s write
    "next_task": dict(role="claim", unit="ms", need=1.2, floor=100),    # other background work: tasks started per second while saves of 1 s run
    "check_quiet": dict(role="guard", unit="ms", floor=5), "find_new_file": dict(role="guard", unit="ms", floor=500),
}


def seed(db, rng, case):
    if case["folders"]: D.watch_folder(db)


def prepare(ctx): D.touch([f"{ctx.lib}/watched/kept_{i:06}.jpg" for i in range(200)]); D.photos(ctx.lib + "/src", 1, 800, 600)


def run(ctx):
    import shutil, statistics, threading, time
    from pixlstash.database import DBPriority
    from sqlalchemy import text
    def long_write(s):
        s.execute(text("UPDATE picture SET description = description WHERE id = 1")); time.sleep(1); s.commit()   # one second of a big save
    with ctx.server(keep=("WATCH_FOLDERS",)) as (srv, c):
        f = D.watch_finder(srv); D.already_imported(srv, D.watched(srv)); srv.vault._work_planner.stop(); db = srv.vault.db
        def during():
            t = db.submit_task(long_write, priority=DBPriority.LOW); time.sleep(.2); ms, r = ctx.once(f.find_task); t.result(); assert r is None; return ms
        quiet = ctx.time(f.find_task, n=5); check = statistics.median(during() for _ in range(5))
        # The planner itself, with other work to hand out, while one long save follows the other.
        started = []; real = f.find_task; stop = threading.Event()
        def writes():
            while not stop.is_set(): db.submit_task(long_write, priority=DBPriority.LOW).result()
        t = threading.Thread(target=writes, daemon=True); t.start()
        with D.busy_server(srv):
            from pixlstash.tasks import TaskType
            face = srv.vault._planner_work_finders[TaskType.FACE_EXTRACTION]; give = face.find_task
            def counted(): x = give(); started.append(time.perf_counter()); return x
            face.find_task = counted; srv.vault._work_planner.start(); time.sleep(8); n = len(started)
        found = 0.0
        if ctx.case["folders"]:
            shutil.copyfile(ctx.lib + "/src/photo_00000.jpg", D.watched(srv) + "/photo_00000.jpg"); srv.vault.wake()
            found = D.wait_for(lambda: D.pictures_named(ctx, "photo_00000.jpg")) * 1e3
        stop.set(); t.join()
        return {"check": check, "next_task": 8000 / max(1, n), "check_quiet": quiet, "find_new_file": found, "_check": [bool(ctx.case["folders"]), len(D.pictures_named(ctx, "photo_00000.jpg"))]}
