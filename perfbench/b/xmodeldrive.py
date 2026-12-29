"""A model folder on a drive that was away during one scan and is back at the next one.

Every scan runs through the app's own finder and task on a hub of its own; every model file is generated here. The files are
in the page cache, so the times are those of the processor: on a real drive the bytes decide.
"""
import hashlib, json, os, random, shutil, statistics as st, time

CLAIM = "The scan after a drive with a model folder comes back does not read the models on it again"
LIBRARY = False
MIB = 1 << 20
CASES = {
    "45 files": dict(pre="", loras=(40, 16 * MIB), checkpoints=(5, 64 * MIB), first=1, scans=9, cycles=3, runs=10),
    "3 small files": dict(pre="few_", loras=(3, 4096), checkpoints=(0, 0), first=9, scans=31, cycles=9, small=True, runs=12),
    "2,000 small files": dict(pre="many_", loras=(2000, 4096), checkpoints=(0, 0), first=1, scans=9, cycles=3, small=True, runs=12),
}
C = lambda need, floor, unit="ms": dict(role="claim", need=need, floor=floor, unit=unit)
G = lambda floor, unit="ms", limit=1.10: dict(role="guard", floor=floor, unit=unit, limit=limit)
METRICS = {
    "return_read_mib": C(20, 600, "MiB"), "return_ms": C(5, 200), "background_read_mib": C(20, 300, "MiB"),
    "first_ms": G(50), "first_read_mib": G(.5, "MiB"), "rescan_ms": G(5), "rescan_cpu_ms": G(5), "rescan_read_mib": G(.5, "MiB"),
    "away_ms": G(5), "one_new_ms": G(5), "pickup_ms": G(5),
    **{f"few_{k}": G(1) for k in ("first_ms", "rescan_ms", "rescan_cpu_ms", "away_ms", "return_ms", "one_new_ms", "pickup_ms", "gone_ms", "blocked_ms")},
    **{f"many_{k}": G(v) for k, v in dict(first_ms=50, rescan_ms=15, rescan_cpu_ms=15, away_ms=5, return_ms=15, one_new_ms=15, pickup_ms=5, gone_ms=15, blocked_ms=15).items()},
    "many_return_read_mib": G(.5, "MiB"), "many_return_peak_mib": G(1, "MiB"),
}
WHEN = 1_780_000_000


def model(path, tensors, data, rng, when=WHEN):
    """Write a whole safetensors file and return its sha256."""
    head = json.dumps({"__metadata__": {"ss_output_name": os.path.basename(path)}, **tensors}).encode()
    block, digest, left = rng.randbytes(min(data, MIB)), hashlib.sha256(), data
    with open(path, "wb") as f:
        def put(b): f.write(b); digest.update(b)
        put(len(head).to_bytes(8, "little")); put(head)
        while left: n = min(left, len(block)); put(block[:n]); left -= n
    os.utime(path, (when, when)); return digest.hexdigest()


