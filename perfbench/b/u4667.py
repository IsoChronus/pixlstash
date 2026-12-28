"""The check of the open library that comes before each request: once instead of twice."""
import threading, time
from _c import digest, launch, now, settled, together

CLAIM = "Each request reads the open library from the list of libraries (the hub) once instead of twice, so other requests wait less while that list is busy."
WRITES = True
C = dict(role="claim", unit="ms", floor=1)
METRICS = {
    # Counted, and the time of the check alone. The floor of 0.01 ms only says whether the gain exists at all.
    "hub_reads_a_request": dict(role="claim", unit="reads", need=1.2, floor=1), "check_alone": dict(role="claim", unit="ms", need=1.5, floor=.01),
    # What a person can notice: one request, and a page of 60 over six connections, with nothing else going on.
    "request": dict(C, need=1.05), "page_60": dict(C, need=1.05, floor=20),
    # The list is busy: three clients save a setting that is kept in the hub, and a stand-in that holds the hub 5 of every 10 ms, twice.
    "request_while_saving": dict(C, need=1.2), "request_hub_held": dict(C, need=1.2),
}
CASES = {
    "small": dict(pictures=2000, tags=5, sets=5, runs=6),
    # The check does not read the library itself, so its size should not matter.
    "large": dict(pictures=100000, tags=5, sets=5, runs=6),
}


def seed(db, rng, c): settled(db)


def check_alone(srv, n=2000):
    k = srv.library_coordinator; out = []
    for _ in range(n):
        t = now(); a = k.acquire_read(); k.release_read(a); out.append((now() - t) * 1e3)
    return sorted(out)[n // 2]


SEEN = []


def count_hub(srv): srv.library_registry._hub._conn.set_trace_callback(SEEN.append)


def hub_seen(srv):
    r = SEEN[:]; SEEN.clear(); return [len(r), sum("FROM library WHERE is_active" in q for q in r)]


def hold_hub(srv, seconds):
    """Two threads, each holds the hub's lock 5 ms and then leaves it 5 ms."""
    hub, end = srv.library_registry._hub, now() + seconds
    def hold():
        while now() < end:
            with hub._lock: time.sleep(.005)
            time.sleep(.005)
    for _ in range(2): threading.Thread(target=hold, daemon=True).start()


def run(ctx):
    out, chk = {}, []
    with launch(ctx, "u4667") as s:
        c = ctx.login(s); api = ctx.api; savers = [ctx.login(s) for _ in range(3)]
        def get(i=7): r = c.get(f"{api}/pictures/{i}/score"); assert r.status_code == 200, r.text[:300]; return r.json()
        out["check_alone"] = s.ask("check_alone")
        out["request"] = ctx.time(get, n=300, warm=30)
        out["page_60"] = ctx.time(lambda: together([lambda i=i: get(i + 1) for i in range(60)], 6), n=9, warm=2)
        stop = threading.Event(); saved = [0]
        def save(k):
            while not stop.is_set():
                saved[0] += 1; r = savers[k].patch(api + "/users/me/config", json={"random_sort_seed": saved[0] % 1000 + 1}); assert r.status_code == 200, r.text[:300]
        ts = [threading.Thread(target=save, args=(k,), daemon=True) for k in range(3)]; [t.start() for t in ts]
        out["request_while_saving"] = ctx.time(get, n=300, warm=10); stop.set(); [t.join() for t in ts]; ctx.notes["saved"] = saved[0]
        s.ask("hold_hub", 8); out["request_hub_held"] = ctx.time(get, n=200, warm=10); time.sleep(1)
        s.ask("count_hub"); s.ask("hub_seen")
        for i in range(10): chk.append(get(i + 1))
        n, active = s.ask("hub_seen"); out["hub_reads_a_request"], ctx.notes["reads_of_the_open_library"] = n / 10, active / 10
        out["_check"] = [digest(chk), c.get(api + "/libraries").status_code]
    return out
