"""Watch folders: a busy server looks through them every two seconds, not at every turn of the planner."""
import _areaD as D
CLAIM = "While the server was busy, it looked through every watch folder about twenty times a second. The server now scans once every two seconds, so it has less work"
WRITES = True
SIZE = dict(tags=5, faces=0, embeddings=False)
CASES = {
    "small": dict(pictures=2000, **SIZE, kept=200, runs=6),
    # Most to gain: files that stay in the watch folder after their import are looked at on every scan.
    "large": dict(pictures=100_000, **SIZE, kept=20_000, runs=6),
}
METRICS = {
    "scans_10s": dict(role="claim", unit="scans", need=10, floor=50), "cpu_10s": dict(role="claim", unit="ms", need=1.2, floor=200),
    "writes_10s": dict(role="claim", unit="writes", need=10, floor=50),
    # How long a new file waits, from its last byte to its picture row.
    "wait_busy": dict(role="guard", unit="ms", floor=500), "wait_busy_worst": dict(role="guard", unit="ms", floor=500),
    "wait_after_work": dict(role="guard", unit="ms", floor=500), "wait_copy": dict(role="guard", unit="ms", floor=500),
    "save_blocked": dict(role="guard", unit="ms", floor=100),
}


def seed(db, rng, case): D.watch_folder(db)


def prepare(ctx):
    n = ctx.case["kept"]; D.touch([f"{ctx.lib}/watched/d{i // 500:03}/kept_{i:06}.jpg" for i in range(n)]); D.photos(ctx.lib + "/src", 9, 800, 600)


def run(ctx):
    import glob, os, shutil, time
    src = sorted(glob.glob(ctx.lib + "/src/*.jpg"))
    with ctx.server(keep=("WATCH_FOLDERS",)) as (srv, c):
        to = D.watched(srv); f = D.watch_finder(srv); D.already_imported(srv, to)
        def put(k, slow=False):
            """Copy one picture into the watch folder; the milliseconds from its last byte until the library has it."""
            name = os.path.basename(src[k])
            if slow:  # a slow copy: the file grows for a second
                data = open(src[k], "rb").read()
                with open(f"{to}/{name}", "wb") as h:
                    for i in range(10): h.write(data[len(data) * i // 10:len(data) * (i + 1) // 10]); h.flush(); time.sleep(.1)
            else: shutil.copyfile(src[k], f"{to}/{name}")
            return D.wait_for(lambda: D.pictures_named(ctx, name)) * 1e3
        put(0)
        with D.busy_server(srv):
            time.sleep(1)
            with D.counted(f, "_find_task_from_db") as scans, D.counted(f, "_persist_db_last_checked") as writes:
                c0 = time.process_time(); time.sleep(10); cpu = (time.process_time() - c0) * 1e3
            with D.saves(srv) as w: time.sleep(4)
            waits = []
            for k in range(1, 6): time.sleep(.37 * k); waits.append(put(k))
            slow = put(6, slow=True)
        # The work has just ended; the planner asks less and less often. A file that arrives now meets that.
        time.sleep(2.5); after = put(7)
    waits.sort()
    return {"scans_10s": scans.n, "cpu_10s": cpu, "writes_10s": writes.n, "wait_busy": waits[2], "wait_busy_worst": waits[-1], "wait_after_work": after, "wait_copy": slow, "save_blocked": w.blocked,
            "_check": [[os.path.basename(p), [r[1:] for r in D.pictures_named(ctx, os.path.basename(p))]] for p in src[:8]]}