def lora(path, size, rng):
    half = size // 2
    t = lambda name, at: {f"blocks.0.lora_{name}.weight": {"dtype": "F16", "shape": [16, half // 32], "data_offsets": [at, at + half]}}
    return model(path, {**t("A", 0), **t("B", half)}, size, rng)


def prepare(ctx):
    files = f"{ctx.tmp}/drive/models"; os.makedirs(files); rng = random.Random(5); truth = {}
    open(f"{ctx.tmp}/drive/notes.txt", "w").write("not a model")  # so that a drive without its models is not an empty mount point
    n, size = ctx.case["loras"]
    for i in range(n): truth[f"lora{i:04}.safetensors"] = lora(f"{files}/lora{i:04}.safetensors", size, rng)
    n, size = ctx.case["checkpoints"]
    for i in range(n):
        head = {"model.weight": {"dtype": "F16", "shape": [40000, 40000 + i], "data_offsets": [0, size]}}
        truth[f"checkpoint{i}.safetensors"] = model(f"{files}/checkpoint{i}.safetensors", head, size, rng)
    json.dump(truth, open(f"{ctx.tmp}/truth.json", "w"))


def was_read():
    return next(int(l.split()[1]) for l in open("/proc/self/io") if l.startswith("rchar")) / MIB


def run(ctx):
    from pixlstash.hub.db import HubDatabase
    from pixlstash.services.model_folder_scanner import ModelFolderScanner
    from pixlstash.tasks.missing_checkpoint_hash_finder import MissingCheckpointHashFinder
    from pixlstash.tasks.model_folder_scan_finder import ModelFolderScanFinder
    c, tmp = ctx.case, ctx.tmp; drive, away, db = f"{tmp}/drive", f"{tmp}/unplugged", f"{tmp}/hub.db"
    truth = {os.path.join("models", k): v for k, v in json.load(open(f"{tmp}/truth.json")).items()}; total = len(truth)
    for end in ("", "-wal", "-shm"):
        if os.path.exists(db + end): os.remove(db + end)
    for name in truth:
        with open(f"{drive}/{name}", "rb") as f:
            while f.read(1 << 22): pass
    out = {}; seen = []; big = not c.get("small"); med = st.median
    with HubDatabase(db) as hub:
        with hub.transaction() as conn:
            fid = conn.execute("INSERT INTO model_folder (path, kind, movable, created_at) VALUES (?, 'user', 'per_item', '2026-08-09T00:00:00+00:00')", (drive,)).lastrowid
        os.sync()

        def scan(state, told, measure=None):
            """One scan as the app runs it: (ms, ms of the processor, MiB read)."""
            news = []
            with hub.transaction() as conn: conn.execute("UPDATE model_folder SET last_checked = NULL")
            task = ModelFolderScanFinder(hub, notifier=lambda kind, data=None: news.append(len(data["model_ids"]))).find_task()
            def go(): t = time.process_time(); task.run(); return (time.process_time() - t) * 1e3
            if measure:
                with measure() as m: go()
                got = m.mib
            else:
                r0 = was_read(); ms, cpu = ctx.once(go); got = (ms, cpu, was_read() - r0)
            assert task.status.name == "COMPLETED", task.error
            rows = {r["state"]: r["n"] for r in hub.fetchall("SELECT state, COUNT(*) AS n FROM model_file GROUP BY state")}
            assert rows == state and news == told, (rows, state, news, told)
            return got

        def background():
            """The hash task until it finds nothing more: MiB read."""
            finder, r0 = MissingCheckpointHashFinder(hub), was_read()
            while (task := finder.find_task()) is not None: task.run(); finder.on_task_complete(task, None)
            return was_read() - r0

        def copies():
            rows = hub.fetchall("SELECT f.relpath, f.state, f.file_mtime, m.file_size, m.sha256, m.file_kind FROM model_file f JOIN model m ON m.id = f.model_id ORDER BY 1")
            assert {r["relpath"]: r["sha256"] for r in rows} == truth
            models = hub.fetchone("SELECT COUNT(*) AS n FROM model")["n"]
            seen.append(hashlib.sha256(json.dumps([[tuple(r) for r in rows], models]).encode()).hexdigest()[:16])

        def forget(where="1"):
            with hub.transaction() as conn:
                conn.execute(f"DELETE FROM model_file WHERE {where}"); conn.execute("DELETE FROM model WHERE id NOT IN (SELECT model_id FROM model_file)")

        here, none = {"present": total}, {"unreachable": total}
        firsts = []
        for _ in range(c["first"]): forget(); firsts.append(scan(here, [total]))
        out["first_ms"], out["first_read_mib"] = med(x[0] for x in firsts), med(x[2] for x in firsts)
        background(); copies()
        scan(here, [])
        again = [scan(here, []) for _ in range(c["scans"])]
        out["rescan_ms"], out["rescan_cpu_ms"], out["rescan_read_mib"] = (med(x[k] for x in again) for k in range(3))

        news = []; new = f"{drive}/models/new.safetensors"; rng = random.Random(7)
        for _ in range(c["scans"]):
            lora(new, 4096, rng); news.append(scan({"present": total + 1}, [1])[0]); os.remove(new); forget("relpath LIKE '%new%'")
        out["one_new_ms"] = med(news)
        scanner, picks = ModelFolderScanner(hub), []
        for _ in range(3):
            names = [f"new{i}.safetensors" for i in range(20)]
            for n in names: lora(f"{drive}/models/{n}", 4096, rng)
            def pick():
                for n in names: assert scanner.register_file(fid, f"{drive}/models/{n}", os.path.join("models", n)) is not None
            picks.append(ctx.once(pick)[0])
            for n in names: os.remove(f"{drive}/models/{n}")
            forget("relpath LIKE '%new%'")
        out["pickup_ms"] = med(picks); copies()

        gone, back, later = [], [], []
        for _ in range(c["cycles"]):
            os.rename(drive, away); gone.append(scan(none, [])[0])
            os.rename(away, drive); back.append(scan(here, [total])); later.append(background()); copies()
        out["away_ms"], out["return_ms"], out["return_read_mib"], out["background_read_mib"] = med(gone), med(x[0] for x in back), med(x[2] for x in back), med(later)
        if not big:
            lost, shut = [], []
            for _ in range(c["cycles"]):
                os.rename(f"{drive}/models", away); lost.append(scan({"missing": total}, [])[0])
                os.rename(away, f"{drive}/models"); scan(here, [total]); copies()
                os.chmod(f"{drive}/models", 0)
                try: shut.append(scan(none, [])[0])
                finally: os.chmod(f"{drive}/models", 0o755)
                scan(here, [total]); copies()
            out["gone_ms"], out["blocked_ms"] = med(lost), med(shut)
            os.rename(drive, away); scan(none, []); os.rename(away, drive); out["return_peak_mib"] = scan(here, [total], ctx.peak); copies()
    assert len(set(seen)) == 1, seen
    keep = {c["pre"] + k: v for k, v in out.items() if c["pre"] + k in METRICS}
    return {**keep, "_check": [seen[0], total, len(seen)]}
