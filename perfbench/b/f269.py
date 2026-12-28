"""How long a full memory clean-up stops the server: at start, after use, with the model libraries loaded, after a library switch."""
import gc, os, weakref
from _c import digest, full_pause, gc_seen, launch, load_models, now, others, settled, watch_gc  # noqa: F401

CLAIM = "A full memory clean-up skips what the server loaded at start: 100 to 125 ms before, under 1 ms right after the freeze. A library that is closed later is still freed."
WRITES = True
C, G = dict(role="claim", unit="ms"), dict(role="guard", unit="ms")
METRICS = {
    "pause_start": dict(C, need=50, floor=20),
    # After 60 requests, and what an unrelated request waits meanwhile.
    "pause_used": dict(C, need=2, floor=20), "others_in_clean_up": dict(C, need=2, floor=20),
    # The model libraries load after the freeze, with the first picture that needs one.
    "pause_models": dict(C, need=1.2, floor=20),
    # The same 60 requests: their time, and the automatic clean-ups in them (with fewer objects counted as old, full ones can come more often).
    "work": dict(G, floor=50), "work_clean_ups": dict(G, floor=20), "work_longest_pause": dict(G, floor=10),
    "switch": dict(G, floor=200), "pause_switched": dict(G, floor=20),
    "mem_start": dict(G, unit="MiB", floor=10), "mem_switched": dict(G, unit="MiB", floor=20),
}
CASES = {
    "small": dict(pictures=2000, tags=5, sets=10, runs=6),
    "large": dict(pictures=100000, tags=10, runs=10),
}


def seed(db, rng, c): settled(db)


def watch(srv):
    global OLD
    OLD = [weakref.ref(srv.vault), weakref.ref(srv.vault.db)]


def gone(srv): gc.collect(); return [r() is None for r in OLD]


def objects(srv): return [len(gc.get_objects()), gc.get_freeze_count()]


def run(ctx):
    out, chk = {}, []
    with launch(ctx, "f269") as s:
        c = ctx.login(s); api = ctx.api
        out["mem_start"] = s.mem(); ctx.notes["objects_start"] = s.ask("objects")
        out["pause_start"] = s.ask("full_pause")
        def get(path): r = c.get(api + path); assert r.status_code == 200, (path, r.status_code, r.text[:300]); return r.json()
        def work():
            seen = []
            for i in range(20):
                seen.append(get(f"/pictures?sort=DATE&descending=true&offset={i * 100}&limit=200&fields=grid"))
                seen.append(get(f"/pictures/{i + 1}/metadata")); seen.append(get("/picture_sets"))
            return seen
        work(); s.ask("watch_gc"); s.ask("gc_seen"); t = now(); seen = work(); out["work"] = (now() - t) * 1e3; chk.append(digest(seen))
        p = s.ask("gc_seen"); out["work_clean_ups"] = sum(x for _, x in p); out["work_longest_pause"] = max([x for _, x in p] or [0])
        ctx.notes["work_clean_ups_by_generation"] = [sum(1 for g, _ in p if g == k) for k in range(3)]
        ctx.notes["objects_used"] = s.ask("objects"); out["pause_used"] = s.ask("full_pause")
        with others(s, every=.002) as w: s.ask("full_pause", 15)
        out["others_in_clean_up"] = w.longest
        ctx.notes["objects_models"] = s.ask("load_models"); out["pause_models"] = s.ask("full_pause")

        folder = os.path.join(os.path.dirname(ctx.lib), "second"); os.makedirs(folder)
        r = c.post(api + "/libraries", json={"path": folder, "name": "Second"}); assert r.status_code == 201, r.text[:300]
        s.ask("watch"); t = now(); r2 = c.post(api + "/libraries/active", json={"uuid": r.json()["uuid"]}); out["switch"] = (now() - t) * 1e3
        assert r2.status_code == 200, r2.text[:300]
        chk.append(s.ask("gone")); out["mem_switched"] = s.mem(); out["pause_switched"] = s.ask("full_pause"); ctx.notes["objects_switched"] = s.ask("objects")
        chk.append(len(get("/pictures?limit=10")))
    out["_check"] = chk
    return out
